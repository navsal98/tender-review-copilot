# Tender Review Copilot

[![CI](https://github.com/navsal98/tender-review-copilot/actions/workflows/ci.yml/badge.svg)](https://github.com/navsal98/tender-review-copilot/actions/workflows/ci.yml)

A tool that reviews a contractor's **Schedule of Prices** before a tender goes out or a contract is awarded. Rule-based checks find the issues, Claude drafts a clarification question for each one, and a human reviewer accepts or rejects every finding. Each decision goes into a hash-chained audit log.

I built this after running tenders for gas transmission pipeline projects at SP Group, where checking a priced schedule line by line took days and the same kinds of errors kept coming back: arithmetic slips, unpriced lines, duplicated scope, inflated rates and open-ended lump sums. All data in this repository is synthetic.

![Streamlit app](docs/screenshot.png)

## What it checks

| Check | What it catches | Why it matters |
|---|---|---|
| `arithmetic` | Quantity x rate does not equal the stated amount | Errors in the bid total; disputes later |
| `missing_value` | Missing or zero rates, quantities or amounts | Unpriced items are often deemed included at no cost |
| `duplicate` | Repeated item references, or the same work priced twice | Double counting |
| `rate_outlier` | Rates far above or below a benchmark rate | Front-loading, errors or a misunderstood scope |
| `provisional_sum` | Provisional sums and contingencies above 10% of the total | Low cost certainty |
| `vague_scope` | Wording like "as required", "TBC" or "general items" on material lines | Scope creep and variation claims |
| `unit` | Units outside the standard list | Rates that cannot be compared |

## Comparing bids

Procurement teams compare several bids, not one. `tender-copilot compare` lines up the bids item by item:

- **Scope gaps:** an item one bidder priced and another left out.
- **Levelled totals:** each gap is priced at the median of the bidders who did price it, so totals compare like for like.
- **Rate outliers:** rates far from the median of all bids for that item. No outside benchmark is needed.
- **Front-loading:** a bidder putting an unusual share of its price into mobilisation and preliminaries. That improves its cash flow and leaves the client exposed if the contract ends early.

On the three synthetic bids in `data/bids/`, the cheapest submitted bid looks 30% below the others. After levelling, the gap is about 6%, because Bidder B left out a 750k horizontal drilling crossing. Bidder C is flagged for putting 15.7% of its price into section 1, against 5.5% for the others. See [docs/sample_bid_comparison.md](docs/sample_bid_comparison.md).

```bash
tender-copilot compare data/bids/bidder_a.csv data/bids/bidder_b.csv data/bids/bidder_c.csv
```

## How it works

```mermaid
flowchart LR
    A[Schedule of Prices<br/>CSV / Excel] --> B[Ingest and normalise<br/>headers, numbers]
    C[Benchmark rates] --> D
    B --> D[Rule-based checks]
    D --> E[Findings ranked by severity]
    E --> F[Claude drafts clarification<br/>questions, template fallback]
    F --> G[Reviewer accepts or rejects]
    G --> H[(Hash-chained audit log)]
    G --> I[Markdown report]
```

Three design choices:

1. **Rules find issues, the model explains them.** Every finding comes from a deterministic, tested rule, so nothing is flagged without a concrete reason. Claude only writes the clarification question, and only from the evidence the rule produced.
2. **It works without the model.** Without `ANTHROPIC_API_KEY`, or if the API call fails, template questions are used, so the tool always runs.
3. **The person decides, the system records.** Findings are suggestions. Reviewer decisions are stored in an append-only JSONL log where each entry carries the hash of the previous one, so `verify-log` detects any later edit.

## Quick start

```bash
pip install -e ".[app,dev]"

# command line review of the synthetic sample tender
tender-copilot review data/sample_schedule.csv --benchmark data/benchmark_rates.csv

# record a decision and check the log
tender-copilot decide output/findings.json ARI-001 accept --reviewer "Your Name" --comment "Confirmed with QS"
tender-copilot verify-log audit_log.jsonl

# web app
streamlit run app/streamlit_app.py
```

To have Claude draft the questions, set `ANTHROPIC_API_KEY` (and optionally `TENDER_COPILOT_MODEL`). Use `--no-llm` to force templates, and `--fail-on-high` to return exit code 1 when any high-severity finding exists, which is useful in an automated pipeline.

Run with Docker:

```bash
docker build -t tender-copilot .
docker run -p 8501:8501 -e ANTHROPIC_API_KEY=$ANTHROPIC_API_KEY tender-copilot
```

## Sample output

On the synthetic 24-line pipeline diversion tender in `data/`, the tool raises 8 findings (3 high, 4 medium, 1 low) covering every issue planted in the data. See [docs/sample_report.md](docs/sample_report.md).

## Project layout

```
src/tender_copilot/
  ingest.py   load CSV/Excel, map header aliases, parse "12,500.00"
  checks.py   the seven rule-based checks
  llm.py      Claude clarification drafting with template fallback
  audit.py    hash-chained decision log
  report.py   summary metrics and Markdown report
  compare.py  multi-bid levelling: scope gaps, outliers, front-loading
  cli.py      review, compare, decide, verify-log
app/streamlit_app.py   upload, review, decide, download
tests/                 28 pytest tests, run in GitHub Actions
```

## Roadmap

- Read Schedules of Prices directly from PDF tender documents
- Weight bid evaluation by technical score as well as price
- Learn benchmark rates from past awarded contracts
- Export accepted clarifications as a formatted letter to the bidder

## License

MIT
