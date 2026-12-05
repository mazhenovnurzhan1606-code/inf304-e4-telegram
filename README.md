# INF304 E4: What goes viral on Telegram?

**Team:** Damir (data collection), Nurzhan (cleaning and merging), Aidos (analysis and charts), Nurdaulet (model).

## Research question
Which factors (posting hour, weekday, post length, media format, topic) are associated with more views in public Kazakhstan-related and Russian-language Telegram channels? Can views at 48 hours be predicted better than by a simple per-channel median?

## Data
- **Source 1 (API):** public Telegram channels collected with Telethon. 20 main channels and 4 backup channels, listed in `collection/channels.csv` (news, sports, business, memes, regional; Kazakh and Russian).
- **Method 2 (repeated collection over time):** the same posts are re-measured every few hours for 72 hours after publication. Views, forwards, replies and reactions are stored with the measurement time, in SQLite.
- **Second source:** Kazakhstan's official 2026 public holiday calendar, merged by local publication date.
- **Raw data:** `data/raw/` holds the CSV exports (`posts.csv`, `measurements.csv`, `channels.csv`, `channel_stats.csv`, `runs.csv`, `channels_probe.csv`). The SQLite database `telegram_raw.db` is kept locally and not committed.
- **Clean data:** `data/clean/posts_clean.csv` and `data/clean/cleaning_log.csv`.

## Repository structure
```
collection/   collection scripts and channel list
processing/   reproducible cleaning and joins
data/raw/     raw data as collected
data/reference/ official calendar
data/clean/   cleaned data
docs/         data dictionary, cleaning log, ethics notes
drafts/       personal notebooks
analysis.ipynb   final notebook (runs top to bottom)
report/ slides/  final report and slides
```

## Setup
```
python -m venv .venv
source .venv/Scripts/activate    # Windows Git Bash; Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env             # then fill in TG_API_ID and TG_API_HASH
```

## Collection
```
python collection/collect.py login                          # one-time Telegram login
python collection/collect.py probe --include-backup         # check candidate channels
python collection/collect.py run                            # one cycle: stats + new posts + re-measure
python collection/collect.py demo --channel <username> --limit 20   # live demo, writes nothing
python collection/collect.py export                         # write CSV files to data/raw/
```
The `run` command is executed manually several times per day (about every 6 hours). Each run is logged in the `runs` table.

## Cleaning and merging

Run `python processing/clean.py` to rebuild the clean table and the cleaning log from the raw exports. [Cleaning notebook](drafts/nurzhan_cleaning.ipynb) · [Data dictionary](docs/data_dictionary.md)

The current export contains **743 unique messages from 19 channels** and **1,477 measurements** from two completed runs on 5 December 2026. The clean table keeps one row per Telegram message and retains the counter from the observation closest to 48 hours. The `views_48h` column is populated for **163 posts** with an observation between 42 and 54 hours. Use this column for the comparable-age analysis and model. The sample covers four local publication dates and contains no public holidays.

## Ethics and privacy
- Only public channels are read. A pause of at least 1 second is kept between requests.
- Post authors and sender IDs are not stored.
- API keys (`.env`) and session files (`*.session`) are never committed.
- Results are reported as counts and patterns, not as quotes that identify a person.
