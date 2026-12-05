# Atlas AQAR (أطلس عقار)
### Agentic AI–Driven Real-Estate Research, Valuation & Investment Intelligence System

Atlas AQAR is a bounded, multi-agent artificial intelligence system engineered to conduct real-estate research, hedonic property valuation, macroeconomic modeling, multi-strategy investment advisory, and 7-point verified critique.

---

## 🏛️ Full-Stack System Architecture

See [docs/architecture.md](docs/architecture.md) for the complete system diagram and module contracts.

```
[Streamlit Executive UI / Design Prototype] ──▶ [FastAPI Gateway (/api/v1)]
                                                        │
                                                        ▼
 ┌─────────┐    ┌────────────┐    ┌──────────────────────────┐    ┌────────┐    ┌────────┐
 │ Planner │───▶│ Researcher │───▶│ Analyzer / Advisor Node  │───▶│ Writer │───▶│ Critic │
 └─────────┘    └──────▲─────┘    │ • Hedonic Comps Valuation│    │ (HITL) │    │ 7-Point│
                       │          │ • Macro FX & CBE CDs     │    └────────┘    └───┬────┘
                       │          │ • 3 Payment Strategies   │                      │
                       │          └──────────────────────────┘                      │
                       └────────────────── (re-route on reject, max 3) ─────────────┘
                                                                                    │
                                                                    (accept / insufficient)
                                                                                    ▼
                                                                   [Verified 9-Section Report]
```

---

## 🚀 Key Capabilities & Algorithmic Improvements

1. **Hedonic Comparable-Sales Property Valuation (`src/engine/valuation.py`, `PropertyValuationTool`)**
   - Predicts fair market price (`EGP`) and `EGP/sqm` with confidence intervals and cash-equivalent NPV by normalizing comparable sales across finishing (`core_and_shell`, `semi_finished`, `finished`), delivery readiness, developer solvency tier, and unit scale.
   - Evaluates asking prices into `undervalued`, `fair_value`, or `overpriced` deal verdicts.

2. **Macroeconomic & Currency Dynamics Engine (`src/engine/macro.py`, `MacroContextTool`)**
   - Tracks Egypt FX (`EGP/USD`), expected currency depreciation, CBE overnight deposit rates, Bank CD benchmark yields (`23.5%`), CPI & construction inflation, and district yield/appreciation curves.

3. **Multi-Strategy Financial Advisor (`src/engine/advisor.py`, `InvestmentAdvisorTool`)**
   - Evaluates candidate units across three payment archetypes: **Front-Loaded Cash Discount**, **Balanced Core (20% DP / 5-Yr)**, and **Back-Loaded Leveraged (5–10% DP / Extended)**.
   - Computes **Leveraged Cash-Flow IRR**, **Inflation-Adjusted Real ROI**, **USD-Equivalent Return**, **Economic NPV Cost**, **Bank CD Excess Spread**, and user cash/monthly affordability checks.

4. **7-Point Critic Audit & Human-in-the-Loop Editing (`src/agents/critic.py`, `POST /api/v1/research/{id}/revise`)**
   - Verifies (1) evidence existence (claims + inline `[E...]` tags), (2) citation support overlap, (3) deterministic financial & valuation validator consistency, (4) user constraint adherence, (5) unsupported quantitative claims, (6) conflicting source prices, and (7) 9-section/task completeness.
   - Supports interactive editing of any report section with immediate Critic re-verification and Markdown/JSON export.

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

### 4. Launch Streamlit Dashboard & FastAPI Backend
```bash
.\.venv\Scripts\streamlit.exe run src/dashboard/app.py
.\.venv\Scripts\uvicorn.exe src.api.main:app --reload --port 8000
```

### 5. Open Interactive Figma-Grade Design Prototype
Open `design_prototype/index.html` in any browser (or import `design_prototype/design_tokens.json` and `design_prototype/screens/*.svg` into Figma).

---

## 📊 Measured Benchmark & RAGAS Results (30 Cases)

| Metric | Target | Measured Result |
|---|---|---|
| **Task Pass Rate** | >= 80% | **100.0% (30/30)** |
| **RAGAS Context Precision** | >= 0.75 | **0.918** |
| **RAGAS Context Recall** | >= 0.75 | **1.000** |
| **RAGAS Faithfulness** | >= 0.85 | **1.000** |
| **RAGAS Answer Relevance** | >= 0.75 | **1.000** |
| **Citation Precision** | > 90% | **100.0%** |
| **Verified Financial Accuracy** | 100% | **100.0%** |
| **Critic Flaw Detection (Adversarial)** | 100% | **100.0% (3/3)** |
| **4-Way Ablation (Naive -> RAG -> Tools -> Full)** | Progressive | **0.0% -> 50.0% -> 83.3% -> 100.0%** |

---

## 🐳 Docker Deployment

```bash
docker-compose up --build
```
- API Docs: `http://localhost:8000/docs`
- Streamlit Dashboard: `http://localhost:8501`
