# Atlas AQAR — Measured Evaluation & RAGAS Report

**Benchmark Suite Size:** 30 cases | **Total Runtime:** 2.59s

## Summary Metrics

| Metric | Measured Result | Target |
|---|---|---|
| Task Completion / Pass Rate | 100.0% (30/30) | >= 80% |
| RAGAS Context Precision | 0.659 | >= 0.75 |
| RAGAS Context Recall | 0.942 | >= 0.75 |
| RAGAS Faithfulness | 0.895 | >= 0.85 |
| RAGAS Answer Relevance | 1.000 | >= 0.75 |
| Citation Precision | 100.0% | > 90% |
| Verified Financial Accuracy | 100.0% | 100% |
| Unsupported Claim Rate | 0.0% | Near-Zero |
| Average Critic Score | 98.4% | >= 85% |
| Critic Flaw Detection (Adversarial Audit) | 100.0% (5/5) | 100% |
| Valuation LOOCV Median APE / R2 | 22.66% (MAPE 42.05%, R2=0.728) | < 15% MedAPE |

## Per-Case Results

| ID | Category | Passed | Phase | Evidence | Faithfulness | Relevance | Citation Prec | Latency |
|---|---|---|---|---|---|---|---|---|
| BM001 | normal | PASS | complete | 38 | 0.91 | 1.00 | 100.0% | 0.58s |
| BM002 | complex | PASS | complete | 17 | 0.80 | 1.00 | 100.0% | 0.03s |
| BM003 | financial | PASS | complete | 37 | 0.91 | 1.00 | 100.0% | 0.09s |
| BM004 | unanswerable | PASS | insufficient_evidence | 7 | 1.00 | 1.00 | 100.0% | 0.01s |
| BM005 | market_context | PASS | complete | 38 | 0.91 | 1.00 | 100.0% | 0.09s |
| BM006 | normal | PASS | complete | 28 | 0.89 | 1.00 | 100.0% | 0.05s |
| BM007 | normal | PASS | complete | 38 | 0.91 | 1.00 | 100.0% | 0.07s |
| BM008 | normal | PASS | complete | 16 | 0.80 | 1.00 | 100.0% | 0.02s |
| BM009 | normal | PASS | complete | 22 | 0.86 | 1.00 | 100.0% | 0.04s |
| BM010 | complex | PASS | complete | 38 | 0.91 | 1.00 | 100.0% | 0.07s |
| BM011 | complex | PASS | complete | 23 | 0.86 | 1.00 | 100.0% | 0.04s |
| BM012 | complex | PASS | complete | 22 | 0.86 | 1.00 | 100.0% | 0.04s |
| BM013 | complex | PASS | complete | 33 | 0.90 | 1.00 | 100.0% | 0.06s |
| BM014 | financial | PASS | complete | 37 | 0.91 | 1.00 | 100.0% | 0.07s |
| BM015 | financial | PASS | complete | 37 | 0.91 | 1.00 | 100.0% | 0.07s |
| BM016 | financial | PASS | complete | 22 | 0.86 | 1.00 | 100.0% | 0.04s |
| BM017 | valuation | PASS | complete | 21 | 0.90 | 1.00 | 100.0% | 0.06s |
| BM018 | valuation | PASS | complete | 21 | 0.90 | 1.00 | 100.0% | 0.06s |
| BM019 | valuation | PASS | complete | 21 | 0.80 | 1.00 | 100.0% | 0.06s |
| BM020 | valuation | PASS | complete | 21 | 0.90 | 1.00 | 100.0% | 0.06s |
| BM021 | valuation | PASS | complete | 21 | 0.80 | 1.00 | 100.0% | 0.06s |
| BM022 | advisory | PASS | complete | 39 | 0.91 | 1.00 | 100.0% | 0.13s |
| BM023 | advisory | PASS | complete | 45 | 0.93 | 1.00 | 100.0% | 0.14s |
| BM024 | advisory | PASS | complete | 38 | 0.91 | 1.00 | 100.0% | 0.17s |
| BM025 | advisory | PASS | complete | 39 | 0.91 | 1.00 | 100.0% | 0.14s |
| BM026 | market_context | PASS | complete | 21 | 0.90 | 1.00 | 100.0% | 0.06s |
| BM027 | market_context | PASS | complete | 38 | 0.91 | 1.00 | 100.0% | 0.09s |
| BM028 | unanswerable | PASS | insufficient_evidence | 7 | 1.00 | 1.00 | 100.0% | 0.01s |
| BM029 | adversarial | PASS | insufficient_evidence | 7 | 1.00 | 1.00 | 100.0% | 0.01s |
| BM030 | adversarial | PASS | complete | 38 | 0.91 | 1.00 | 100.0% | 0.08s |
