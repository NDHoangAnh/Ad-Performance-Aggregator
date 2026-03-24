# Ad Data Aggregator

CLI tool that streams a ~1 GB advertising CSV, aggregates metrics by `campaign_id`, and outputs two ranked Top-10 reports.

---

## Setup Instructions

### Prerequisites
- Python
- Docker *(optional)*

## How to Run

- Extract the ad_data.csv.zip archive directly into the project's root directory. Ensure the resulting file is named `ad_data.csv`
- Run below command

```bash
python process_ads.py --input ad_data.csv --output ./results
```

or 

```bash
python3 process_ads.py --input ad_data.csv --output ./results
```

Outputs to `./results/`:
- `top10_ctr.csv` — Top 10 by CTR descending (`campaign_id, impressions, clicks, ctr`)
- `top10_cpa.csv` — Top 10 by CPA ascending (`campaign_id, spend, conversions, cpa`)

### All options

| Flag | Default | Description |
|---|---|---|
| `--input / -i` | *(required)* | Path to input CSV |
| `--output / -o` | *(required)* | Output directory |
| `--top / -n` | `10` | Number of top entries |

### Docker

```bash
docker build -t ad-processor .

docker run --rm \
  -v $(pwd):/app \
  ad-processor
```

### Tests

```bash
python test_process_ads.py
# Ran 19 tests in 0.005s — OK
```

---

## Technical Details

### Libraries Used
- argparse: For robust CLI argument parsing

- csv: Utilizing DictReader for memory-efficient row-by-row streaming

- decimal: Used for the spend column to ensure financial precision and avoid floating-point errors during large-scale summation

- pathlib: For cross-platform file path management

- unittest: For automated logic verification

### Performance Benchmarks
- Input File Size: 1.05 GB (~26,000,000 rows)

- Processing Time: ~44 seconds

![alt text](result.png)

- Note: Memory usage remains stable regardless of the file size because the data is streamed. RAM consumption is only proportional to the number of unique campaign_id entries, not the total number of rows.

---
