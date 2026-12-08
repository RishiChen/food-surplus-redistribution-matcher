# Food Surplus Redistribution Matcher

A Python CLI-based system that matches surplus food batches reported by restaurants with NGO requests before their use-by time.

## Project Structure

- `Backend/food_batches.py` — Register food batches (`quantity`, `food_type`, `prep_time`, `use_by_time`), track expiry, and manage stock.
- `Backend/ngo_requests.py` — Register NGO requests (`quantity`, `preference`, `location`, `ngo_name`) and track fulfillment status.
- `Backend/matcher.py` — Match open NGO requests to eligible non-expired batches without exceeding available stock.
- `Backend/tracker_report.py` — Track allocations, handle cancellations (with stock restoration), report food saved vs. unallocated, and run the interactive CLI.

## How to Run

```bash
python Backend/tracker_report.py
```
