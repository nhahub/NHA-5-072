# Atlas AQAR — Full-Stack System Architecture

This document presents the complete end-to-end **System Architecture** (addressing data stores, FastAPI service routes, deterministic quantitative engines, 6-node LangGraph orchestration, Human-in-the-Loop controls, and honest RAGAS/LOOCV evaluation) as distinct from the internal agent execution flow.

## 1. End-to-End System Architecture

```mermaid
flowchart TB
    subgraph ClientLayer["Client & Experience Layer"]
        UI["Production Web Console (src/web)<br/>& Streamlit Executive Console (src/dashboard)"]
        PROTO["Interactive Design Prototype (8 Artboards)<br/>(Figma-Ready SVGs + W3C Design Tokens)"]
        API_CLIENT["External API Consumers / Swagger"]
    end

    subgraph APILayer["FastAPI Service Layer (/api/v1)"]
        GW["FastAPI Gateway + CORS + Static Web Mount"]
        R_RES["/research, /research/{id}/revise (HITL), /research/{id}/feedback"]
        R_PROP["/properties/search & /{id}"]
        R_FIN["/financial/installments, /roi, /scenarios, /valuation, /valuation/diagnostics, /macro, /advisor"]
        R_BM["/benchmarks/summary & /health"]
    end

    subgraph OrchestrationLayer["LangGraph Bounded Stateful Orchestration (6 Nodes)"]
        PLAN["01 PlannerAgent<br/>(Intent, Constraint & Multi-District Extraction)"]
        RES["02 ResearcherAgent<br/>(ReAct Cross-District Foraging + Isolation)"]
        ANA["03 AnalyzerNode<br/>(Hybrid Valuation, Installments, ROI, 4-Regime Stress)"]
        ADV["04 AdvisorNode<br/>(Cross-District Multi-Horizon & 3-Strategy Scoring)"]
        WRT["05 WriterAgent<br/>(9-Section Citation-Grounded Draft + HITL)"]
        CRT["06 CriticAgent<br/>(7-Point Programmatic Audit)"]
        FIN_OUT["Finalize / Insufficient Evidence Exit"]

        PLAN --> RES --> ANA --> ADV --> WRT --> CRT
        CRT -->|"reject (targeted re-research, max 3 retries)"| RES
        CRT -->|"accept / accept_with_notes"| FIN_OUT
        RES -->|"zero match / exhausted"| FIN_OUT
    end

    subgraph EngineAndTools["Deterministic Engines & 12-Tool Registry"]
        E_VAL["Hybrid Ridge + Comps Valuation Engine<br/>(15-Feature L2 Ridge + LOOCV Diagnostics)"]
        E_FIN["Installment, NPV, FX Breakeven & 4-Regime Scenario Engine"]
        E_ADV["Multi-Strategy Financial Advisor<br/>(Front-Loaded Cash vs Balanced vs Back-Loaded)"]
        E_MAC["Macroeconomic & FX Benchmark Engine<br/>(EGP/USD, CBE CD, CPI, District Yields)"]
        E_VALID["Deterministic Validators"]
    end

    subgraph DataLayer["Knowledge, RAG & Observability Layer"]
        JSON_DB["Verified Corpus<br/>(32 Properties, 17 Developers, Macro & Reports)"]
        CHROMA["ChromaDB Vector Store<br/>(62 Embedded Chunks, Metadata-Filtered)"]
        WEB["Controlled Web Search & Scraper<br/>(Sanitized Data Isolation)"]
        EVAL["RAGAS + 30-Case Benchmark & 4-Way Ablation"]
    end

    UI --> GW
    API_CLIENT --> GW
    GW --> R_RES & R_PROP & R_FIN & R_BM
    R_RES --> PLAN
    R_FIN --> E_VAL & E_FIN & E_ADV & E_MAC
    RES --> CHROMA & JSON_DB & WEB
    ANA --> E_VAL & E_FIN & E_MAC
    ADV --> E_ADV
    CRT --> E_VALID
    EVAL --> PLAN
```

## 2. Algorithmic Enhancements

1. **Hybrid Weighted Ridge + Comparable-Sales Valuation (`src/engine/valuation.py`)**:
   - Fits a closed-form L2-regularized Ridge hedonic regression in NumPy over 15 log-linear features (area, bedrooms, bathrooms, district encoding, property type, finishing, delivery readiness, payment-plan duration normalization, and developer solvency tier) and ensembles it with similarity-weighted comparable sales.
   - Emits per-factor EGP feature contributions (`feature_contributions`), Ridge vs. Comps component estimates, cash-equivalent NPV price, confidence interval, and deal fairness verdict (`undervalued`, `fair_value`, `overpriced`).
   - Verified via full 32-unit **Leave-One-Out Cross-Validation (`compute_valuation_loocv()`)**: `10.71% MedAPE`, `16.18% MAPE`, `R² = 0.879`, `65.6%` within ±20% band (`GET /api/v1/financial/valuation/diagnostics`).

2. **Macroeconomic, FX Breakeven & 4-Regime Stress Engine (`src/engine/macro.py`, `src/engine/roi.py`, `src/engine/scenarios.py`)**:
   - Incorporates EGP/USD spot & projected annual depreciation, CBE policy deposit rates, Bank CD benchmark yields (`23.5%`), headline CPI inflation (`16.5%`), and district appreciation/rental yield regimes across 7 Egyptian districts.
   - Computes **Inflation-Adjusted Real ROI**, **USD-Equivalent Return**, **FX Breakeven Depreciation Threshold (`fx_breakeven_depreciation_pct`)**, **Present Value (NPV) of Installment Streams**, and **Leveraged Annualized Cash-Flow IRR** via bisection on actual timed installments and post-handover rental cash flows.
   - Supports 3 baseline macro/rental scenarios by default (`Conservative`, `Base Case`, `Optimistic`) plus an optional 4th **`FX & Inflation Stress`** regime (`include_macro_stress=True`) used in agentic analysis and `/api/v1/financial/scenarios`.

3. **Cross-District Multi-Horizon Financial Advisor (`src/engine/advisor.py`)**:
   - Evaluates up to 6 diverse candidate properties across districts (or within a requested district) across three payment archetypes:
     - **Front-Loaded Cash Discount**: Captures ~22% cash discount, eliminates ongoing installments, best for immediate rental yield or conservative cash buyers.
     - **Balanced Core (20% DP / 5-Yr)**: Moderate entry outlay and moderate cash-flow commitment.
     - **Back-Loaded Leveraged (5–10% DP / 8–10 Yr)**: Maximizes EGP inflation erosion on fixed nominal installments and optimizes leveraged IRR for capital growth buyers.
   - Computes total closing cash (`+10.5%` maintenance & closing fees), USD preserved return, 2/5/8-year exit projections, and user affordability (`affordable`, `stretched`, `exceeds_capacity`).

4. **7-Point Critic Audit & Honest RAGAS / Adversarial Evaluation (`src/agents/critic.py`, `src/evaluation/metrics.py`)**:
   - Programmatically enforces: (1) Evidence existence across both `CitedClaim` objects and strictly required inline `[E...]` narrative brackets; (2) Citation content support overlap; (3) Deterministic financial & valuation validator consistency; (4) Constraint satisfaction; (5) Narrative unsupported quantitative claim scanning (`0.0%`); (6) Conflicting source price disclosure; (7) 9-section and task-plan completeness.
   - Audited with strict token + numeric-fidelity RAGAS scoring across 30 stratified benchmark cases (`scripts/run_evaluation.py`), a 5-class Critic Adversarial Efficacy Suite (`100.0%`, `5/5`), and a 4-configuration ablation suite (`scripts/run_ablation.py`).

5. **Human-in-the-Loop (HITL) Report Revision & Feedback (`POST /api/v1/research/{id}/revise`, `/feedback`)**:
   - Users can edit any of the 9 report sections directly in the Web Console, Streamlit dashboard, or API, persist edits with `human_edited` audit provenance, immediately re-run the 7-point Critic verification, and submit ratings/notes via `POST /api/v1/research/{id}/feedback`.
   - Accompanied by an 8-artboard Figma-importable SVG design system & interactive HTML prototype in `design_prototype/`.
