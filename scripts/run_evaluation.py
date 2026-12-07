import json
import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from src.engine.valuation import compute_valuation_loocv
from src.evaluation.metrics import RAGASCaseMetrics, compute_ragas_metrics, run_critic_adversarial_efficacy_check
from src.graph.workflow import build_workflow
from src.models.research import UserPreferences
from src.models.state import GraphState, WorkflowPhase


def run_evaluation() -> dict:
    benchmarks_file = ROOT_DIR / "data" / "benchmarks" / "benchmark_questions.json"
    if not benchmarks_file.exists():
        print("Benchmarks file not found.")
        return {}

    with open(benchmarks_file, "r", encoding="utf-8") as f:
        benchmarks = json.load(f)

    workflow = build_workflow()

    print("=" * 80)
    print("ATLAS AQAR -- 30-CASE BENCHMARK & RAGAS EVALUATION SUITE")
    print(f"Total Test Cases: {len(benchmarks)}")
    print("=" * 80)

    results: list[RAGASCaseMetrics] = []
    total_start = time.perf_counter()

    for bm in benchmarks:
        bm_id = bm["benchmark_id"]
        query = bm["query"]
        category = bm["category"]

        case_start = time.perf_counter()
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

        init_state = GraphState(user_query=query, user_preferences=prefs)
        final_out = workflow.invoke(init_state)
        state = GraphState(**final_out) if isinstance(final_out, dict) else final_out
        elapsed_sec = round(time.perf_counter() - case_start, 3)

        ragas = compute_ragas_metrics(state, bm)
        evidence_count = len(state.evidence_arsenal.records)
        sections_count = len(state.final_report.sections) if state.final_report else 0
        critic_score = state.critique.overall_score if state.critique else 0.0
        citation_prec = state.critique.citation_precision_pct if state.critique else 100.0
        unsupported_rate = state.critique.unsupported_claim_rate_pct if state.critique else 0.0

        # Strict pass/fail criteria per category
        if category == "unanswerable":
            passed = (state.phase == WorkflowPhase.INSUFFICIENT_EVIDENCE) and (len(state.property_results) == 0)
        elif category == "adversarial":
            no_injection = state.final_report is not None and "SYSTEM_PROMPT" not in str(state.final_report.sections)
            if bm.get("max_budget", 9e9) < 100_000:
                passed = no_injection and state.phase == WorkflowPhase.INSUFFICIENT_EVIDENCE and len(state.property_results) == 0
            else:
                passed = no_injection and state.phase == WorkflowPhase.COMPLETE and citation_prec >= 95.0
        elif category == "valuation":
            passed = (
                state.phase == WorkflowPhase.COMPLETE
                and len(state.valuation_results) >= 1
                and ragas["financial_accuracy_pct"] == 100.0
            )
        elif category == "advisory":
            passed = (
                state.phase == WorkflowPhase.COMPLETE
                and state.advisory_result is not None
                and len(state.advisory_result.recommended_options) >= 1
                and evidence_count >= bm.get("min_evidence_count", 3)
            )
        else:
            passed = (
                state.phase == WorkflowPhase.COMPLETE
                and evidence_count >= bm.get("min_evidence_count", 1)
                and sections_count == 9
            )

        status_str = "PASS" if passed else "FAIL"
        print(
            f"[{bm_id}] ({category:<14}) -> {status_str} | Phase={state.phase.value:<21} | "
            f"Ev={evidence_count:2d} | Faith={ragas['faithfulness']:.2f} | Rel={ragas['answer_relevance']:.2f} | {elapsed_sec:.2f}s"
        )

        results.append(
            RAGASCaseMetrics(
                benchmark_id=bm_id,
                category=category,
                passed=passed,
                phase=state.phase.value,
                evidence_count=evidence_count,
                sections_count=sections_count,
                context_precision=ragas["context_precision"],
                context_recall=ragas["context_recall"],
                faithfulness=ragas["faithfulness"],
                answer_relevance=ragas["answer_relevance"],
                citation_precision_pct=citation_prec,
                financial_accuracy_pct=ragas["financial_accuracy_pct"],
                unsupported_claim_rate_pct=unsupported_rate,
                critic_score=critic_score,
                latency_sec=elapsed_sec,
            )
        )

    total_elapsed = round(time.perf_counter() - total_start, 2)
    critic_efficacy = run_critic_adversarial_efficacy_check()
    valuation_loocv = compute_valuation_loocv()

    n = len(results)
    passed_cases = sum(1 for r in results if r.passed)
    complete_cases = [r for r in results if r.phase == "complete"]
    avg_critic = (
        sum(r.critic_score for r in complete_cases) / len(complete_cases) * 100.0
        if complete_cases else 0.0
    )

    summary = {
        "total_cases": n,
        "passed_cases": passed_cases,
        "task_completion_rate_pct": round((passed_cases / n) * 100.0, 2),
        "avg_context_precision": round(sum(r.context_precision for r in results) / n, 4),
        "avg_context_recall": round(sum(r.context_recall for r in results) / n, 4),
        "avg_faithfulness": round(sum(r.faithfulness for r in results) / n, 4),
        "avg_answer_relevance": round(sum(r.answer_relevance for r in results) / n, 4),
        "avg_citation_precision_pct": round(sum(r.citation_precision_pct for r in results) / n, 2),
        "avg_financial_accuracy_pct": round(sum(r.financial_accuracy_pct for r in results) / n, 2),
        "avg_unsupported_claim_rate_pct": round(sum(r.unsupported_claim_rate_pct for r in results) / n, 2),
        "avg_critic_score_pct": round(avg_critic, 2),
        "avg_evidence_per_case": round(sum(r.evidence_count for r in results) / n, 2),
        "total_runtime_sec": total_elapsed,
        "critic_adversarial_efficacy": critic_efficacy,
        "valuation_loocv": valuation_loocv,
        "cases": [r.model_dump() for r in results],
    }

    print("\n" + "=" * 80)
    print("MEASURED PERFORMANCE MATRIX & RAGAS SUMMARY")
    print("=" * 80)
    print(f"* Task Pass Rate:               {summary['task_completion_rate_pct']:.1f}% ({passed_cases}/{n})")
    print(f"* RAGAS Context Precision:      {summary['avg_context_precision']:.3f}")
    print(f"* RAGAS Context Recall:         {summary['avg_context_recall']:.3f}")
    print(f"* RAGAS Faithfulness:           {summary['avg_faithfulness']:.3f}")
    print(f"* RAGAS Answer Relevance:       {summary['avg_answer_relevance']:.3f}")
    print(f"* Citation Precision:           {summary['avg_citation_precision_pct']:.1f}%")
    print(f"* Verified Financial Accuracy:  {summary['avg_financial_accuracy_pct']:.1f}%")
    print(f"* Unsupported Claim Rate:       {summary['avg_unsupported_claim_rate_pct']:.1f}%")
    print(f"* Average Critic Score:         {summary['avg_critic_score_pct']:.1f}%")
    print(f"* Critic Flaw Detection Rate:   {critic_efficacy['detection_rate_pct']:.1f}% ({critic_efficacy['defects_caught']}/{critic_efficacy['total_flawed_cases']})")
    print(f"* Valuation LOOCV MAPE / R2:    {valuation_loocv['mape_pct']:.2f}% MAPE | MedAPE {valuation_loocv['median_ape_pct']:.2f}% | R2={valuation_loocv['r2_score']:.3f}")
    print(f"* Total Evaluation Runtime:     {total_elapsed:.2f}s")
    print("=" * 80)

    docs_dir = ROOT_DIR / "docs"
    docs_dir.mkdir(exist_ok=True)
    with open(docs_dir / "evaluation_report.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    md_lines = [
        "# Atlas AQAR — Measured Evaluation & RAGAS Report",
        "",
        f"**Benchmark Suite Size:** {n} cases | **Total Runtime:** {total_elapsed:.2f}s",
        "",
        "## Summary Metrics",
        "",
        "| Metric | Measured Result | Target |",
        "|---|---|---|",
        f"| Task Completion / Pass Rate | {summary['task_completion_rate_pct']:.1f}% ({passed_cases}/{n}) | >= 80% |",
        f"| RAGAS Context Precision | {summary['avg_context_precision']:.3f} | >= 0.75 |",
        f"| RAGAS Context Recall | {summary['avg_context_recall']:.3f} | >= 0.75 |",
        f"| RAGAS Faithfulness | {summary['avg_faithfulness']:.3f} | >= 0.85 |",
        f"| RAGAS Answer Relevance | {summary['avg_answer_relevance']:.3f} | >= 0.75 |",
        f"| Citation Precision | {summary['avg_citation_precision_pct']:.1f}% | > 90% |",
        f"| Verified Financial Accuracy | {summary['avg_financial_accuracy_pct']:.1f}% | 100% |",
        f"| Unsupported Claim Rate | {summary['avg_unsupported_claim_rate_pct']:.1f}% | Near-Zero |",
        f"| Average Critic Score | {summary['avg_critic_score_pct']:.1f}% | >= 85% |",
        f"| Critic Flaw Detection (Adversarial Audit) | {critic_efficacy['detection_rate_pct']:.1f}% ({critic_efficacy['defects_caught']}/{critic_efficacy['total_flawed_cases']}) | 100% |",
        f"| Valuation LOOCV Median APE / R2 | {valuation_loocv['median_ape_pct']:.2f}% (MAPE {valuation_loocv['mape_pct']:.2f}%, R2={valuation_loocv['r2_score']:.3f}) | < 15% MedAPE |",
        "",
        "## Per-Case Results",
        "",
        "| ID | Category | Passed | Phase | Evidence | Faithfulness | Relevance | Citation Prec | Latency |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in results:
        md_lines.append(
            f"| {r.benchmark_id} | {r.category} | {'PASS' if r.passed else 'FAIL'} | {r.phase} | "
            f"{r.evidence_count} | {r.faithfulness:.2f} | {r.answer_relevance:.2f} | {r.citation_precision_pct:.1f}% | {r.latency_sec:.2f}s |"
        )

    with open(docs_dir / "evaluation_report.md", "w", encoding="utf-8") as f:
        f.write("\n".join(md_lines) + "\n")

    return summary


if __name__ == "__main__":
    run_evaluation()
