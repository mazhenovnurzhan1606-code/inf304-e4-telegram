# Clean Telegram data dictionary

`data/clean/posts_clean.csv` contains one row per `(channel, message_id)`. Publication dates run from 2 to 11 December 2026 in Kazakhstan time. Use `views_48h` when comparing posts at a similar age. The original post bodies remain in the raw export.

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

All 2,509 messages matched a date in the calendar. None fell on a public holiday. The 4,290 measurements came from two completed runs on 5 December and two completed runs on 11 December. The export has 24 channels with posts and 460 posts in the 42–54-hour window. The `channel_topic` and `channel_language` labels describe the source channel.

The audit counts selected view totals more than three standard deviations above their channel's mean. This uses the z-score method from Lecture 10 and the cutoff of 3 from Lecture 6. These posts remain in the clean table.
