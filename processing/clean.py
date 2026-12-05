"""Build a post-level table from the saved Telegram CSV exports."""

from datetime import timedelta, timezone
from pathlib import Path

import pandas as pd


PROJECT = Path(__file__).resolve().parents[1]
POST_KEY = ["channel", "message_id"]
COUNT_FIELDS = ["views", "forwards", "replies", "reactions_total"]
KAZAKHSTAN_TIME = timezone(timedelta(hours=5))
TARGET_AGE = 48
AGE_TOLERANCE = 6


def read_csv(path, **options):
    return pd.read_csv(path, keep_default_na=False, na_values=[""], **options)


def nonnegative_counts(values):
    numeric = pd.to_numeric(values, errors="coerce")
    invalid = (numeric < 0) | (numeric % 1 != 0)
    numeric.loc[invalid] = pd.NA
    return numeric.astype("Int64")


def clean_posts(project=PROJECT):
    raw = project / "data" / "raw"
    audit = []

    def record(step, rows, detail):
        audit.append({"step": step, "rows_affected": int(rows), "detail": detail})

    key_types = {"channel": "string", "message_id": "string"}
    posts = read_csv(
        raw / "posts.csv",
        dtype={**key_types, "text": "string", "grouped_id": "string"},
    )
    record("Input posts", len(posts), "Rows in posts.csv")
    posts["post_date_utc"] = pd.to_datetime(posts["post_date_utc"], utc=True, errors="coerce")
    posts["first_seen_at"] = pd.to_datetime(posts["first_seen_at"], utc=True, errors="coerce")
    invalid_posts = (
        posts["channel"].isna()
        | ~posts["message_id"].str.fullmatch(r"[1-9][0-9]*", na=False)
        | posts["post_date_utc"].isna()
    )
    record("Invalid posts dropped", invalid_posts.sum(), "Missing key or invalid publication timestamp")
    posts = posts.loc[~invalid_posts].copy()
    unique_posts = (
        posts.sort_values("first_seen_at", na_position="first", kind="stable")
        .drop_duplicates(POST_KEY, keep="last")
        .copy()
    )
    record("Duplicate posts dropped", len(posts) - len(unique_posts), "Key is channel and message_id")
    posts = unique_posts

    raw_text = posts.pop("text").fillna("")
    text = raw_text.str.replace(r"[\u200b\ufeff]", "", regex=True)
    text = text.str.replace(r"\s+", " ", regex=True).str.strip()
    posts["text_length"] = text.str.len()
    record("Text whitespace normalized", text.ne(raw_text).sum(), "Replaced whitespace runs and removed zero-width spaces and BOM")
    record("Posts without text", posts["text_length"].eq(0).sum(), "Messages with an empty normalized body")
    record("Album messages retained", posts["grouped_id"].notna().sum(), "One row per Telegram message, with album identifier preserved")
    record("Missing media labels", posts["media_type"].isna().sum(), "Recorded as unknown")
    posts["media_type"] = posts["media_type"].fillna("unknown")
    empty_text_posts = posts["media_type"].eq("text") & posts["text_length"].eq(0)
    record("Text-only posts with no text", empty_text_posts.sum(), "Text length marked missing")
    posts.loc[empty_text_posts, "text_length"] = pd.NA
    posts["text_length"] = posts["text_length"].astype("Int64")
    posts["post_url"] = "https://t.me/" + posts["channel"] + "/" + posts["message_id"]
    posts = posts[
        POST_KEY + ["post_url", "post_date_utc", "text_length", "media_type", "grouped_id", "is_forward", "is_deleted"]
    ]

    measurements = read_csv(
        raw / "measurements.csv",
        usecols=POST_KEY + ["id", "run_id", "measured_at", *COUNT_FIELDS],
        dtype=key_types,
    )
    record("Input measurements", len(measurements), "Rows in measurements.csv")
    measurements["measured_at"] = pd.to_datetime(measurements["measured_at"], utc=True, errors="coerce")
    for field in COUNT_FIELDS:
        values = measurements[field]
        measurements[field] = nonnegative_counts(values)
        invalid = values.notna() & measurements[field].isna()
        record(f"Invalid {field} values", invalid.sum(), "Invalid counters converted to missing")

    measurements = measurements.merge(posts[POST_KEY + ["post_date_utc"]], on=POST_KEY, how="left")
    record("Measurements without a valid post", measurements["post_date_utc"].isna().sum(), "Excluded from selection")
    measurements["age_hours"] = (
        measurements["measured_at"] - measurements["post_date_utc"]
    ).dt.total_seconds().div(3600)
    valid_measurement = measurements["views"].notna() & measurements["age_hours"].ge(0)
    record("Measurements excluded", (~valid_measurement).sum(), "Missing views, invalid time, or measurement before publication")
    measurements = measurements.loc[valid_measurement].copy()
    snapshot_key = POST_KEY + ["run_id", "measured_at"]
    unique_measurements = (
        measurements.sort_values("id", kind="stable").drop_duplicates(snapshot_key, keep="last")
    )
    record("Duplicate measurements dropped", len(measurements) - len(unique_measurements), "Same post, run, and observation time")
    measurements = unique_measurements.copy()
    measurements["hours_from_target"] = measurements["age_hours"].sub(TARGET_AGE).abs()

    selected = (
        measurements.sort_values(["hours_from_target", "measured_at", "id"])
        .drop_duplicates(POST_KEY)
        .rename(columns={"id": "measurement_id"})
        .drop(columns=["post_date_utc", "hours_from_target"])
    )
    posts = posts.merge(selected, on=POST_KEY, how="left")
    posts["run_id"] = posts["run_id"].astype("Int64")
    posts["measurement_id"] = posts["measurement_id"].astype("Int64")
    record("Posts without a valid measurement", posts["views"].isna().sum(), "Post retained with empty counters")
    in_window = posts["age_hours"].between(TARGET_AGE - AGE_TOLERANCE, TARGET_AGE + AGE_TOLERANCE)
    posts["views_48h"] = posts["views"].copy()
    posts.loc[~in_window, "views_48h"] = pd.NA
    record("Posts with a 42–54 h observation", in_window.sum(), "Closest observation to 48 hours, with earlier timestamp breaking ties")
    channel_views = posts.groupby("channel")["views"]
    view_z_scores = (posts["views"] - channel_views.transform("mean")) / channel_views.transform("std")
    record(
        "High view counts retained",
        (view_z_scores > 3).sum(),
        "Selected views more than three standard deviations above the channel mean",
    )
    for field in ("forwards", "replies", "reactions_total"):
        record(f"Missing selected {field}", posts[field].isna().sum(), "Missing remains blank")

    channels = read_csv(
        raw / "channels.csv", usecols=["channel", "topic", "language"], dtype={"channel": "string"}
    ).drop_duplicates().rename(columns={"topic": "channel_topic", "language": "channel_language"})
    if channels.duplicated(subset=["channel"]).any():
        raise ValueError("channels.csv contains conflicting labels for a channel")
    no_channel_metadata = ~posts["channel"].isin(channels["channel"])
    record("Posts without channel metadata", no_channel_metadata.sum(), "Posts retained")
    posts = posts.merge(channels, on="channel", how="left")

    stats = read_csv(
        raw / "channel_stats.csv",
        usecols=["channel", "run_id", "measured_at", "subscribers"],
        dtype={"channel": "string"},
    )
    stats["measured_at"] = pd.to_datetime(stats["measured_at"], utc=True, errors="coerce")
    stats = (
        stats.dropna(subset=["channel", "run_id", "measured_at"])
        .sort_values("measured_at", kind="stable")
        .drop_duplicates(["channel", "run_id"], keep="last")
        .rename(columns={"measured_at": "subscribers_measured_at"})
    )
    stats["subscribers"] = nonnegative_counts(stats["subscribers"])
    posts = posts.merge(stats, on=["channel", "run_id"], how="left")
    record("Posts without same-run subscriber count", posts["subscribers"].isna().sum(), "Missing remains blank")

    local_time = posts["post_date_utc"].dt.tz_convert(KAZAKHSTAN_TIME)
    posts["publication_date"] = local_time.dt.strftime("%Y-%m-%d")
    posts["publication_hour"] = local_time.dt.hour
    posts["weekday"] = local_time.dt.day_name()
    posts["is_weekend"] = local_time.dt.dayofweek.ge(5)

    holidays = read_csv(project / "data" / "reference" / "kz_holidays_2026.csv")
    if holidays.duplicated(subset=["publication_date"]).any():
        raise ValueError("The holiday list must contain one row per date")
    calendar = pd.DataFrame({
        "publication_date": pd.date_range("2026-01-01", "2026-12-31").strftime("%Y-%m-%d"),
    }).merge(holidays, on="publication_date", how="left")
    calendar["is_public_holiday"] = calendar["holiday_name"].notna().astype("boolean")
    posts = posts.merge(calendar, on="publication_date", how="left")
    covered_date = posts["is_public_holiday"].notna()
    record("Posts matched to the 2026 calendar", covered_date.sum(), "Joined on Kazakhstan publication date")
    record("Posts published on a public holiday", posts["is_public_holiday"].sum(), "National and state holidays")
    record("Posts outside verified calendar coverage", (~covered_date).sum(), "Holiday status remains blank")
    posts = posts.sort_values(["post_date_utc", *POST_KEY]).reset_index(drop=True)

    record("Clean posts", len(posts), "One row per channel and message_id")
    record("Channels represented", posts["channel"].nunique(), "Channels with at least one clean post")
    return posts, pd.DataFrame(audit)


def main():
    posts, audit = clean_posts()
    output = PROJECT / "data" / "clean"
    output.mkdir(parents=True, exist_ok=True)
    posts.to_csv(output / "posts_clean.csv", index=False, encoding="utf-8-sig")
    audit.to_csv(output / "cleaning_log.csv", index=False, encoding="utf-8-sig")
    print(f"{len(posts)} clean posts, {posts['channel'].nunique()} channels, "
          f"{posts['views_48h'].notna().sum()} posts with a 42–54 h view count")


if __name__ == "__main__":
    main()
