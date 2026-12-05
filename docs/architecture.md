# Atlas AQAR — Full-Stack System Architecture

This document presents the complete end-to-end **System Architecture** (addressing data stores, API layer, deterministic engines, multi-agent LangGraph orchestration, Human-in-the-Loop controls, and RAGAS evaluation) as distinct from the internal 5-stage agent execution flow.

## 1. End-to-End System Architecture

```mermaid
flowchart TB
    subgraph ClientLayer["Client & Experience Layer"]
        UI["Streamlit Executive Console<br/>(Research, Valuation, Advisor, HITL Editor, Eval Hub)"]
        PROTO["Interactive Design Prototype<br/>(Figma-Grade Screens & Tokens)"]
        API_CLIENT["External API Consumers / Swagger"]
    end

    subgraph APILayer["FastAPI Service Layer (/api/v1)"]
        GW["FastAPI Gateway + CORS"]
        R_RES["/research & /research/{id}/revise (HITL)"]
        R_PROP["/properties/search & /{id}"]
        R_FIN["/financial/installments, /roi, /scenarios, /valuation, /macro, /advisor"]
        R_HEALTH["/health"]
    end

    subgraph OrchestrationLayer["LangGraph Bounded Stateful Orchestration"]
        PLAN["01 PlannerAgent<br/>(Intent + Constraint Extraction)"]
        RES["02 ResearcherAgent<br/>(ReAct Foraging + Isolation)"]
        ANA["03 Analyzer / Financial Advisor Node<br/>(Comps Valuation + Macro + 3 Strategies)"]
        WRT["04 WriterAgent<br/>(9-Section Citation-Grounded Draft + HITL)"]
        CRT["05 CriticAgent<br/>(7-Point Programmatic Audit)"]
        FIN_OUT["Finalize / Insufficient Evidence Exit"]

        PLAN --> RES --> ANA --> WRT --> CRT
        CRT -->|"reject (targeted re-research, max 3 retries)"| RES
        CRT -->|"accept / accept_with_notes"| FIN_OUT
        RES -->|"zero match / exhausted"| FIN_OUT
    end

    subgraph EngineAndTools["Deterministic Engines & 12-Tool Registry"]
        E_VAL["Hedonic Valuation Engine<br/>(Comps + Finishing/Delivery/Tier Norm)"]
        E_FIN["Installment, NPV & Leveraged IRR Engine"]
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
    GW --> R_RES & R_PROP & R_FIN & R_HEALTH
    R_RES --> PLAN
    R_FIN --> E_VAL & E_FIN & E_ADV & E_MAC
    RES --> CHROMA & JSON_DB & WEB
    ANA --> E_VAL & E_FIN & E_ADV & E_MAC
    CRT --> E_VALID
    EVAL --> PLAN
```

## 2. Algorithmic Enhancements

1. **Hedonic & Comparable-Sales Valuation (`src/engine/valuation.py`)**:
   - Normalizes comparable unit prices/sqm across finishing (`core_and_shell`, `semi_finished`, `finished`), delivery readiness (`Ready to Move` vs off-plan years), developer solvency tier (`AAA`..`A`), and unit area economies of scale.
   - Scores similarity across location, sub-location, property type, area, and bedroom count to produce a fair-market price prediction, confidence band, cash-equivalent NPV price, and deal fairness verdict (`undervalued`, `fair_value`, `overpriced`).

2. **Macroeconomic & Opportunity-Cost Modeling (`src/engine/macro.py`, `src/engine/roi.py`)**:
   - Incorporates EGP/USD spot & projected annual depreciation, CBE policy deposit rates, Bank CD benchmark yields (~23.5%), headline CPI inflation, and district appreciation/rental yield regimes.
   - Computes **Inflation-Adjusted Real ROI**, **USD-Equivalent Return**, **Present Value (NPV) of Installment Streams**, and **Leveraged Annualized Cash-Flow IRR** via bisection on actual timed installments and post-handover rental cash flows.

3. **Multi-Strategy Investment & Payment Advisor (`src/engine/advisor.py`)**:
   - Evaluates every candidate unit across three payment archetypes:
     - **Front-Loaded Cash Discount**: Captures ~22% cash discount, eliminates ongoing installments, best for immediate rental yield or conservative cash buyers.
     - **Balanced Core (20% DP / 5-Yr)**: Moderate entry outlay and moderate cash-flow commitment.
     - **Back-Loaded Leveraged (5–10% DP / 8–10 Yr)**: Maximizes EGP inflation erosion on fixed nominal installments and optimizes leveraged IRR for capital growth buyers.
   - Checks user down-payment and monthly installment affordability (`affordable`, `stretched`, `exceeds_capacity`) and ranks options via composite scoring across valuation margin, developer solvency, real return, and goal alignment.

4. **7-Point Critic Audit & Targeted Re-Routing (`src/agents/critic.py`, `src/graph/edges.py`)**:
   - Programmatically enforces: (1) Evidence existence across both `CitedClaim` objects and inline `[E...]` narrative brackets; (2) Citation content support overlap; (3) Deterministic financial & valuation validator consistency; (4) Constraint satisfaction; (5) Narrative unsupported quantitative claim scanning; (6) Conflicting source price disclosure; (7) 9-section and task-plan completeness.
   - Prevents infinite loops with strict iteration/retry/token caps and cleanly exits as `insufficient_evidence` on impossible constraints instead of substituting unrelated fallback inventory.

5. **Human-in-the-Loop (HITL) Report Revision (`POST /api/v1/research/{id}/revise`)**:
   - Users can edit any of the 9 report sections directly in the dashboard or API, persist edits with `human_edited` audit provenance, and immediately re-run the 7-point Critic verification against the edited report.
