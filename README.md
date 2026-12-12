# INF304 E4: What goes viral on Telegram?

We study how posting time, post length, media format, and channel topic relate to Telegram views. We also test whether a regression model can predict a post’s views after 48 hours more accurately than the historical median for its channel.

**Team:** Damir (data collection), Nurzhan (cleaning and merging), Aidos (analysis and charts), Nurdaulet (prediction model).

## Dataset

As of **11 December 2026**, we collected **2,509 unique posts from 24 public Telegram channels** and recorded **4,290 measurements**. The posts were published between 2 and 11 December in Kazakhstan time (UTC+5).

| Dataset | Coverage |
| --- | --- |
| [Channel list](collection/channels.csv) | 25 main channels and 4 backups |
| [Raw posts](data/raw/posts.csv) | 2,509 unique posts from 24 channels |
| [Raw measurements](data/raw/measurements.csv) | 4,290 timestamped observations across 4 completed collection runs |
| Posts with a 48-hour view count in the latest raw export | 460 unique posts with at least one observation between 42 and 54 hours after publication |
| [Clean dataset](data/clean/posts_clean.csv) | 2,509 unique posts from 24 channels, rebuilt from the latest raw export |
| Sample used for the saved charts | 460 posts with a view count in the 42–54-hour window |
| Sample used for the saved prediction results | 163 posts from the earlier 5 December snapshot |

### How we collected the data

We used Telethon to collect public posts from Kazakhstan-related and Russian-language channels. The channel list covers news, sports, business, memes, and regional news in Kazakh and Russian. Topic and language describe the channel, so individual posts may differ.

Each post has a unique `(channel, message_id)` pair. On its first visit to a channel, the collector looks back 72 hours. On later runs, it can check posts under 96 hours old again. Each measurement records the time and the available counts for views, forwards, replies, and reactions.

We also joined [Kazakhstan’s 2026 public holiday calendar](data/reference/kz_holidays_2026.csv) to the posts using their local publication date.

### How we define 48-hour views

The collector runs manually, so measurements occur at different post ages. For each post, the cleaning script selects the observation closest to 48 hours after publication. It fills `views_48h` only if that observation falls between **42 and 54 hours**, inclusive.

For example, if a post was measured at 35 and 47 hours, we use the view count at 47 hours. If its only measurement was at 35 hours, `views_48h` stays empty.

## Findings from the saved analysis

The saved descriptive charts use the expanded 460-post sample. The saved prediction metrics below use the earlier 163-post sample.

**Post length.** In the pooled expanded sample, long posts had a median of 1,132 views, short posts 1,014, and medium posts 702. Across 21 channels with both short and long posts, short posts had a higher median in 11, a lower median in 10, and the same median in 0. [Analysis and charts](drafts/aidos_analysis.ipynb)

**Prediction.** We trained on the earliest 114 posts and tested on the next 49. The baseline predicted the median 48-hour views of earlier posts from the same channel. It had the smallest average prediction error on this test. [Model notebook](drafts/nurdaulet_model.ipynb) · [Saved metrics](drafts/nurdaulet_model_metrics.csv)

| Prediction method | Mean absolute error on 49 test posts |
| --- | ---: |
| Per-channel median | 147 views |
| Ridge regression with channel indicators | 410 views |
| Main ridge regression | 697 views |

**Coverage limits.** The expanded chart sample has 159 posts from 3 December, 4 from 4 December, and 297 from 9 December in Kazakhstan time. Each observed weekday corresponds to a single date, which limits weekday comparisons.

## Repository structure

| Path | Contents |
| --- | --- |
| `collection/` | Telegram collector and channel list |
| `data/raw/` | Posts, measurements, channel metadata, subscriber counts, channel checks, and run history |
| `data/reference/` | Kazakhstan public holiday calendar |
| `data/clean/` | Saved clean post table and cleaning log |
| `processing/` | Script for cleaning and joining the raw data |
| `docs/` | Data dictionary and notes on the saved snapshot |
| `drafts/` | Cleaning, analysis, and model notebooks, plus saved metrics and test predictions |
| `scripts/` | Checks for post age and measurement coverage |

## Explore the saved results

From the repository root, create a virtual environment:

```bash
python -m venv .venv
```

| Shell | Activation command |
| --- | --- |
| Windows PowerShell | `.\.venv\Scripts\Activate.ps1` |
| Windows Git Bash | `source .venv/Scripts/activate` |
| Linux or macOS | `source .venv/bin/activate` |

Install the dependencies and open Jupyter:

```bash
python -m pip install -r requirements.txt
jupyter notebook
```

Open `drafts/aidos_analysis.ipynb` for the saved charts or `drafts/nurdaulet_model.ipynb` for the saved prediction results. Both notebooks read the current clean CSV when rerun and require no Telegram credentials. The published model outputs reflect the earlier snapshot.

## Rebuild the analysis with the latest data

From the repository root, run:

```bash
python processing/clean.py
```

This reads the latest raw exports and replaces `data/clean/posts_clean.csv` and `data/clean/cleaning_log.csv`. Then rerun the analysis and model notebooks to calculate charts and metrics for the expanded sample.

[Cleaning notebook](drafts/nurzhan_cleaning.ipynb) · [Cleaning log](data/clean/cleaning_log.csv) · [Data dictionary](docs/data_dictionary.md)

## Collect new Telegram data

Copy `.env.example` to `.env` and set `TG_API_ID` and `TG_API_HASH`. Run these commands from the repository root:

```bash
python collection/collect.py login                   # Sign in to Telegram once
python collection/collect.py probe --include-backup  # Check main and backup channels
python collection/collect.py run                     # Collect posts and update counters
python collection/collect.py export                  # Write CSV files to data/raw/
```

To preview 20 recent posts from one channel without saving them:

```bash
python collection/collect.py demo --channel tengrinews --limit 20
```

The [run log](data/raw/runs.csv) records the actual collection times. Two runs completed on 5 December and two on 11 December. The latest run added 373 new posts and recorded 1,420 measurements.

## Ethics and privacy

We collect from public channels and pause between requests. The collector does not store post author or sender IDs. Telegram credentials, session files, and the SQLite database stay local. We report aggregate results and avoid quoting posts that could identify individuals.
