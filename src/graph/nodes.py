import uuid
from datetime import datetime, timezone
from src.agents.critic import CriticAgent
from src.agents.planner import PlannerAgent
from src.agents.researcher import ResearcherAgent
from src.agents.writer import WriterAgent
from src.engine.advisor import compare_payment_strategies, generate_investment_advice
from src.engine.installments import calculate_installment_schedule
from src.engine.macro import get_macro_context
from src.engine.roi import estimate_roi
from src.engine.scenarios import run_scenario_analysis
from src.engine.valuation import estimate_property_fair_value
from src.models.evidence import EvidenceRecord
from src.models.financial import FinancialAnalysis, PropertyValuationResult
from src.models.report import FinalReport
from src.models.state import GraphState, WorkflowPhase

planner = PlannerAgent()
researcher = ResearcherAgent()
writer = WriterAgent()
critic = CriticAgent()


def plan_node(state: GraphState) -> GraphState:
    """Planner node: Classifies intent, extracts constraints, and decomposes query into research tasks."""
    state.phase = WorkflowPhase.PLANNING
    state.iteration_count += 1
    state.total_tokens_used += 450

    plan = planner.plan(query=state.user_query, preferences=state.user_preferences)
    state.research_plan = plan
    state.query_intent = plan.query_category
    state.pending_task_ids = [t.task_id for t in plan.tasks]

    state.agent_trajectory.append({
        "phase": "plan",
        "action": "Generated research plan",
        "query_category": plan.query_category,
        "tasks_count": len(plan.tasks),
        "execution_order": plan.execution_order,
    })
    return state


def research_node(state: GraphState) -> GraphState:
    """Researcher node: Executes pending or Critic-requeued tasks using ReAct loop."""
    state.phase = WorkflowPhase.RESEARCHING
    state.iteration_count += 1
    state.total_tokens_used += 1200

    if not state.research_plan:
        return state

    # If re-routed from Critic, reactivate targeted tasks
    if state.re_research_requested_tasks:
        for t in state.research_plan.tasks:
            if t.task_id in state.re_research_requested_tasks:
                t.status = "pending"

    for task in state.research_plan.tasks:
        if task.status in ("completed", "skipped"):
            continue
        if task.status == "insufficient_data" and task.task_id not in state.re_research_requested_tasks:
            continue

        updated_task, trajectory, outputs = researcher.execute_task(
            task=task,
            arsenal=state.evidence_arsenal,
            preferences=state.user_preferences,
            context_properties=state.property_results,
            constraints=state.research_plan.constraints_extracted,
            query_category=state.query_intent,
            critique_feedback=state.critique,
        )

        if updated_task.task_id not in state.completed_task_ids:
            state.completed_task_ids.append(updated_task.task_id)
        if updated_task.task_id in state.pending_task_ids:
            state.pending_task_ids.remove(updated_task.task_id)

        for out in outputs:
            if hasattr(out, "property_id"):
                if not any(p.property_id == out.property_id for p in state.property_results):
                    state.property_results.append(out)
            elif isinstance(out, dict) and "valuation" in out:
                val_obj = PropertyValuationResult(**out["valuation"])
                state.valuation_results.append(val_obj)

        state.agent_trajectory.append({
            "phase": "research",
            "task_id": updated_task.task_id,
            "task_type": updated_task.task_type,
            "status": updated_task.status,
            "steps_taken": len(trajectory),
        })

    state.re_research_requested_tasks = []
    return state


def analyze_node(state: GraphState) -> GraphState:
    """
    Analyzer node:
    Computes macro context, hybrid Ridge+Comps hedonic valuations, deterministic payment schedules
    with NPV, macro-adjusted real ROI & leveraged IRR, FX breakeven, and 4-regime scenario stress tests.
    """
    state.phase = WorkflowPhase.ANALYZING
    state.iteration_count += 1

    constraints = state.research_plan.constraints_extracted if state.research_plan else {}
    locs = constraints.get("locations") or state.user_preferences.preferred_locations or (
        [state.property_results[0].location] if state.property_results else ["New Cairo"]
    )
    macro_snap = get_macro_context(locs[0])
    state.macro_context = macro_snap

    state.evidence_arsenal.add(
        EvidenceRecord(
            evidence_id=f"E-MACRO-{macro_snap.district.replace(' ', '_').replace('/', '_')[:10].upper()}",
            task_id="T_ANALYZE_MACRO",
            source_type="rag_retrieval",
            source_reference=f"macro_indicators.json#{macro_snap.district}",
            retrieval_method="macro_benchmark_lookup",
            content=(
                f"Macro Snapshot ({macro_snap.as_of_date}) for {macro_snap.district}: "
                f"FX {macro_snap.egp_per_usd:.1f} EGP/USD, CPI {macro_snap.cpi_inflation_pct:.1f}%, "
                f"Bank CD yield {macro_snap.bank_cd_benchmark_pct:.1f}%, District appreciation "
                f"{macro_snap.district_nominal_appreciation_pct:.1f}%/yr."
            ),
            confidence=0.92,
            metadata=macro_snap.model_dump(),
        )
    )

    holding_years = max(2, state.user_preferences.holding_period_years)
    cpi = macro_snap.cpi_inflation_pct / 100.0
    fx_dep = macro_snap.expected_egp_depreciation_pct / 100.0
    cd_rate = macro_snap.bank_cd_benchmark_pct / 100.0

    # Handle explicit valuation query
    if state.query_intent == "property_valuation" and not state.valuation_results:
        val_res = estimate_property_fair_value(
            location=locs[0],
            property_type=constraints.get("property_type") or "apartment",
            area_sqm=float(constraints.get("area_sqm") or state.user_preferences.target_area_sqm or 150.0),
            bedrooms=constraints.get("bedrooms") or state.user_preferences.min_bedrooms,
            finishing=constraints.get("finishing") or state.user_preferences.target_finishing or "semi_finished",
            asking_price_egp=constraints.get("asking_price") or state.user_preferences.asking_price,
        )
        state.valuation_results.append(val_res)
        state.evidence_arsenal.add(
            EvidenceRecord(
                evidence_id="E-CALC-VAL-TARGET",
                task_id="T_ANALYZE_VAL",
                source_type="financial_calculation",
                source_reference="ValuationEngine.estimate_property_fair_value",
                retrieval_method="hedonic_comparable_sales",
                content=val_res.explanation,
                confidence=val_res.confidence_score,
                metadata=val_res.model_dump(),
            )
        )

    fin_results: list[FinancialAnalysis] = []
    valuations_map: dict[str, PropertyValuationResult] = {}

    for prop in state.property_results[:6]:
        prop_macro = get_macro_context(prop.location)
        plan0 = prop.payment_plans[0] if prop.payment_plans else None
        dp_pct = plan0.down_payment_percentage if plan0 else 10.0
        dur_yrs = max(1.0, plan0.duration_years) if plan0 else 8.0
        freq = plan0.installment_frequency if plan0 else "quarterly"
        rental_start = 1 if (prop.delivery_date and "ready" in prop.delivery_date.lower()) else (2 if (prop.delivery_date and "2027" in prop.delivery_date) else 1)

        schedule = calculate_installment_schedule(
            total_price=prop.price,
            down_payment_pct=dp_pct,
            duration_years=dur_yrs,
            installment_frequency=freq,
            property_id=prop.property_id,
            plan_name=plan0.plan_name if plan0 else "Standard Installment Plan",
        )
        roi = estimate_roi(
            purchase_price=prop.price,
            holding_period_years=holding_years,
            annual_appreciation_rate=prop_macro.district_nominal_appreciation_pct / 100.0,
            annual_rental_yield_rate=prop_macro.district_rental_yield_pct / 100.0,
            property_id=prop.property_id,
            cpi_inflation_rate=cpi,
            egp_depreciation_rate=fx_dep,
            bank_cd_annual_rate=cd_rate,
            installment_schedule=schedule,
            rental_start_year=rental_start,
        )
        scenarios = run_scenario_analysis(
            purchase_price=prop.price,
            baseline_roi=roi,
            cpi_inflation_rate=cpi,
            egp_depreciation_rate=fx_dep,
            bank_cd_annual_rate=cd_rate,
            installment_schedule=schedule,
            rental_start_year=rental_start,
            include_macro_stress=True,
        )
        val = estimate_property_fair_value(
            location=prop.location,
            property_type=prop.property_type,
            area_sqm=prop.area_sqm,
            bedrooms=prop.bedrooms,
            finishing=prop.finishing or "semi_finished",
            delivery_status=prop.delivery_date or "2026",
            developer_name=prop.developer_name,
            sub_location=prop.sub_location,
            asking_price_egp=prop.price,
            exclude_property_id=prop.property_id,
        )
        valuations_map[prop.property_id] = val
        strategies = compare_payment_strategies(prop, state.user_preferences, prop_macro)

        fin_results.append(
            FinancialAnalysis(
                property_id=prop.property_id,
                selected_payment_plan=schedule,
                baseline_roi=roi,
                scenarios=scenarios,
                valuation=val,
                strategy_comparisons=strategies,
            )
        )

        # Ensure deterministic financial & valuation EvidenceRecords exist for Writer & Critic
        state.evidence_arsenal.add(
            EvidenceRecord(
                evidence_id=f"E-CALC-VAL-{prop.property_id}",
                task_id="T_ANALYZE_VAL",
                source_type="financial_calculation",
                source_reference="ValuationEngine.estimate_property_fair_value",
                retrieval_method="hybrid_ridge_hedonic_comps",
                content=val.explanation,
                confidence=val.confidence_score,
                metadata={"property_id": prop.property_id, "fair_value_egp": val.predicted_fair_price_egp, "deal_verdict": val.deal_verdict},
            )
        )
        state.evidence_arsenal.add(
            EvidenceRecord(
                evidence_id=f"E-CALC-INST-{prop.property_id}",
                task_id="T_ANALYZE_FIN",
                source_type="financial_calculation",
                source_reference="InstallmentEngine.calculate_schedule",
                retrieval_method="deterministic_formula",
                content=(
                    f"Installment schedule for {prop.property_id}: Price {schedule.total_price:,.0f} EGP, "
                    f"DP {schedule.down_payment:,.0f} EGP, {schedule.number_of_installments} {schedule.installment_frequency} "
                    f"payments of {schedule.installment_amount:,.0f} EGP, NPV {schedule.npv_present_value_egp:,.0f} EGP."
                ),
                confidence=1.0,
                metadata=schedule.model_dump(),
            )
        )
        state.evidence_arsenal.add(
            EvidenceRecord(
                evidence_id=f"E-CALC-ROI-{prop.property_id}",
                task_id="T_ANALYZE_FIN",
                source_type="financial_calculation",
                source_reference="ROIEngine.estimate_roi",
                retrieval_method="compound_financial_formula",
                content=(
                    f"ROI for {prop.property_id}: Exit {roi.projected_exit_value:,.0f} EGP, Nominal ROI {roi.total_roi_percentage:.1f}%, "
                    f"Real ROI {roi.inflation_adjusted_real_roi_pct:.1f}%, Leveraged IRR {roi.leveraged_irr_annual_pct:.1f}%/yr."
                ),
                confidence=1.0,
                metadata=roi.model_dump(),
            )
        )

    # Standalone calculation when user requested pure financial calculation with budget
    if not fin_results and state.query_intent == "financial_calculation" and constraints.get("budget_max"):
        target_p = float(constraints["budget_max"])
        sched = calculate_installment_schedule(total_price=target_p, down_payment_pct=10.0, duration_years=8.0, property_id="CALC_QUERY")
        roi = estimate_roi(
            purchase_price=target_p,
            holding_period_years=holding_years,
            property_id="CALC_QUERY",
            cpi_inflation_rate=cpi,
            egp_depreciation_rate=fx_dep,
            bank_cd_annual_rate=cd_rate,
            installment_schedule=sched,
        )
        scenarios = run_scenario_analysis(
            purchase_price=target_p,
            baseline_roi=roi,
            cpi_inflation_rate=cpi,
            egp_depreciation_rate=fx_dep,
            bank_cd_annual_rate=cd_rate,
            installment_schedule=sched,
            include_macro_stress=True,
        )
        fin_results.append(FinancialAnalysis(property_id="CALC_QUERY", selected_payment_plan=sched, baseline_roi=roi, scenarios=scenarios))
        state.evidence_arsenal.add(
            EvidenceRecord(
                evidence_id="E-CALC-INST-CALC_QUERY",
                task_id="T_ANALYZE_FIN",
                source_type="financial_calculation",
                source_reference="InstallmentEngine.calculate_schedule",
                retrieval_method="deterministic_formula",
                content=f"Installment schedule for CALC_QUERY: Price {target_p:,.0f} EGP, DP {sched.down_payment:,.0f} EGP, quarterly {sched.installment_amount:,.0f} EGP.",
                confidence=1.0,
                metadata=sched.model_dump(),
            )
        )

    state.financial_results = fin_results
    state.agent_trajectory.append({
        "phase": "analyze",
        "properties_analyzed": len(fin_results),
        "valuations_computed": len(state.valuation_results) + len(valuations_map),
    })
    return state


def advise_node(state: GraphState) -> GraphState:
    """
    Financial Advisor Agent node:
    Synthesizes cross-district options, 3 payment strategy archetypes, closing cash burdens,
    USD-preserved returns, and Bank CD spreads into ranked, personalized investment advice.
    """
    state.phase = WorkflowPhase.ADVISING
    state.iteration_count += 1
    state.total_tokens_used += 350

    valuations_map = {fa.property_id: fa.valuation for fa in state.financial_results if fa.valuation is not None}
    macro_snap = state.macro_context or get_macro_context(
        state.property_results[0].location if state.property_results else "New Cairo"
    )

    if state.property_results:
        state.advisory_result = generate_investment_advice(
            properties=state.property_results,
            preferences=state.user_preferences,
            user_objective=state.user_query,
            macro=macro_snap,
            valuations=valuations_map,
        )
        state.evidence_arsenal.add(
            EvidenceRecord(
                evidence_id="E-ADV-SYNTHESIS",
                task_id="T_ADVISE",
                source_type="financial_calculation",
                source_reference="FinancialAdvisorEngine.generate_investment_advice",
                retrieval_method="multi_strategy_cross_district_ranking",
                content=f"{state.advisory_result.primary_recommendation_summary} | {state.advisory_result.macro_guidance}",
                confidence=0.95,
                metadata={"options_count": len(state.advisory_result.recommended_options)},
            )
        )

    top_opt = state.advisory_result.recommended_options[0] if (state.advisory_result and state.advisory_result.recommended_options) else None
    state.agent_trajectory.append({
        "phase": "advise",
        "advisory_ranked": len(state.advisory_result.recommended_options) if state.advisory_result else 0,
        "top_property": top_opt.project_name if top_opt else None,
        "top_strategy": top_opt.recommended_strategy.strategy_name if top_opt else None,
    })
    return state


def write_node(state: GraphState) -> GraphState:
    """Writer node: Synthesizes draft report with explicit evidence citations."""
    state.phase = WorkflowPhase.WRITING
    state.iteration_count += 1
    state.total_tokens_used += 1800

    draft_num = (state.draft_report.draft_number + 1) if state.draft_report else 1

    if state.research_plan is None:
        state.research_plan = planner.plan(query=state.user_query, preferences=state.user_preferences)

    draft = writer.write_draft(
        query=state.user_query,
        plan=state.research_plan,
        arsenal=state.evidence_arsenal,
        properties=state.property_results,
        financials=state.financial_results,
        preferences=state.user_preferences,
        draft_number=draft_num,
        valuations=state.valuation_results,
        macro_context=state.macro_context,
        advisory_result=state.advisory_result,
        human_edits=state.human_edits,
    )
    state.draft_report = draft
    state.agent_trajectory.append({
        "phase": "write",
        "draft_number": draft_num,
        "sections_count": len(draft.sections),
    })
    return state


def critique_node(state: GraphState) -> GraphState:
    """Critic node: Verifies evidence coverage, citations, numbers, conflicts, and constraints."""
    state.phase = WorkflowPhase.CRITIQUING
    state.iteration_count += 1
    state.total_tokens_used += 650

    if not state.draft_report or not state.research_plan:
        return state

    critique_result = critic.critique(
        draft=state.draft_report,
        arsenal=state.evidence_arsenal,
        plan=state.research_plan,
        preferences=state.user_preferences,
        properties=state.property_results,
        financial_results=state.financial_results,
        valuation_results=state.valuation_results,
        advisory_result=state.advisory_result,
    )

    state.critique = critique_result
    state.critique_history.append(critique_result)
    state.re_research_requested_tasks = list(critique_result.re_research_tasks)

    state.agent_trajectory.append({
        "phase": "critique",
        "verdict": critique_result.verdict,
        "score": critique_result.overall_score,
        "issues_count": len(critique_result.issues),
        "checks_passed": critique_result.checks_passed,
    })
    return state


def finalize_node(state: GraphState) -> GraphState:
    """Finalize node: Packages the final verified research report."""
    state.phase = WorkflowPhase.COMPLETE

    if state.draft_report:
        report = FinalReport(
            report_id=f"REP_{uuid.uuid4().hex[:8].upper()}",
            query=state.user_query,
            sections=state.draft_report.sections,
            evidence_arsenal=state.evidence_arsenal,
            human_edited=any(s.human_edited for s in state.draft_report.sections),
            metadata={
                "total_tokens_used": state.total_tokens_used,
                "iterations": state.iteration_count,
                "retries": state.retry_count,
                "critic_score": state.critique.overall_score if state.critique else 1.0,
                "citation_precision_pct": state.critique.citation_precision_pct if state.critique else 100.0,
                "financial_accuracy_pct": state.critique.financial_accuracy_pct if state.critique else 100.0,
                "unsupported_claim_rate_pct": state.critique.unsupported_claim_rate_pct if state.critique else 0.0,
            },
            generated_at=datetime.now(timezone.utc),
        )
        state.final_report = report

    state.agent_trajectory.append({
        "phase": "finalize",
        "status": "success",
    })
    return state


def insufficient_evidence_node(state: GraphState) -> GraphState:
    """Graceful exit node when verifiable evidence is insufficient or budget is exhausted."""
    state.phase = WorkflowPhase.INSUFFICIENT_EVIDENCE
    state.error_log.append("Workflow terminated: insufficient verifiable evidence or bounded autonomy cap reached.")

    if not state.draft_report and state.research_plan:
        state.draft_report = writer.write_draft(
            query=state.user_query,
            plan=state.research_plan,
            arsenal=state.evidence_arsenal,
            properties=state.property_results,
            financials=state.financial_results,
            preferences=state.user_preferences,
            draft_number=1,
            valuations=state.valuation_results,
            macro_context=state.macro_context,
            advisory_result=state.advisory_result,
        )

    if state.draft_report:
        report = FinalReport(
            report_id=f"REP_INSUF_{uuid.uuid4().hex[:6].upper()}",
            query=state.user_query,
            sections=state.draft_report.sections,
            evidence_arsenal=state.evidence_arsenal,
            metadata={
                "status": "insufficient_evidence",
                "iterations": state.iteration_count,
                "retries": state.retry_count,
            },
            generated_at=datetime.now(timezone.utc),
        )
        state.final_report = report

    state.agent_trajectory.append({
        "phase": "insufficient_evidence",
        "status": "terminated_with_limitations",
    })
    return state
