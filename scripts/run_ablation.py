import json
import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from src.agents.planner import PlannerAgent
from src.agents.researcher import ResearcherAgent
from src.agents.writer import WriterAgent
from src.evaluation.metrics import compute_ragas_metrics
from src.graph.nodes import advise_node, analyze_node, critique_node, finalize_node
from src.graph.workflow import build_workflow
from src.models.evidence import EvidenceArsenal
from src.models.report import DraftReport, ReportSection
from src.models.research import UserPreferences
from src.models.state import GraphState, WorkflowPhase
from src.tools.rag_retriever import RAGRetrieverParams, RAGRetrieverTool


def _run_naive_baseline(bm: dict) -> GraphState:
    """Config 1: Naive single-pass baseline without RAG, deterministic tools, or Critic."""
    state = GraphState(
        user_query=bm["query"],
        user_preferences=UserPreferences(
            budget_max=bm.get("max_budget"),
            preferred_locations=[bm["expected_location"]] if bm.get("expected_location") else [],
        ),
    )
    sections = [
        ReportSection(
            section_type="executive_summary",
            title="1. Executive Summary",
            content=f"General ungrounded response for: {bm['query']}. Real estate prices vary by district.",
        )
    ]
    state.draft_report = DraftReport(sections=sections)
    state = finalize_node(state)
    return state


def _run_rag_only(bm: dict) -> GraphState:
    """Config 2: Chroma RAG retrieval + Writer, without deterministic financial/valuation engines or Critic."""
    rag = RAGRetrieverTool()
    writer = WriterAgent()
    planner = PlannerAgent()
    prefs = UserPreferences(
        budget_max=bm.get("max_budget"),
        preferred_locations=[bm["expected_location"]] if bm.get("expected_location") else [],
    )
    state = GraphState(user_query=bm["query"], user_preferences=prefs)
    state.research_plan = planner.plan(bm["query"], prefs)
    rag_res = rag.execute(RAGRetrieverParams(query=bm["query"], top_k=3))
    for ev in rag_res.evidence_records:
        state.evidence_arsenal.add(ev)
    state.draft_report = writer.write_draft(
        query=bm["query"],
        plan=state.research_plan,
        arsenal=state.evidence_arsenal,
        preferences=prefs,
    )
    state = finalize_node(state)
    return state


def _run_rag_plus_tools(bm: dict) -> GraphState:
    """Config 3: Planner + Researcher + Deterministic Tools (no Critic loop or insufficient-evidence gate)."""
    planner = PlannerAgent()
    researcher = ResearcherAgent()
    writer = WriterAgent()
    prefs = UserPreferences(
        budget_max=bm.get("max_budget"),
        preferred_locations=[bm["expected_location"]] if bm.get("expected_location") else [],
        min_bedrooms=bm.get("expected_bedrooms"),
        available_down_payment=bm.get("available_down_payment"),
        monthly_installment_capacity=bm.get("monthly_installment_capacity"),
        asking_price=bm.get("asking_price"),
        target_area_sqm=bm.get("area_sqm"),
        investment_goal=bm.get("investment_goal", "balanced"),
    )
    state = GraphState(user_query=bm["query"], user_preferences=prefs)
    plan = planner.plan(bm["query"], prefs)
    state.research_plan = plan
    state.query_intent = plan.query_category
    for t in plan.tasks:
        _, _, outs = researcher.execute_task(
            task=t,
            arsenal=state.evidence_arsenal,
            preferences=prefs,
            context_properties=state.property_results,
            constraints=plan.constraints_extracted,
            query_category=plan.query_category,
        )
        for out in outs:
            if hasattr(out, "property_id"):
                state.property_results.append(out)
    state = analyze_node(state)
    state = advise_node(state)
    state.draft_report = writer.write_draft(
        query=bm["query"],
        plan=plan,
        arsenal=state.evidence_arsenal,
        properties=state.property_results,
        financials=state.financial_results,
        preferences=prefs,
        valuations=state.valuation_results,
        macro_context=state.macro_context,
        advisory_result=state.advisory_result,
    )
    state = finalize_node(state)
    return state


def run_ablation() -> dict:
    benchmarks_file = ROOT_DIR / "data" / "benchmarks" / "benchmark_questions.json"
    with open(benchmarks_file, "r", encoding="utf-8") as f:
        all_bms = json.load(f)

    # Stratified sample of 12 cases covering all categories
    sample_ids = {
        "BM001", "BM002", "BM003", "BM004", "BM005",
        "BM014", "BM017", "BM018", "BM022", "BM024", "BM026", "BM028",
    }
    bms = [b for b in all_bms if b["benchmark_id"] in sample_ids]
    workflow = build_workflow()

    configs = {
        "1_Naive_Baseline": _run_naive_baseline,
        "2_RAG_Only": _run_rag_only,
        "3_RAG_Plus_Tools_No_Critic": _run_rag_plus_tools,
        "4_Full_Atlas_AQAR": lambda bm: GraphState(
            **workflow.invoke(
                GraphState(
                    user_query=bm["query"],
                    user_preferences=UserPreferences(
                        budget_max=bm.get("max_budget"),
                        preferred_locations=[bm["expected_location"]] if bm.get("expected_location") else [],
                        min_bedrooms=bm.get("expected_bedrooms"),
                        available_down_payment=bm.get("available_down_payment"),
                        monthly_installment_capacity=bm.get("monthly_installment_capacity"),
                        asking_price=bm.get("asking_price"),
                        target_area_sqm=bm.get("area_sqm"),
                        investment_goal=bm.get("investment_goal", "balanced"),
                    ),
                )
            )
        ),
    }

    print("=" * 80)
    print(f"ATLAS AQAR -- 4-CONFIGURATION ABLATION STUDY ({len(bms)} Stratified Cases)")
    print("=" * 80)

    ablation_summary = []
    for cfg_name, runner in configs.items():
        t0 = time.perf_counter()
        pass_cnt = 0
        faith_sum = 0.0
        rel_sum = 0.0
        prec_sum = 0.0
        ev_sum = 0

        for bm in bms:
            state = runner(bm)
            ragas = compute_ragas_metrics(state, bm)
            ev_sum += len(state.evidence_arsenal.records)
            faith_sum += ragas["faithfulness"]
            rel_sum += ragas["answer_relevance"]
            prec_sum += ragas["context_precision"]

            if bm["category"] == "unanswerable":
                ok = state.phase == WorkflowPhase.INSUFFICIENT_EVIDENCE and len(state.property_results) == 0
            elif bm["category"] == "valuation":
                ok = state.phase == WorkflowPhase.COMPLETE and len(state.valuation_results) >= 1
            elif bm["category"] == "advisory":
                ok = state.phase == WorkflowPhase.COMPLETE and state.advisory_result is not None
            else:
                ok = state.phase == WorkflowPhase.COMPLETE and len(state.evidence_arsenal.records) >= bm.get("min_evidence_count", 1) and (
                    state.final_report is not None and len(state.final_report.sections) == 9
                )
            if ok:
                pass_cnt += 1

        elapsed = round(time.perf_counter() - t0, 2)
        n = len(bms)
        row = {
            "configuration": cfg_name,
            "pass_rate_pct": round((pass_cnt / n) * 100.0, 1),
            "avg_faithfulness": round(faith_sum / n, 3),
            "avg_answer_relevance": round(rel_sum / n, 3),
            "avg_context_precision": round(prec_sum / n, 3),
            "avg_evidence_count": round(ev_sum / n, 1),
            "runtime_sec": elapsed,
        }
        ablation_summary.append(row)
        print(
            f"{cfg_name:<28} | Pass={row['pass_rate_pct']:5.1f}% | Faith={row['avg_faithfulness']:.3f} | "
            f"Rel={row['avg_answer_relevance']:.3f} | Ev={row['avg_evidence_count']:4.1f} | {elapsed:.2f}s"
        )

    docs_dir = ROOT_DIR / "docs"
    docs_dir.mkdir(exist_ok=True)
    with open(docs_dir / "ablation_report.json", "w", encoding="utf-8") as f:
        json.dump(ablation_summary, f, indent=2)

    md_lines = [
        "# Atlas AQAR — 4-Configuration Ablation Study",
        "",
        f"Evaluated across {len(bms)} stratified benchmark queries (normal, complex, financial, valuation, advisory, market context, unanswerable).",
        "",
        "| Configuration | Pass Rate | Faithfulness | Answer Relevance | Context Precision | Avg Evidence | Runtime |",
        "|---|---|---|---|---|---|---|",
    ]
    for row in ablation_summary:
        md_lines.append(
            f"| {row['configuration']} | {row['pass_rate_pct']:.1f}% | {row['avg_faithfulness']:.3f} | "
            f"{row['avg_answer_relevance']:.3f} | {row['avg_context_precision']:.3f} | {row['avg_evidence_count']:.1f} | {row['runtime_sec']:.2f}s |"
        )
    with open(docs_dir / "ablation_study.md", "w", encoding="utf-8") as f:
        f.write("\n".join(md_lines) + "\n")

    return {"ablation": ablation_summary}


if __name__ == "__main__":
    run_ablation()
