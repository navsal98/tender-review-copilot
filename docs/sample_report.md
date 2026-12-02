# Tender Review Report

Generated 2026-12-02 from `sample_schedule.csv`

## Summary

| Metric | Value |
|---|---|
| Line items | 24 |
| Tender total | 6,813,900.00 |
| Findings | 8 (high 3, medium 4, low 1) |
| Value on flagged lines | 4,964,600.00 (73% of total) |

## Findings

| ID | Severity | Item | Check | Finding | Decision |
|---|---|---|---|---|---|
| ARI-001 | high | 2.2 | arithmetic | Amount 254,200.00 does not match quantity x rate (6,200.00 x 38.00 = 235,600.00). | pending |
| MIS-001 | high | 3.3 | missing_value | Line is not fully priced (rate, amount). Unpriced items are often deemed included at no cost. | pending |
| OUT-001 | high | 3.1 | rate_outlier | Rate 1,185.00 is 2.2x the benchmark of 540.00 (above the expected range). | pending |
| DUP-001 | medium | 3.2 | duplicate | Item reference 3.2 appears 2 times. | pending |
| DUP-002 | medium | 2.4, 5.4 | duplicate | Same description priced under 2 items (2.4, 5.4); possible double counting. | pending |
| PRO-001 | medium | 6.2, 6.3 | provisional_sum | Provisional sums and contingencies are 11% of the tender total (limit 10%); cost certainty is low. | pending |
| VAG-001 | medium | 6.4 | vague_scope | Open-ended wording ('General items') on a line worth 2.3% of the tender. | pending |
| UNI-001 | low | 5.3 | unit | Unit 'sq yd' is not in the standard unit list. | pending |

## Clarification questions for the bidder (template)

1. **ARI-001** Please confirm the amount for item 2.2: quantity x rate gives 235,600.00, but 254,200.00 is stated.
2. **MIS-001** Item 3.3 is not fully priced. Please confirm whether it is included elsewhere or provide the missing rate.
3. **OUT-001** The rate for item 3.1 differs significantly from comparable rates. Please provide a build-up of this rate.
4. **DUP-001** Item reference 3.2 is listed more than once. Please confirm which entry is correct and withdraw the other.
5. **DUP-002** Items 2.4, 5.4 appear to cover the same work. Please confirm whether both are required or one should be removed.
6. **PRO-001** Provisional sums form a large share of the tender. Please break down items 6.2, 6.3 into measured work where possible.
7. **VAG-001** Please define the scope of item 6.4 more precisely; the current wording ('General items') leaves it open.
8. **UNI-001** Please confirm the unit of measurement for item 5.3 and restate the rate in a standard unit.

---
Findings are suggestions from automated checks. A reviewer accepts or rejects each one, and decisions are recorded in a hash-chained audit log.
