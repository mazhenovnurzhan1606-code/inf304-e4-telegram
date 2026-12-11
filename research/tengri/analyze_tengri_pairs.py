"""Analyze study-team consensus Tengri pairs using the pinned E4 archive.

Use an agreed UTF-8 CSV with KZ post ID and RU post ID columns. If the CSV is
exported from the Matching sheet, use the consensus version and include Decision.
Only Match rows are analyzed. Git reads the committed archive from --project.
"""

import argparse
import csv
import io
import subprocess
from collections import defaultdict
from datetime import datetime, timedelta
from itertools import product
from pathlib import Path
from statistics import median
from typing import NamedTuple


COMMIT = "57c4e47f289a47ad90872768ffe80f9b9d45f9b8"
KZ_CHANNEL = "tengri_kz"
RU_CHANNEL = "tengrinews"
ID_COLUMNS = ("KZ post ID", "RU post ID")
DECISIONS = {"Match", "No match", "Unclear", "Duplicate / album"}
MIN_AGE = timedelta(hours=24)
MAX_AGE_GAP = timedelta(minutes=60)
RESULT_COLUMNS = (
    *ID_COLUMNS, "run_id", "kz_measured_at", "ru_measured_at", "kz_age_hours",
    "ru_age_hours", "age_gap_minutes", "kz_views", "ru_views", "kz_subscribers",
    "ru_subscribers", "kz_views_per_1000", "ru_views_per_1000", "kz_minus_ru_per_1000",
)


class Snapshot(NamedTuple):
    measured_at: datetime
    age: timedelta
    views: int | None


def count(value):
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number >= 0 else None


def timestamp(value):
    if value.endswith("Z"):
        value = value[:-1] + "+00:00"
    parsed = datetime.fromisoformat(value)
    if parsed.utcoffset() is None:
        raise ValueError("E4 archive timestamps must include a UTC offset.")
    return parsed


def read_pairs(path):
    pairs = []
    used = (set(), set())
    with path.open(encoding="utf-8-sig", newline="") as file:
        rows = csv.DictReader(file)
        if not set(ID_COLUMNS).issubset(rows.fieldnames or ()):
            raise ValueError("Consensus CSV must contain KZ post ID and RU post ID headers.")
        has_decisions = "Decision" in rows.fieldnames
        for row in rows:
            if has_decisions:
                decision = (row["Decision"] or "").strip()
                if decision and decision not in DECISIONS:
                    raise ValueError(f"Unknown Decision on CSV line {rows.line_num}.")
                if decision != "Match":
                    continue
            id_values = [(row[column] or "").strip() for column in ID_COLUMNS]
            if not has_decisions and not any(id_values):
                continue
            if not all(value.isascii() and value.isdecimal() and int(value) > 0 for value in id_values):
                raise ValueError(f"Expected two positive post IDs on CSV line {rows.line_num}.")
            pair = tuple(map(int, id_values))
            if any(post_id in seen for post_id, seen in zip(pair, used)):
                raise ValueError(f"A confirmed post appears in multiple pairs on CSV line {rows.line_num}.")
            for post_id, seen in zip(pair, used):
                seen.add(post_id)
            pairs.append(pair)
    if not pairs:
        raise ValueError("No approved pairs. Use the study-team consensus CSV with at least one Match.")
    return pairs


def archive_rows(project, table):
    result = subprocess.run(
        ["git", "-C", str(project), "show", f"{COMMIT}:data/raw/{table}.csv"],
        capture_output=True, check=True,
    )
    return csv.DictReader(io.StringIO(result.stdout.decode("utf-8-sig")))


def load_archive(project, pairs):
    wanted = {(channel, post_id) for pair in pairs for channel, post_id in zip((KZ_CHANNEL, RU_CHANNEL), pair)}
    published = {}
    for row in archive_rows(project, "posts"):
        key = row["channel"], int(row["message_id"])
        if key in wanted:
            published[key] = timestamp(row["post_date_utc"])
    missing = sorted(wanted - published.keys())
    if missing:
        unknown = ", ".join(f"{channel}/{post_id}" for channel, post_id in missing)
        raise ValueError(f"Post IDs absent from the pinned E4 archive: {unknown}")

    completed = sorted((timestamp(row["finished_at"]), int(row["run_id"]))
                       for row in archive_rows(project, "runs") if row["finished_at"])
    runs = [run_id for _, run_id in completed]
    snapshots = defaultdict(list)
    for row in archive_rows(project, "measurements"):
        key = row["channel"], int(row["message_id"])
        if key in wanted and row["measured_at"]:
            measured = timestamp(row["measured_at"])
            snapshots[(*key, int(row["run_id"]))].append(
                Snapshot(measured, measured - published[key], count(row["views"]))
            )
    subscriber_counts = {
        (row["channel"], int(row["run_id"])): count(row["subscribers"])
        for row in archive_rows(project, "channel_stats")
        if row["channel"] in (KZ_CHANNEL, RU_CHANNEL)
    }
    return runs, snapshots, subscriber_counts


def analyze_pair(pair, runs, snapshots, subscriber_counts):
    kz_id, ru_id = pair
    identifiers = dict(zip(ID_COLUMNS, pair))
    shared_run = age_matched = valid_view_counts = False
    for run_id in runs:
        kz_rows = snapshots.get((KZ_CHANNEL, kz_id, run_id), ())
        ru_rows = snapshots.get((RU_CHANNEL, ru_id, run_id), ())
        if not kz_rows or not ru_rows:
            continue
        shared_run = True
        comparable = [(kz, ru) for kz, ru in product(kz_rows, ru_rows)
                      if min(kz.age, ru.age) >= MIN_AGE and abs(kz.age - ru.age) <= MAX_AGE_GAP]
        if not comparable:
            continue
        age_matched = True
        valid_views = [(kz, ru) for kz, ru in comparable if kz.views is not None and ru.views is not None]
        if not valid_views:
            continue
        valid_view_counts = True
        kz_subs = subscriber_counts.get((KZ_CHANNEL, run_id))
        ru_subs = subscriber_counts.get((RU_CHANNEL, run_id))
        if not kz_subs or not ru_subs:
            continue

        kz, ru = min(valid_views, key=lambda pair: (max(pair[0].measured_at, pair[1].measured_at),
                                                   pair[0].measured_at, pair[1].measured_at))
        kz_rate = 1000 * kz.views / kz_subs
        ru_rate = 1000 * ru.views / ru_subs
        result = {
            **identifiers, "run_id": run_id, "kz_measured_at": kz.measured_at.isoformat(),
            "ru_measured_at": ru.measured_at.isoformat(), "kz_age_hours": kz.age.total_seconds() / 3600,
            "ru_age_hours": ru.age.total_seconds() / 3600,
            "age_gap_minutes": abs(kz.age - ru.age).total_seconds() / 60,
            "kz_views": kz.views, "ru_views": ru.views, "kz_subscribers": kz_subs,
            "ru_subscribers": ru_subs, "kz_views_per_1000": kz_rate, "ru_views_per_1000": ru_rate,
            "kz_minus_ru_per_1000": kz_rate - ru_rate,
        }
        return result, None
    if not shared_run:
        reason = "No shared completed run with observations for both posts"
    elif not age_matched:
        reason = "No shared completed run with both ages at least 24 h and at most 60 min apart"
    elif not valid_view_counts:
        reason = "Missing or invalid views in age-matched observations"
    else:
        reason = "Missing or nonpositive same-run subscriber count in age-matched observations"
    return None, {**identifiers, "reason": reason}


def write_csv(path, columns, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, required=True, help="E4 Git repository containing commit 57c4e47")
    parser.add_argument("--pairs", type=Path, required=True, help="Study-team consensus CSV in UTF-8")
    parser.add_argument("--output", type=Path, required=True, help="Directory for results, exclusions and summary CSVs")
    args = parser.parse_args()

    try:
        pairs = read_pairs(args.pairs)
        archive = load_archive(args.project, pairs)
        results, exclusions = [], []
        for pair in pairs:
            result, exclusion = analyze_pair(pair, *archive)
            if result is None:
                exclusions.append(exclusion)
            else:
                results.append(result)
        differences = [row["kz_minus_ru_per_1000"] for row in results]
        summary = {
            "source_commit": COMMIT, "approved_pairs": len(pairs), "compared_pairs": len(results),
            "excluded_pairs": len(exclusions),
            "median_kz_minus_ru_per_1000": median(differences) if differences else None,
            "kz_greater_pairs": sum(difference > 0 for difference in differences),
            "ru_greater_pairs": sum(difference < 0 for difference in differences),
            "equal_pairs": differences.count(0),
        }
        args.output.mkdir(parents=True, exist_ok=True)
        write_csv(args.output / "pair_results.csv", RESULT_COLUMNS, results)
        write_csv(args.output / "pair_exclusions.csv", (*ID_COLUMNS, "reason"), exclusions)
        write_csv(args.output / "summary.csv", summary.keys(), [summary])
    except subprocess.CalledProcessError:
        parser.error("Could not read the pinned archive. Check that --project contains commit 57c4e47.")
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))

    print(f"Approved pairs: {len(pairs)}. Compared: {len(results)}. Excluded: {len(exclusions)}.")
    if differences:
        print(f"Median KZ minus RU views per 1,000 subscribers: {summary['median_kz_minus_ru_per_1000']:.3f}.")
        print(f"KZ higher: {summary['kz_greater_pairs']}. RU higher: {summary['ru_greater_pairs']}. "
              f"Equal: {summary['equal_pairs']}.")


if __name__ == "__main__":
    main()
