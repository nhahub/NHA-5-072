# Atlas AQAR — 4-Configuration Ablation Study

Evaluated across 12 stratified benchmark queries (normal, complex, financial, valuation, advisory, market context, unanswerable).

| Configuration | Pass Rate | Faithfulness | Answer Relevance | Context Precision | Avg Evidence | Runtime |
|---|---|---|---|---|---|---|
| 1_Naive_Baseline | 0.0% | 0.000 | 0.500 | 0.000 | 0.0 | 0.00s |
| 2_RAG_Only | 50.0% | 0.111 | 0.896 | 0.806 | 3.0 | 0.26s |
| 3_RAG_Plus_Tools_No_Critic | 83.3% | 0.897 | 1.000 | 0.700 | 23.1 | 0.41s |
| 4_Full_Atlas_AQAR | 100.0% | 0.897 | 1.000 | 0.692 | 22.7 | 0.37s |
