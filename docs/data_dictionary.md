# Clean Telegram data dictionary

`data/clean/posts_clean.csv` contains one row per `(channel, message_id)`. Publication dates run from 2 to 17 December 2026 in Kazakhstan time. Use `views_48h` when comparing posts at a similar age. The instructor ZIP preserves the original bodies. The public copy masks visible characters in the text column while preserving spacing and length.

| Column | Type and unit | Meaning and source |
|---|---|---|
| `channel` | Text | Public Telegram channel handle from `posts.csv`. |
| `message_id` | Identifier | Telegram message ID from `posts.csv`. It is unique within its channel. |
| `post_url` | URL | Public post link built from the channel handle and message ID. |
| `post_date_utc` | UTC timestamp | Original publication time from `posts.csv`. |
| `text_length` | Nullable integer, characters | Unicode code-point count after trimming and collapsing whitespace and removing zero-width spaces and BOM. Media without a caption has length zero. A missing body on a text-only post has blank length. |
| `media_type` | Text | Format reported by the collection script. The export contains `photo`, `video`, `text`, `poll`, `webpage`, and `MessageMediaWebPage`. |
| `grouped_id` | Nullable text identifier | Telegram media album ID from `posts.csv`. Album messages each have their own message ID and may share an audience. |
| `is_forward` | Integer flag, 0 or 1 | The source message is a forward when the collector set this to 1. |
| `is_deleted` | Integer flag, 0 or 1 | The collector detected deletion when this is 1. |
| `measurement_id` | Nullable identifier | ID of the selected row from `measurements.csv`. |
| `run_id` | Nullable identifier | Collection run of the selected observation, linked to `runs.csv`. |
| `measured_at` | Nullable UTC timestamp | Time the selected counters were recorded. The closest observation to 48 hours is used. If tied, the earlier observation is selected. |
| `views` | Nullable integer, views | View count at the selected observation. The age varies across the full table. |
| `forwards` | Nullable integer, forwards | Total forwards at the selected observation. |
| `replies` | Nullable integer, replies | Reply count at the selected observation. A blank means no value was returned. |
| `reactions_total` | Nullable integer, reactions | Sum of reaction counts at the selected observation. A blank means no value was returned. A recorded zero remains zero. |
| `age_hours` | Nullable decimal, hours | Difference between `measured_at` and `post_date_utc`. |
| `views_48h` | Nullable integer, views | Selected `views` value when `age_hours` is between 42 and 54 inclusive. Blank otherwise. |
| `channel_topic` | Nullable text | Channel category from the team's `channels.csv`. |
| `channel_language` | Nullable text | Language assigned to the channel in `channels.csv`, currently `kk` or `ru`. |
| `subscribers_measured_at` | Nullable UTC timestamp | Time the subscriber count was recorded in `channel_stats.csv`. |
| `subscribers` | Nullable integer, subscribers | Channel size matched by `channel` and the selected `run_id`. |
| `publication_date` | Date | Publication date in Kazakhstan time, UTC+05:00. |
| `publication_hour` | Integer, hour from 0 to 23 | Hour of publication in Kazakhstan time. |
| `weekday` | Text | Day of the week in Kazakhstan time. |
| `is_weekend` | Boolean | Saturday or Sunday in Kazakhstan time. |
| `holiday_name` | Nullable text | Holiday name from the official calendar, joined by `publication_date`. |
| `is_public_holiday` | Nullable boolean | National or state holiday in the 2026 calendar. Dates outside the calendar year have unknown status. |

## Calendar and coverage

The date join uses a 2026 calendar with 12 national and state holiday dates. The Constitution Day amendment took effect on 1 July 2026. The calendar uses the statutory dates in force on each date. [Ministry of Labor calendar](https://www.gov.kz/org/enbek/documents/details/1034069?lang=ru) · [Effective-date amendment](https://adilet.zan.kz/rus/docs/Z2600000306) · [Kazakhstan time zone](https://www.gov.kz/org/mti/press/news/details/688998?lang=ru)

All 4,337 messages matched the calendar, including 244 on Independence Day. The collector recorded 6,118 measurements over five completed runs on 5, 11 and 17 December. One run remained incomplete. The 24 channels contributed 714 messages with observations at 42–54 hours. No holiday or weekend posts qualified. Topic and language are channel attributes.

The audit retained 17 selected view counts more than three standard deviations above the channel mean. The separate relative-reach analysis compares the 714 eligible posts with twice the corresponding channel median.

## Source and audit files

Each heading names the source file. IDs have no unit. UTC timestamps record calendar date and time. Empty fields denote unavailable or inapplicable information. The raw files come from the Telegram collector unless noted. Channel names and labels come from the team’s channel list.

### data/raw/channel_stats.csv

| Column | Type and unit | Meaning |
|---|---|---|
| `channel` | Text | Public channel handle |
| `run_id` | Integer ID | Collection run key |
| `measured_at` | UTC timestamp | Collection time of the counters |
| `subscribers` | Integer count | Channel subscribers at the reading |

### data/raw/channels.csv

| Column | Type and unit | Meaning |
|---|---|---|
| `channel` | Text | Public channel handle |
| `topic` | Category | Team label for channel subject |
| `language` | Category | Team label for channel language |
| `is_backup` | Integer flag | 1 for a reserve channel |
| `notes` | Text | Team selection notes |
| `title` | Text | Public Telegram channel title |
| `reactions_mode` | Category | Available reaction setting returned by Telegram |
| `added_at` | UTC timestamp | When the collector registered the channel |

### data/raw/channels_probe.csv

| Column | Type and unit | Meaning |
|---|---|---|
| `channel` | Text | Public channel handle |
| `has_reactions_on_posts` | Integer count | Checked messages with reaction metadata |
| `language` | Category | Team label for channel language |
| `median_views` | Decimal, views | Median observed views in the channel check |
| `posts_checked` | Integer count | Messages inspected by the probe |
| `posts_per_day` | Decimal, posts per day | Probe count divided by the span of publication dates in days |
| `reactions_mode` | Category | Available reaction setting returned by Telegram |
| `status` | Category | Probe success or error state |
| `subscribers` | Integer count | Channel subscribers at the reading |
| `title` | Text | Public Telegram channel title |
| `topic` | Category | Team label for channel subject |
| `views_visible_share` | Decimal, 0–1 | Fraction of checked messages with a visible view count |

### data/raw/measurements.csv

| Column | Type and unit | Meaning |
|---|---|---|
| `id` | Integer ID | Local SQLite observation key |
| `channel` | Text | Public channel handle |
| `message_id` | Integer ID | Telegram message number within that channel |
| `run_id` | Integer ID | Collection run key |
| `measured_at` | UTC timestamp | Collection time of the counters |
| `views` | Integer count | Views at the observation |
| `forwards` | Integer count | Forwards at the observation |
| `replies` | Integer count | Replies reported at the observation |
| `reactions_total` | Integer count | Sum of all recorded reactions |
| `reactions_json` | JSON text | Reaction counts by reaction type |

### data/raw/posts.csv

| Column | Type and unit | Meaning |
|---|---|---|
| `channel` | Text | Public channel handle |
| `message_id` | Integer ID | Telegram message number within that channel |
| `post_date_utc` | UTC timestamp | Publication time |
| `text` | Text | Body or caption in the restricted original. The public copy uses x for visible characters and retains whitespace and invisible marks handled during cleaning |
| `media_type` | Category | Media format from Telegram metadata |
| `grouped_id` | Text ID | Media album identifier |
| `is_forward` | Integer flag | 1 for a forwarded post, 0 otherwise |
| `edit_date_utc` | UTC timestamp | Last reported edit time |
| `first_seen_at` | UTC timestamp | First collection of the message |
| `is_deleted` | Integer flag | 1 for a detected deletion, 0 otherwise |
| `deleted_detected_at` | UTC timestamp | Detection of deletion |

### data/raw/runs.csv

| Column | Type and unit | Meaning |
|---|---|---|
| `run_id` | Integer ID | Collection run key |
| `started_at` | UTC timestamp | Run start |
| `finished_at` | UTC timestamp | Run finish, blank for incomplete runs |
| `mode` | Category | Collector command |
| `new_posts` | Integer count | Messages added during the run |
| `measurements` | Integer count | Observations added during the run |
| `deleted` | Integer count | Detected deletions in the run |
| `errors` | Integer count | Collection errors recorded by the script |
| `note` | Text | Optional run information |

### data/reference/kz_holidays_2026.csv

| Column | Type and unit | Meaning |
|---|---|---|
| `publication_date` | Date | Holiday date in the official Kazakhstan calendar |
| `holiday_name` | Text | Official holiday label in the reference table |

### data/clean/cleaning_log.csv

| Column | Type and unit | Meaning |
|---|---|---|
| `step` | Text | Validation or cleaning check in processing/clean.py |
| `rows_affected` | Integer count | Rows or units counted at this step |
| `detail` | Text | Explanation of the check or action |
