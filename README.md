# INF304 E4: What goes viral on Telegram?

**Team:** Damir (data collection), Nurzhan (cleaning and merging), Aidos (analysis and charts), Nurdaulet (prediction model).

## Research question

How do posting hour, weekday, post length, media format, and channel topic relate to the number of views a Telegram post receives after 48 hours? Can a regression model predict these views more accurately than the historical median for each channel?

## Data

We used Telethon to collect public posts from Kazakhstan-related and Russian-language Telegram channels. Our [channel list](collection/channels.csv) contains 25 main channels and 4 backups across five topics: news, sports, business, memes, and regional news. The raw export contains posts from 19 channels.

Each post is identified by `(channel, message_id)`. During a collection run, the script records views, forwards, replies, and reactions with a timestamp. It can revisit a post during the first 72 hours after publication, so one post can have several measurements.

We also joined [Kazakhstan’s 2026 public holiday calendar](data/reference/kz_holidays_2026.csv) to the posts using their local publication date (UTC+5).

| Dataset | Coverage |
| --- | --- |
| [Raw posts](data/raw/posts.csv), as of 11 December 2026 | 2,136 unique posts from 19 channels |
| [Raw measurements](data/raw/measurements.csv), as of 11 December 2026 | 2,870 timestamped observations |
| [Clean dataset](data/clean/posts_clean.csv) used for the saved results | 743 posts from 19 channels, based on 1,477 measurements collected on 5 December |
| Sample used for the charts and model | 163 posts with a view count recorded between 42 and 54 hours after publication |

The raw export includes a collection run from 11 December. The saved clean table, charts, and model results use the earlier 5 December snapshot.

## Main findings

- **Post length.** Short posts had the highest median views overall. Among the 12 channels with both short and long posts, short posts had a higher median in 5 channels and a lower median in 7. The overall pattern therefore varied by channel.
- **Prediction.** We trained on the earliest 114 posts in the 48-hour sample and tested on the next 49. The per-channel median gave the lowest mean absolute error: **147 views**, compared with **697 views** for the main ridge regression model.
- **Coverage.** The clean snapshot covers four local publication dates and contains no posts published on a public holiday. This limits what we can conclude about weekday and holiday effects.

[Analysis and charts](drafts/aidos_analysis.ipynb) · [Prediction model](drafts/nurdaulet_model.ipynb) · [Model metrics](drafts/nurdaulet_model_metrics.csv)

## Repository structure

| Path | Contents |
| --- | --- |
| `collection/` | Telegram collection script and channel list |
| `processing/` | Script for cleaning posts and joining the datasets |
| `data/raw/` | CSV exports for posts, measurements, channels, channel statistics, collection runs, and channel checks |
| `data/reference/` | Kazakhstan public holiday calendar |
| `data/clean/` | Clean post table and cleaning log |
| `docs/` | Data dictionary with column definitions and coverage notes |
| `drafts/` | Cleaning, analysis, and model notebooks, plus saved metrics and predictions |
| `scripts/` | Checks for measurement age and dataset coverage |

## Setup and analysis

From the repository root, create a Python environment:

```bash
python -m venv .venv
```

Activate it using the command for your shell:

| Shell | Command |
| --- | --- |
| Windows Git Bash | `source .venv/Scripts/activate` |
| Windows PowerShell | `.\.venv\Scripts\Activate.ps1` |
| Linux or macOS | `source .venv/bin/activate` |

Install the dependencies and start Jupyter:

```bash
python -m pip install -r requirements.txt
jupyter notebook
```

To explore the saved results, open `drafts/aidos_analysis.ipynb` or `drafts/nurdaulet_model.ipynb`. Both use the committed clean CSV and can run without Telegram credentials.

## Collecting new data

For live collection, copy `.env.example` to `.env` and fill in `TG_API_ID` and `TG_API_HASH`. Run the commands from the repository root:

```bash
python collection/collect.py login                   # One-time Telegram login
python collection/collect.py probe --include-backup  # Check main and backup channels
python collection/collect.py run                     # Collect new posts and update counters
python collection/collect.py export                  # Export SQLite tables to data/raw/
```

To preview recent posts from one channel without saving them:

```bash
python collection/collect.py demo --channel tengrinews --limit 20
```

Collection runs are started manually. The planned interval is about six hours. The [run log](data/raw/runs.csv) records the actual times, including two completed runs about 20 minutes apart on 5 December and a later run on 11 December.

## Cleaning and merging

The cleaning script keeps one row per `(channel, message_id)`, selects the measurement closest to 48 hours after publication, and joins channel information, subscriber counts, and the holiday calendar. It fills `views_48h` only when the selected measurement was taken between 42 and 54 hours after publication. The charts and model use this column to compare posts at a similar age.

To rebuild the clean table and cleaning log from the latest raw exports, run:

```bash
python processing/clean.py
```

This replaces the saved 5 December clean snapshot with a table built from the newer raw data. Rerunning the analysis and model on that table can produce different sample sizes and results.

[Cleaning notebook](drafts/nurzhan_cleaning.ipynb) · [Cleaning log](data/clean/cleaning_log.csv) · [Data dictionary](docs/data_dictionary.md)

## Ethics and privacy

We collect posts from public channels and pause between requests. The collector does not store post author or sender IDs. Telegram credentials, session files, and the SQLite database stay local. We report aggregate results and avoid quoting posts that could identify an individual.
