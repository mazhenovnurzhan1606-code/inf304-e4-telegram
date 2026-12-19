#!/usr/bin/env python3
"""
INF304 E4 - What goes viral on Telegram?  Data collection (Telethon + SQLite).

Commands
  login      one-time interactive login (phone + code), creates the session file
  probe      check candidate channels (views visible? reactions? posts/day? subscribers)
  run        one scheduled cycle: channel stats + discover new posts + re-measure recent posts
  discover   only fetch new posts            (part of `run`)
  remeasure  only re-measure recent posts    (part of `run`)
  demo       live demo: show counters without message text
  export     write CSV with masked text by default, or use --private for originals

Raw data is stored exactly as collected (no cleaning). Only public channels are read.
Post authors / sender IDs are NOT stored (privacy).
"""
import argparse
import asyncio
import csv
import json
import logging
import os
import re
import sqlite3
import statistics
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from dotenv import load_dotenv
from telethon import TelegramClient
from telethon.errors import (ChannelPrivateError, FloodWaitError,
                             UsernameInvalidError, UsernameNotOccupiedError)
from telethon.tl.functions.channels import GetFullChannelRequest
from telethon.tl.types import MessageService

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
LOG_DIR = ROOT / "logs"
DB_PATH = RAW_DIR / "telegram_raw.db"
DEFAULT_CHANNELS = Path(__file__).resolve().parent / "channels.csv"

SLEEP_SEC = 1.0            # polite pause between requests (course rule: >= 1 s)
REMEASURE_HOURS = 96       # re-measure posts younger than this
LOOKBACK_HOURS = 72        # first run per channel: only posts from the last N hours
BATCH = 100                # ids per get_messages call

SCHEMA = """
CREATE TABLE IF NOT EXISTS channels (
    channel TEXT PRIMARY KEY, topic TEXT, language TEXT, is_backup INTEGER,
    notes TEXT, title TEXT, reactions_mode TEXT, added_at TEXT);
CREATE TABLE IF NOT EXISTS channel_stats (
    channel TEXT, run_id INTEGER, measured_at TEXT, subscribers INTEGER);
CREATE TABLE IF NOT EXISTS posts (
    channel TEXT, message_id INTEGER, post_date_utc TEXT, text TEXT,
    media_type TEXT, grouped_id INTEGER, is_forward INTEGER, edit_date_utc TEXT,
    first_seen_at TEXT, is_deleted INTEGER DEFAULT 0, deleted_detected_at TEXT,
    PRIMARY KEY (channel, message_id));
CREATE TABLE IF NOT EXISTS measurements (
    id INTEGER PRIMARY KEY AUTOINCREMENT, channel TEXT, message_id INTEGER,
    run_id INTEGER, measured_at TEXT, views INTEGER, forwards INTEGER,
    replies INTEGER, reactions_total INTEGER, reactions_json TEXT);
CREATE INDEX IF NOT EXISTS ix_meas ON measurements(channel, message_id, run_id);
CREATE TABLE IF NOT EXISTS runs (
    run_id INTEGER PRIMARY KEY AUTOINCREMENT, started_at TEXT, finished_at TEXT,
    mode TEXT, new_posts INTEGER, measurements INTEGER, deleted INTEGER,
    errors INTEGER, note TEXT);
"""

log = logging.getLogger("collect")


def utcnow():
    return datetime.now(timezone.utc)


def iso(dt):
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds")


def setup_logging():
    LOG_DIR.mkdir(exist_ok=True)
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
        handlers=[logging.FileHandler(LOG_DIR / "collect.log", encoding="utf-8"),
                  logging.StreamHandler(sys.stdout)])


def open_db():
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.executescript(SCHEMA)
    return conn


def read_channels(path, include_backup=False):
    rows = []
    with open(path, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            name = (r.get("channel") or "").strip().lstrip("@")
            if not name:
                continue
            r["channel"] = name
            r["is_backup"] = int(str(r.get("is_backup", "0")).strip() in ("1", "true", "True"))
            if r["is_backup"] and not include_backup:
                continue
            rows.append(r)
    return rows


# ---------- Telegram helpers ----------
def make_client():
    load_dotenv(ROOT / ".env")
    api_id, api_hash = os.getenv("TG_API_ID"), os.getenv("TG_API_HASH")
    if not api_id or not api_hash:
        sys.exit("Set TG_API_ID and TG_API_HASH in .env (see .env.example)")
    session = os.getenv("TG_SESSION", str(ROOT / "inf304_session"))
    return TelegramClient(session, int(api_id), api_hash, flood_sleep_threshold=60)


async def call(factory, retries=5):
    """Run an awaitable factory; on FloodWait sleep the requested time and retry."""
    for attempt in range(retries):
        try:
            try:
                return await factory()
            finally:
                await asyncio.sleep(SLEEP_SEC)
        except FloodWaitError as e:
            log.warning("FloodWait %s s (attempt %s)", e.seconds, attempt + 1)
            await asyncio.sleep(e.seconds + 1)
    raise RuntimeError("too many FloodWait retries")


def media_type(m):
    if not m.media:
        return "text"
    for attr, name in (("photo", "photo"), ("video", "video"), ("gif", "gif"),
                       ("voice", "voice"), ("audio", "audio"), ("sticker", "sticker"),
                       ("poll", "poll")):
        if getattr(m, attr, None):
            return name
    if getattr(m, "web_preview", None) or getattr(m, "web", None):
        return "webpage"
    if getattr(m, "document", None):
        return "document"
    return type(m.media).__name__


def reactions_of(m):
    """(total, json). None, None when the message has no reactions object."""
    if not getattr(m, "reactions", None):
        return None, None
    d, total = {}, 0
    for r in m.reactions.results:
        key = getattr(r.reaction, "emoticon", None) or f"custom:{getattr(r.reaction, 'document_id', '?')}"
        d[key] = r.count
        total += r.count
    return total, json.dumps(d, ensure_ascii=False)


def replies_of(m):
    return m.replies.replies if getattr(m, "replies", None) else None


def msg_to_post(channel, m, now):
    return (channel, m.id, iso(m.date), m.message or "", media_type(m),
            m.grouped_id, int(bool(m.fwd_from)), iso(m.edit_date), iso(now), 0, None)


def msg_to_meas(channel, m, run_id, now):
    tot, js = reactions_of(m)
    return (channel, m.id, run_id, iso(now), m.views, m.forwards, replies_of(m), tot, js)


# ---------- collection steps ----------
async def channel_stats(client, conn, channels, run_id):
    for ch in channels:
        name = ch["channel"]
        try:
            entity = await call(lambda: client.get_entity(name))
            full = await call(lambda: client(GetFullChannelRequest(entity)))
            mode = type(full.full_chat.available_reactions).__name__ if getattr(
                full.full_chat, "available_reactions", None) else "unknown_or_none"
            conn.execute(
                "INSERT OR REPLACE INTO channels (channel, topic, language, is_backup, notes, title,"
                " reactions_mode, added_at) VALUES (?,?,?,?,?,?,?, COALESCE((SELECT added_at FROM"
                " channels WHERE channel=?), ?))",
                (name, ch.get("topic"), ch.get("language"), ch["is_backup"], ch.get("notes"),
                 entity.title, mode, name, iso(utcnow())))
            conn.execute("INSERT INTO channel_stats VALUES (?,?,?,?)",
                         (name, run_id, iso(utcnow()), full.full_chat.participants_count))
            conn.commit()
        except (UsernameNotOccupiedError, UsernameInvalidError, ChannelPrivateError, ValueError) as e:
            log.error("channel %s unavailable: %s", name, e)


async def discover(client, conn, channels, run_id, limit):
    new_posts = new_meas = errors = 0
    for ch in channels:
        name = ch["channel"]
        try:
            entity = await call(lambda: client.get_entity(name))
            last = conn.execute("SELECT MAX(message_id) FROM posts WHERE channel=?", (name,)).fetchone()[0]
            cutoff = utcnow() - timedelta(hours=LOOKBACK_HOURS)
            kwargs = {"limit": limit} if last is None else {"min_id": last, "limit": limit}
            async for m in client.iter_messages(entity, wait_time=SLEEP_SEC, **kwargs):
                if isinstance(m, MessageService):
                    continue                       # joins, pins, etc.
                if last is None and m.date < cutoff:
                    break                          # first run: only fresh posts
                now = utcnow()
                cur = conn.execute("INSERT OR IGNORE INTO posts VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                                   msg_to_post(name, m, now))
                if cur.rowcount:
                    new_posts += 1
                    conn.execute("INSERT INTO measurements (channel, message_id, run_id, measured_at,"
                                 " views, forwards, replies, reactions_total, reactions_json)"
                                 " VALUES (?,?,?,?,?,?,?,?,?)", msg_to_meas(name, m, run_id, now))
                    new_meas += 1
            conn.commit()
            await asyncio.sleep(SLEEP_SEC)
        except FloodWaitError as e:
            log.warning("FloodWait in discover %s: sleeping %s s", name, e.seconds)
            await asyncio.sleep(e.seconds + 1)
            errors += 1
        except Exception as e:                     # one bad channel must not stop the run
            log.exception("discover failed for %s: %s", name, e)
            errors += 1
    return new_posts, new_meas, errors


async def remeasure(client, conn, channels, run_id):
    n_meas = n_del = errors = 0
    since = iso(utcnow() - timedelta(hours=REMEASURE_HOURS))
    for ch in channels:
        name = ch["channel"]
        try:
            ids = [r[0] for r in conn.execute(
                "SELECT message_id FROM posts WHERE channel=? AND is_deleted=0 AND post_date_utc>=?"
                " AND message_id NOT IN (SELECT message_id FROM measurements WHERE channel=? AND run_id=?)",
                (name, since, name, run_id))]
            if not ids:
                continue
            entity = await call(lambda: client.get_entity(name))
            for i in range(0, len(ids), BATCH):
                chunk = ids[i:i + BATCH]
                msgs = await call(lambda: client.get_messages(entity, ids=chunk))
                now = utcnow()
                for mid, m in zip(chunk, msgs):
                    if m is None or getattr(m, "date", None) is None:
                        conn.execute("UPDATE posts SET is_deleted=1, deleted_detected_at=?"
                                     " WHERE channel=? AND message_id=?", (iso(now), name, mid))
                        n_del += 1
                    else:
                        conn.execute("INSERT INTO measurements (channel, message_id, run_id, measured_at,"
                                     " views, forwards, replies, reactions_total, reactions_json)"
                                     " VALUES (?,?,?,?,?,?,?,?,?)", msg_to_meas(name, m, run_id, now))
                        n_meas += 1
            conn.commit()
        except Exception as e:
            log.exception("remeasure failed for %s: %s", name, e)
            errors += 1
    return n_meas, n_del, errors


async def cmd_run(args, mode="run"):
    conn = open_db()
    channels = read_channels(args.channels, include_backup=args.include_backup)
    cur = conn.execute("INSERT INTO runs (started_at, mode) VALUES (?,?)", (iso(utcnow()), mode))
    run_id = cur.lastrowid
    conn.commit()
    new_posts = meas = deleted = errors = 0
    async with make_client() as client:
        if mode in ("run",):
            await channel_stats(client, conn, channels, run_id)
        if mode in ("run", "discover"):
            new_posts, m1, e1 = await discover(client, conn, channels, run_id, args.limit)
            meas += m1; errors += e1
        if mode in ("run", "remeasure"):
            m2, deleted, e2 = await remeasure(client, conn, channels, run_id)
            meas += m2; errors += e2
    conn.execute("UPDATE runs SET finished_at=?, new_posts=?, measurements=?, deleted=?, errors=? WHERE run_id=?",
                 (iso(utcnow()), new_posts, meas, deleted, errors, run_id))
    conn.commit()
    log.info("run %s done: new_posts=%s measurements=%s deleted=%s errors=%s",
             run_id, new_posts, meas, deleted, errors)


async def cmd_probe(args):
    channels = read_channels(args.channels, include_backup=True)
    out = []
    async with make_client() as client:
        for ch in channels:
            name = ch["channel"]
            row = {"channel": name, "topic": ch.get("topic"), "language": ch.get("language"),
                   "status": "ok"}
            try:
                entity = await call(lambda: client.get_entity(name))
                full = await call(lambda: client(GetFullChannelRequest(entity)))
                msgs = [m async for m in client.iter_messages(entity, wait_time=SLEEP_SEC, limit=args.limit)
                        if not isinstance(m, MessageService)]
                await asyncio.sleep(SLEEP_SEC)
                views = [m.views for m in msgs if m.views is not None]
                span = (msgs[0].date - msgs[-1].date).total_seconds() / 86400 if len(msgs) > 1 else 0
                ra = getattr(full.full_chat, "available_reactions", None)
                row.update(title=entity.title, subscribers=full.full_chat.participants_count,
                           posts_checked=len(msgs), views_visible_share=round(len(views) / max(len(msgs), 1), 2),
                           median_views=statistics.median(views) if views else None,
                           posts_per_day=round(len(msgs) / span, 1) if span > 0 else None,
                           reactions_mode=type(ra).__name__ if ra else "unknown_or_none",
                           has_reactions_on_posts=sum(1 for m in msgs if getattr(m, "reactions", None)))
            except Exception as e:
                row["status"] = f"error: {type(e).__name__}"
            out.append(row)
            log.info("probe %s", row)
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    path = RAW_DIR / "channels_probe.csv"
    keys = sorted({k for r in out for k in r}, key=lambda k: (k != "channel", k))
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader(); w.writerows(out)
    total = sum(r.get("posts_per_day") or 0 for r in out if r["status"] == "ok" and not str(r.get("is_backup")) == "1")
    print(f"\nSaved {path}\nSum of posts/day over probed channels: {total:.0f}")
    print("Rule: posts/day x collection days must be >= 1500")


async def cmd_demo(args):
    async with make_client() as client:
        entity = await call(lambda: client.get_entity(args.channel.lstrip("@")))
        print(f"{'id':>8} {'date (UTC)':<20} {'views':>8} {'fwd':>5} {'react':>6} {'media':<9}")
        async for m in client.iter_messages(entity, wait_time=SLEEP_SEC, limit=args.limit):
            if isinstance(m, MessageService):
                continue
            tot, _ = reactions_of(m)
            print(f"{m.id:>8} {iso(m.date):<20} {m.views or 0:>8} {m.forwards or 0:>5} "
                  f"{tot if tot is not None else '-':>6} {media_type(m):<9}")


def mask_text(value):
    """Keep spacing and character counts for the cleaning exercise."""
    return re.sub(r"[^\s\u200b\ufeff]", "x", value or "")


def cmd_export(args):
    if not DB_PATH.is_file():
        sys.exit("No local collection database. The saved CSV files were left unchanged.")
    output = ROOT / "private_exports" if args.private else RAW_DIR
    output.mkdir(parents=True, exist_ok=True)
    conn = open_db()
    if not conn.execute("SELECT 1 FROM posts LIMIT 1").fetchone():
        conn.close()
        sys.exit("No collected posts. The saved CSV files were left unchanged.")
    for table in ("channels", "channel_stats", "posts", "measurements", "runs"):
        cur = conn.execute(f"SELECT * FROM {table}")
        cols = [d[0] for d in cur.description]
        path = output / f"{table}.csv"
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(cols)
            if table == "posts" and not args.private:
                pos = cols.index("text")
                for row in cur:
                    values = list(row)
                    values[pos] = mask_text(values[pos])
                    w.writerow(values)
            else:
                w.writerows(cur)
        print("wrote", path)
    conn.close()


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("login", "probe", "run", "discover", "remeasure", "demo", "export"):
        sp = sub.add_parser(name)
        sp.add_argument("--channels", type=Path, default=DEFAULT_CHANNELS)
        sp.add_argument("--include-backup", action="store_true")
        sp.add_argument("--limit", type=int, default=100 if name in ("probe", "demo") else 500)
        if name == "export":
            sp.add_argument("--private", action="store_true", help="Save unmasked CSV to private_exports/ for restricted review")
        if name == "demo":
            sp.add_argument("--channel", required=True)
    args = p.parse_args()
    setup_logging()
    if args.cmd == "export":
        cmd_export(args)
    elif args.cmd == "login":
        async def _login():
            async with make_client() as c:
                print("Login OK, session saved.")
        asyncio.run(_login())
    elif args.cmd == "probe":
        asyncio.run(cmd_probe(args))
    elif args.cmd == "demo":
        asyncio.run(cmd_demo(args))
    else:
        asyncio.run(cmd_run(args, mode=args.cmd))


if __name__ == "__main__":
    main()