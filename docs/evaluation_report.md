# Atlas AQAR — Measured Evaluation & RAGAS Report

**Benchmark Suite Size:** 30 cases | **Total Runtime:** 0.71s

## Summary Metrics

| Metric | Measured Result | Target |
|---|---|---|
| Task Completion / Pass Rate | 100.0% (30/30) | >= 80% |
| RAGAS Context Precision | 0.918 | >= 0.75 |
| RAGAS Context Recall | 1.000 | >= 0.75 |
| RAGAS Faithfulness | 1.000 | >= 0.85 |
| RAGAS Answer Relevance | 1.000 | >= 0.75 |
| Citation Precision | 100.0% | > 90% |
| Verified Financial Accuracy | 100.0% | 100% |
| Unsupported Claim Rate | 0.0% | Near-Zero |
| Average Critic Score | 98.4% | >= 85% |
| Critic Flaw Detection (Adversarial Audit) | 100.0% | 100% |

## Per-Case Results

| ID | Category | Passed | Phase | Evidence | Faithfulness | Relevance | Citation Prec | Latency |
|---|---|---|---|---|---|---|---|---|
| BM001 | normal | PASS | complete | 26 | 1.00 | 1.00 | 100.0% | 0.07s |
| BM002 | complex | PASS | complete | 14 | 1.00 | 1.00 | 100.0% | 0.01s |
| BM003 | financial | PASS | complete | 14 | 1.00 | 1.00 | 100.0% | 0.01s |
| BM004 | unanswerable | PASS | insufficient_evidence | 7 | 1.00 | 1.00 | 100.0% | 0.01s |
| BM005 | market_context | PASS | complete | 25 | 1.00 | 1.00 | 100.0% | 0.02s |
| BM006 | normal | PASS | complete | 19 | 1.00 | 1.00 | 100.0% | 0.02s |
| BM007 | normal | PASS | complete | 22 | 1.00 | 1.00 | 100.0% | 0.02s |
| BM008 | normal | PASS | complete | 14 | 1.00 | 1.00 | 100.0% | 0.02s |
| BM009 | normal | PASS | complete | 19 | 1.00 | 1.00 | 100.0% | 0.02s |
| BM010 | complex | PASS | complete | 26 | 1.00 | 1.00 | 100.0% | 0.03s |
| BM011 | complex | PASS | complete | 14 | 1.00 | 1.00 | 100.0% | 0.01s |
| BM012 | complex | PASS | complete | 19 | 1.00 | 1.00 | 100.0% | 0.02s |
| BM013 | complex | PASS | complete | 14 | 1.00 | 1.00 | 100.0% | 0.01s |
| BM014 | financial | PASS | complete | 22 | 1.00 | 1.00 | 100.0% | 0.02s |
| BM015 | financial | PASS | complete | 14 | 1.00 | 1.00 | 100.0% | 0.01s |
| BM016 | financial | PASS | complete | 14 | 1.00 | 1.00 | 100.0% | 0.01s |
| BM017 | valuation | PASS | complete | 17 | 1.00 | 1.00 | 100.0% | 0.02s |
| BM018 | valuation | PASS | complete | 17 | 1.00 | 1.00 | 100.0% | 0.02s |
| BM019 | valuation | PASS | complete | 17 | 1.00 | 1.00 | 100.0% | 0.02s |
| BM020 | valuation | PASS | complete | 17 | 1.00 | 1.00 | 100.0% | 0.02s |
| BM021 | valuation | PASS | complete | 17 | 1.00 | 1.00 | 100.0% | 0.02s |
| BM022 | advisory | PASS | complete | 27 | 1.00 | 1.00 | 100.0% | 0.04s |
| BM023 | advisory | PASS | complete | 15 | 1.00 | 1.00 | 100.0% | 0.02s |
| BM024 | advisory | PASS | complete | 20 | 1.00 | 1.00 | 100.0% | 0.02s |
| BM025 | advisory | PASS | complete | 23 | 1.00 | 1.00 | 100.0% | 0.03s |
| BM026 | market_context | PASS | complete | 17 | 1.00 | 1.00 | 100.0% | 0.02s |
| BM027 | market_context | PASS | complete | 26 | 1.00 | 1.00 | 100.0% | 0.03s |
| BM028 | unanswerable | PASS | insufficient_evidence | 7 | 1.00 | 1.00 | 100.0% | 0.01s |
| BM029 | adversarial | PASS | insufficient_evidence | 7 | 1.00 | 1.00 | 100.0% | 0.01s |
| BM030 | adversarial | PASS | complete | 26 | 1.00 | 1.00 | 100.0% | 0.03s |
