1. Problem Analysis & Decomposition
I need to build a CLI application to process a 1GB CSV file containing advertising data. The goal is to aggregate metrics by campaign_id and output two specific Top-10 lists based on Calculated Metrics (CTR and CPA).
Core Challenges:
- Memory Constraint: 1GB is too large to load entirely into a standard data frame (like a basic pandas read_csv) without risking OOM (Out of Memory) errors or heavy swap usage.
- Aggregation: We must group by campaign_id, which requires maintaining a state for each unique ID encountered.
- Calculation: Precision is required for financial data (spend) and ratios (CTR, CPA).
Edge Cases: Division by zero (conversions = 0), malformed CSV rows, and missing values.

2. The Bottleneck (The "Lock" Problem)
The primary "lock" is the I/O and Memory Trade-off. Reading the file line-by-line saves memory but can be slow; loading it all is fast but crashes the system. We need a Streaming/Chunking Strategy that balances CPU utilization with a fixed memory footprint.

3. General Solution Strategy
- Language Choice: Python
- Streaming Aggregation: Read the file in chunks or line-by-line. Use a Hash Map (Dictionary) to store running totals for each campaign_id.
- Data Types: Use appropriate types to save space (e.g., 64-bit integers for counts, decimals/floats for spend).
- Post-Processing: Once the file is fully read, calculate the final ratios (CTR/CPA) and sort the Hash Map to extract the Top 10.

4. Detailed Implementation Steps
- Step 1: Setup CLI Interface
Accept --input (path to CSV) and --output (directory for results) arguments.

- Step 2: Stream & Aggregate
Open a file stream.
Iterate through rows without loading the whole file.
Maintain a Map structure: Map<campaign_id, {impressions, clicks, spend, conversions}>.
Validate each row: skip or log rows with non-numeric data in metric columns.

- Step 3: Final Calculations
Iterate through the Map.
Compute $CTR = \frac{total\_clicks}{total\_impressions}$.
Compute $CPA = \frac{total\_spend}{total\_conversions}$ (Handle $conversions = 0$ by setting CPA to null/infinity to exclude from "lowest" ranking).

- Step 4: Sorting & Extraction
Sort the aggregated results twice:
By CTR descending (Top 10).
By CPA ascending (Top 10, excluding zero-conversion records).

- Step 5: Output Generation
Write top10_ctr.csv and top10_cpa.csv to the output directory using standard CSV formatting.

5. Expected Results
- Correctness: Final CSVs must match the schema provided in the challenge.
- Efficiency: The solution should ideally process 1GB in under 60 seconds (depending on hardware) while keeping RAM usage stable (e.g., < 500MB).
- Robustness: The CLI must not crash if it encounters an empty line or a corrupted row.

6. Critical Technical Notes
- Memory Management: Do not use file.read(). Use readline() or a chunked buffer.
- CPU Optimization: If using Python, consider polars or pandas with chunksize. If using Go, use a struct for the map value to minimize allocation overhead.
- Data Integrity: Ensure the spend column is handled as a high-precision float to avoid rounding errors during massive summation.
