# Atlas AQAR (أطلس عقار)
### Agentic AI–Driven Real-Estate Research, Valuation & Investment Intelligence System

Atlas AQAR is a bounded, multi-agent artificial intelligence system engineered to conduct real-estate research, hedonic property valuation, macroeconomic modeling, multi-strategy investment advisory, and 7-point verified critique.

---

## 🏛️ Full-Stack System Architecture

See [docs/architecture.md](docs/architecture.md) for the complete system diagram and module contracts.

```
[Production Web UI (:8000) / Streamlit (:8501) / Design Prototype] ──▶ [FastAPI Gateway (/api/v1)]
                                                                       │
                                                                       ▼
 ┌─────────┐    ┌────────────┐    ┌──────────────────┐    ┌───────────────┐    ┌────────┐    ┌────────┐
 │ Planner │───▶│ Researcher │───▶│   AnalyzerNode   │───▶│  AdvisorNode  │───▶│ Writer │───▶│ Critic │
 └─────────┘    └──────▲─────┘    │ • Hybrid Ridge + │    │ • Cross-Dist. │    │ (HITL) │    │ 7-Point│
                       │          │   Comps Valuation│    │   Multi-Horiz │    └────────┘    └───┬────┘
                       │          │ • Macro FX & CDs │    │ • 3 Payment   │                      │
                       │          │ • 4-Regime Stress│    │   Strategies  │                      │
                       │          └──────────────────┘    └───────────────┘                      │
                       └─────────────────────── (re-route on reject, max 3) ─────────────────────┘
                                                                                                 │
                                                                                 (accept / insufficient)
                                                                                                 ▼
                                                                                [Verified 9-Section Report]
```

---

## 🚀 Key Capabilities & Algorithmic Improvements

1. **Hybrid Weighted Ridge + Comparable-Sales Valuation (`src/engine/valuation.py`, `PropertyValuationTool`)**
   - Combines a closed-form 15-feature L2 Ridge hedonic regressor in NumPy (including payment-plan normalization) with similarity-weighted comparable sales to predict fair market price (`EGP`), `EGP/sqm`, per-factor feature attributions, confidence intervals, and cash-equivalent NPV.
   - Evaluates asking prices into `undervalued`, `fair_value`, or `overpriced` deal verdicts; audited across all 32 catalog properties via **LOOCV (`10.71% MedAPE`, `16.18% MAPE`, `R² = 0.879`)**.

2. **Macroeconomic, FX Breakeven & 4-Regime Stress Engine (`src/engine/macro.py`, `src/engine/roi.py`, `src/engine/scenarios.py`)**
   - Tracks Egypt FX (`EGP/USD` 50.5), expected currency depreciation, CBE overnight deposit rates, Bank CD benchmark yields (`23.5%`), CPI & construction inflation, and district yield/appreciation curves across 7 Egyptian districts.
   - Computes **FX Breakeven Depreciation Threshold**, **Inflation-Adjusted Real ROI**, **USD-Equivalent Return**, **Economic NPV Cost**, and **Leveraged Cash-Flow IRR**, plus an optional 4th **`FX & Inflation Stress`** regime.

3. **Cross-District Multi-Horizon Financial Advisor (`src/engine/advisor.py`, `InvestmentAdvisorTool`)**
   - Executes as a dedicated 6-node LangGraph stage (`AdvisorNode`), comparing up to 6 diverse properties across Egypt's districts (or within a requested location) across **Front-Loaded Cash Discount**, **Balanced Core (20% DP / 5-Yr)**, and **Back-Loaded Leveraged (5–10% DP / Extended)** archetypes.
   - Outputs closing/maintenance cash outlays (`+10.5%`), USD preserved return, 2/5/8-year horizon projections, Bank CD excess spread, and user cash/monthly affordability checks.

4. **7-Point Critic Audit, HITL Revision & Feedback (`src/agents/critic.py`, `/research/{id}/revise`, `/feedback`)**
   - Strictly enforces inline `[E...]` bracket citations on every quantitative sentence (`0.0%` unsupported claims), citation support overlap, deterministic validator consistency, user constraint adherence, conflicting source disclosures, and 9-section/task completeness.
   - Supports interactive editing of any report section with immediate Critic re-verification, star-rating/note feedback (`POST /api/v1/research/{id}/feedback`), and valuation diagnostics (`GET /api/v1/financial/valuation/diagnostics`).

---

## 🛠️ Quick Start Guide

### 1. Ingest Knowledge Base into ChromaDB (62 Chunks)
```bash
.\.venv\Scripts\python.exe scripts/ingest_data.py
```

### 2. Run Automated Unit, Integration & Dashboard Tests
```bash
.\.venv\Scripts\python.exe -m pytest tests/ -v
```

### 3. Run 30-Case RAGAS Benchmark & 4-Way Ablation Study
```bash
.\.venv\Scripts\python.exe scripts/run_evaluation.py
.\.venv\Scripts\python.exe scripts/run_ablation.py
```

### 4. Launch Production Web Console, FastAPI & Streamlit Dashboard
```bash
.\.venv\Scripts\uvicorn.exe src.api.main:app --reload --port 8000
.\.venv\Scripts\streamlit.exe run src/dashboard/app.py
```
- **Production Web Console:** `http://localhost:8000/` (interactive 6-node research, cross-district advisor, LOOCV Valuation Lab, 4-regime Studio, Audit, Benchmarks & HITL editor)
- **Streamlit Executive Dashboard:** `http://localhost:8501/`

### 5. Open Interactive Figma-Grade Design Prototype (8 Artboards)
Open `design_prototype/index.html` in any browser (or import `design_prototype/design_tokens.json` and `design_prototype/screens/*.svg` into Figma).

---

## 📊 Measured Benchmark, LOOCV & Honest RAGAS Results (30 Cases)

| Metric | Target | Measured Result |
|---|---|---|
| **Task Pass Rate** | >= 80% | **100.0% (30/30)** |
| **RAGAS Context Precision (Strict Query-Aligned)** | Honest | **0.657** |
| **RAGAS Context Recall** | >= 0.75 | **0.942** |
| **RAGAS Faithfulness (Numeric + Concept Overlap)** | >= 0.85 | **0.877** |
| **RAGAS Answer Relevance** | >= 0.75 | **1.000** |
| **Citation Precision & Unsupported Claim Rate** | > 90% / 0% | **100.0% / 0.0%** |
| **Hedonic Ridge + Comps LOOCV (32 Units)** | Strong Fit | **10.71% MedAPE · 16.18% MAPE · R² = 0.879** |
| **Critic Adversarial Flaw Detection** | 100% | **100.0% (5/5 Defect Classes Caught)** |
| **4-Way Ablation (Naive -> RAG -> Tools -> Full)** | Progressive | **0.0% -> 50.0% -> 83.3% -> 100.0%** |

---

## 🐳 Docker Deployment

```bash
docker-compose up --build
```
- API Docs: `http://localhost:8000/docs`
- Streamlit Dashboard: `http://localhost:8501`
