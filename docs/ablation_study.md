# Atlas AQAR — 4-Configuration Ablation Study

Evaluated across 12 stratified benchmark queries (normal, complex, financial, valuation, advisory, market context, unanswerable).

| Configuration | Pass Rate | Faithfulness | Answer Relevance | Context Precision | Avg Evidence | Runtime |
|---|---|---|---|---|---|---|
| 1_Naive_Baseline | 0.0% | 0.000 | 0.639 | 0.000 | 0.0 | 0.00s |
| 2_RAG_Only | 50.0% | 0.833 | 0.861 | 0.806 | 3.0 | 0.31s |
| 3_RAG_Plus_Tools_No_Critic | 83.3% | 1.000 | 1.000 | 0.904 | 18.2 | 0.25s |
| 4_Full_Atlas_AQAR | 100.0% | 1.000 | 1.000 | 0.905 | 17.8 | 0.28s |
