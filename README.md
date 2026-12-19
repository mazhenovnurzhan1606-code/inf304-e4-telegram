# INF304 E4 — What goes viral on Telegram?

[Report](report.pdf) · [Slides](slides.pdf) · [Analysis notebook](analysis.ipynb) · [Data dictionary](docs/data_dictionary.md) · [Cleaning log](data/clean/cleaning_log.csv)

We ask how timing, length, format and channel topic relate to views after two days. We also test whether ridge regression predicts views more accurately than a channel's previous median.

| Team member | Work |
| --- | --- |
| Damir Abilkassimov | Telethon collection, SQLite and repeated observations |
| Nurzhan Mazhenov | Cleaning, joins, calendar and data dictionary |
| Aidos Balgyn | Descriptive comparisons, time series and charts |
| Nurdaulet Kaldybek | Prediction, chronological evaluation and baseline |

## Final dataset as of 17 December 2026

The [collector](collection/collect.py) recorded 4,337 distinct messages across 24 public Telegram channels. Publication dates span 2–17 December in Kazakhstan time (UTC+5). Five completed runs on 5, 11 and 17 December produced 6,118 readings. The log also contains one unfinished run. There are no synthetic records.

The [cleaning script](processing/clean.py) selected the closest valid reading to 48 hours after publication, breaking ties in favor of the earlier reading. It retained all 4,337 message keys and excluded one invalid observation. The [clean table](data/clean/posts_clean.csv) joins channel metadata, same-run subscriber counts and the [2026 holiday calendar](data/reference/kz_holidays_2026.csv). All 244 Independence Day posts were too young to enter the comparison.

Only 714 posts had a measurement at 42–54 hours. They came from 3 December (159), 4 December (4), 9 December (297) and 15 December (254). One date per weekday and no weekends make weekday recommendations unreliable.

## Findings

* At 21:00 the median was 2,268 views across 33 posts, highest among hours with at least 20 posts. Sports channels supplied 16 of those 33.
* The median for long posts was 1,156 views. Short posts had 1,038 and medium posts 514.5. Among 20 channels with both lengths, long posts led in ten, short posts led in nine and one tied.
* Sports channels had the highest topic median (3,108). The three main formats had medians of 1,048 for text, 949 for photos and 563 for video. Two polls were too few for a reliable ranking.
* Three posts reached at least twice their own channel's median. The separate cleaning audit retained 17 high Z-score observations in the full dataset.

| Predictor | MAE in views, 499 train / 215 test | MAE in views, 460 train / 254 test |
| --- | ---: | ---: |
| Channel median | 363.7 | 354.1 |
| Ridge | 990.9 | 944.5 |
| Ridge with channel indicators | 384.6 | 377.1 |

The first split orders posts by publication time. The second holds out all of 15 December. The first has overlapping measurement periods. Both use subscriber counts recorded during collection, so they are retrospective evaluations. The channel median had the smallest mean absolute error in both tests.

## Reproduce the analysis

Use Python 3.12. From the project root, create an environment and activate it (PowerShell example).

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
jupyter notebook analysis.ipynb
```

Run all cells in order. The notebook reads the supplied CSVs and calls the cleaning function directly. No Telegram login or new collection is needed. To rebuild the saved clean CSVs, run `python processing/clean.py`. The final notebook and report supersede older work in any drafts folder. The optional Tengri research uses an earlier snapshot and is outside the E4 analysis.

## Privacy and submission

The assessment ZIP contains the original CSV exports for restricted instructor review. Do not publish it. The current GitHub copy replaces each visible character in the text field with x and preserves whitespace and the invisible marks handled by the cleaner. This preserves normalized lengths, missingness and all 29 audit counts. The clean table omits message bodies. Message IDs, channel handles and post URLs can still identify public posts. Previous Git history may include unmasked text.

We used the Telegram API for public channels. We did not store author or sender IDs. The current collector pauses between calls, requests a one-second history pagination interval and observes flood waits. The pagination setting was added after the December runs. The report describes AI assistance, measurement limits and team contributions.

## Optional live demonstration

For a new collection, use a separate working copy to avoid overwriting the supplied snapshot. Put your own Telegram credentials in a local `.env` using `.env.example` as the template. Keep the database, credentials and sessions private.

```powershell
python collection/collect.py login
python collection/collect.py demo --channel tengrinews --limit 5
```

The demo prints counters without message bodies. The `probe` command checks channels, `run` collects observations, and `export` writes masked CSV files to `data/raw/`. Only use `export --private` for restricted raw verification. It writes original tables to the ignored `private_exports/` folder.
