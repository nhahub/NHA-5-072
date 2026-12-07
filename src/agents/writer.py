from typing import Any
from src.agents.prompts import load_prompt
from src.models.evidence import EvidenceArsenal
from src.models.financial import (
    FinancialAdvisorResult,
    FinancialAnalysis,
    MacroContextSnapshot,
    PropertyValuationResult,
)
from src.models.property import PropertyListing
from src.models.report import CitedClaim, DraftReport, ReportSection
from src.models.research import ResearchPlan, UserPreferences


class WriterAgent:
    """
    Writer Agent that synthesizes verified evidence, valuations, macro indicators,
    multi-strategy financial models, and optional Human-in-the-Loop edits into a
    citation-grounded 9-section investment research report.
    """

    def __init__(self) -> None:
        self.system_prompt = load_prompt("writer")

    def write_draft(
        self,
        query: str,
        plan: ResearchPlan | None = None,
        arsenal: EvidenceArsenal | None = None,
        properties: list[PropertyListing] | None = None,
        financials: list[FinancialAnalysis] | None = None,
        preferences: UserPreferences | None = None,
        draft_number: int = 1,
        valuations: list[PropertyValuationResult] | None = None,
        macro_context: MacroContextSnapshot | None = None,
        advisory_result: FinancialAdvisorResult | None = None,
        human_edits: dict[str, str] | None = None,
    ) -> DraftReport:
        arsenal = arsenal or EvidenceArsenal()
        properties = properties or []
        financials = financials or []
        valuations = valuations or []
        human_edits = human_edits or {}

        sections: list[ReportSection] = []
        all_cited_claims: list[CitedClaim] = []

        valid_ids = [r.evidence_id for r in arsenal.records]
        default_ev = valid_ids[:2]

        # Sanitize query display so user-injected brackets cannot mimic evidence citations
        safe_query = query.replace("[", "(").replace("]", ")")
        if plan and plan.original_query:
            safe_query = plan.original_query.replace("[", "(").replace("]", ")")

        # 1. Executive Summary
        exec_ev = [
            r.evidence_id
            for r in arsenal.records
            if r.source_type in ("property_tool", "financial_calculation", "rag_retrieval")
        ][:3] or default_ev

        if valuations and plan and plan.query_category == "property_valuation":
            val = valuations[0]
            exec_claim_txt = (
                f"Hedonic valuation estimates fair market value at {val.predicted_fair_price_egp:,.0f} EGP "
                f"({val.predicted_price_per_sqm:,.0f} EGP/sqm) with verdict '{val.deal_verdict}'."
            )
            exec_body = (
                f"This valuation & investment brief evaluates: '{safe_query}'. "
                f"Across {len(val.comparables)} normalized comparable listings, estimated fair market price is "
                f"**{val.predicted_fair_price_egp:,.0f} EGP** (**{val.predicted_price_per_sqm:,.0f} EGP/sqm**; "
                f"confidence band {val.valuation_low_egp:,.0f}–{val.valuation_high_egp:,.0f} EGP). "
                f"Cash-equivalent NPV value is estimated at **{val.npv_cash_equivalent_egp:,.0f} EGP**."
            )
            if val.asking_price_egp:
                exec_body += (
                    f" Relative to the asking price of **{val.asking_price_egp:,.0f} EGP**, "
                    f"the unit is **{val.deal_verdict.replace('_', ' ').upper()}** ({val.over_under_pct:+.1f}%)."
                )
            if exec_ev:
                exec_body += f" [{', '.join(exec_ev)}]"
        elif properties:
            min_p_obj = min(properties, key=lambda p: p.price)
            max_p_obj = max(properties, key=lambda p: p.price)
            min_p, max_p = min_p_obj.price, max_p_obj.price
            exec_ev_candidates = [
                f"E-PROP-{min_p_obj.property_id}",
                f"E-PROP-{max_p_obj.property_id}",
                "E-ADV-SYNTHESIS",
            ]
            exec_ev = [eid for eid in dict.fromkeys(exec_ev_candidates) if arsenal.get_by_id(eid)] or exec_ev
            exec_claim_txt = (
                f"Identified {len(properties)} verified property candidates ranging from {min_p:,.0f} to {max_p:,.0f} EGP."
            )
            top_line = advisory_result.primary_recommendation_summary if advisory_result else ""
            exec_body = (
                f"This investment advisory report presents evidence-grounded findings for: '{safe_query}'. "
                f"Across **{len(properties)} verified property listing(s)**, contracted prices range from "
                f"**{min_p:,.0f} EGP** to **{max_p:,.0f} EGP**. {top_line}"
            )
            if exec_ev:
                exec_body += f" [{', '.join(exec_ev)}]"
        else:
            diag_ev = [r.evidence_id for r in arsenal.records if "DIAG" in r.evidence_id]
            exec_ev = diag_ev or exec_ev
            exec_claim_txt = f"Constraint Audit: 0 verified properties matched requested criteria across {len(arsenal.records)} evidence records."
            exec_body = (
                f"This research report synthesizes {len(arsenal.records)} verified evidence records for: '{safe_query}'. "
                f"Constraint audit matched 0 direct property listings; see Sections 3, 6, and 8 for details"
                + (f" [{', '.join(exec_ev)}]." if exec_ev else ".")
            )

        claim1 = CitedClaim(claim_text=exec_claim_txt, evidence_ids=exec_ev, claim_type="factual")
        all_cited_claims.append(claim1)
        sections.append(
            ReportSection(
                section_type="executive_summary",
                title="1. Executive Summary",
                content=exec_body,
                cited_claims=[claim1],
            )
        )

        # 2. Research Scope & Criteria
        b_max = plan.constraints_extracted.get("budget_max") if plan else (preferences.budget_max if preferences else None)
        b_max_str = f"{b_max:,.0f} EGP" if isinstance(b_max, (int, float)) else "Flexible"
        locs = ", ".join(plan.constraints_extracted.get("locations", ["Egypt"])) if plan else "Egypt"
        goal = preferences.investment_goal if preferences else "balanced"
        risk = preferences.risk_tolerance if preferences else "moderate"
        horizon = preferences.holding_period_years if preferences else 5

        sections.append(
            ReportSection(
                section_type="research_scope",
                title="2. Research Scope & Criteria",
                content=(
                    f"- **Query Intent Classification:** `{plan.query_category if plan else 'general_research'}`\n"
                    f"- **Target Locations:** {locs}\n"
                    f"- **Budget Ceiling:** {b_max_str}\n"
                    f"- **Target Bedrooms / Area:** {plan.constraints_extracted.get('bedrooms', 'Any') if plan else 'Any'} beds / "
                    f"{plan.constraints_extracted.get('area_sqm', 'Flexible') if plan else 'Flexible'} sqm\n"
                    f"- **Investor Profile:** Goal=`{goal}`, Risk=`{risk}`, Holding Horizon=`{horizon} years`"
                ),
                cited_claims=[],
            )
        )

        # 3. Property Findings & Valuation
        prop_claims: list[CitedClaim] = []
        prop_lines: list[str] = []
        val_by_pid = {fa.property_id: fa.valuation for fa in financials if fa.valuation}

        if valuations:
            for val in valuations:
                val_ev = [e for e in val.evidence_ids if arsenal.get_by_id(e)] or [
                    r.evidence_id for r in arsenal.records if "VAL" in r.evidence_id or r.source_type == "financial_calculation"
                ][:2] or default_ev
                c_val = CitedClaim(
                    claim_text=f"Valuation of {val.area_sqm:.0f} sqm {val.property_type} in {val.location}: {val.predicted_fair_price_egp:,.0f} EGP.",
                    evidence_ids=val_ev,
                    claim_type="calculated",
                )
                prop_claims.append(c_val)
                all_cited_claims.append(c_val)
                prop_lines.append(f"### Unit Valuation Assessment\n{val.explanation} [{', '.join(val_ev)}]")

        for p in properties:
            p_ev = [e for e in (f"E-PROP-{p.property_id}", f"E-DET-{p.property_id}") if arsenal.get_by_id(e)] or [
                r.evidence_id for r in arsenal.records if p.property_id in r.content
            ] or default_ev
            c_prop = CitedClaim(
                claim_text=f"{p.project_name} by {p.developer_name} in {p.location}: {p.area_sqm} sqm at {p.price:,.0f} EGP.",
                evidence_ids=p_ev,
                claim_type="factual",
            )
            prop_claims.append(c_prop)
            all_cited_claims.append(c_prop)

            val_badge = ""
            if p.property_id in val_by_pid and val_by_pid[p.property_id]:
                v = val_by_pid[p.property_id]
                val_ev = f"E-CALC-VAL-{p.property_id}"
                if arsenal.get_by_id(val_ev) and val_ev not in p_ev:
                    p_ev.append(val_ev)
                val_badge = f" | Fair Value Est.: {v.predicted_fair_price_egp:,.0f} EGP ({v.deal_verdict.replace('_', ' ')}, {v.over_under_pct:+.1f}%)"

            prop_lines.append(
                f"- **{p.project_name}** ({p.developer_name}) — {p.location} [{p.sub_location or 'Prime'}]: "
                f"{p.property_type.title()}, {p.area_sqm} sqm ({p.bedrooms or 'Studio'} beds), "
                f"Finishing: {p.finishing or 'N/A'}, Price: **{p.price:,.0f} EGP** ({p.price_per_sqm:,.0f} EGP/sqm), "
                f"Delivery: {p.delivery_date or 'TBD'}{val_badge} [{', '.join(p_ev)}]."
            )

        if not prop_lines:
            diag_ev = [r.evidence_id for r in arsenal.records if "DIAG" in r.evidence_id] or default_ev
            prop_lines.append(
                f"No direct listings in the verified catalog satisfied all hard filters simultaneously "
                + (f"[{', '.join(diag_ev)}]." if diag_ev else ".")
            )

        sections.append(
            ReportSection(
                section_type="property_findings",
                title="3. Property Findings & Inventory Attributes",
                content="\n".join(prop_lines),
                cited_claims=prop_claims,
            )
        )

        # 4. Comparative Analysis
        if properties:
            comp_lines = [
                "### Side-by-Side Evaluation Matrix\n",
                "| Project | Developer | Location | Area (sqm) | Price (EGP) | Fair Value Gap | Leveraged IRR | Delivery |",
                "|---|---|---|---|---|---|---|---|",
            ]
            fin_by_pid = {fa.property_id: fa for fa in financials}
            for p in properties:
                fa = fin_by_pid.get(p.property_id)
                gap_str = f"{fa.valuation.over_under_pct:+.1f}%" if (fa and fa.valuation and fa.valuation.over_under_pct is not None) else "N/A"
                irr_str = f"{fa.baseline_roi.leveraged_irr_annual_pct:.1f}%/yr" if (fa and fa.baseline_roi.leveraged_irr_annual_pct is not None) else "N/A"
                comp_lines.append(
                    f"| {p.project_name} | {p.developer_name} | {p.location} | {p.area_sqm:.0f} | "
                    f"{p.price:,.0f} | {gap_str} | {irr_str} | {p.delivery_date or 'TBD'} |"
                )
            comp_text = "\n".join(comp_lines)
        else:
            comp_text = "Insufficient matching listings to construct a multi-property comparison matrix."

        sections.append(
            ReportSection(
                section_type="comparative_analysis",
                title="4. Comparative Analysis",
                content=comp_text,
                cited_claims=[],
            )
        )

        # 5. Deterministic Financial Analysis & Strategy Comparison
        fin_claims: list[CitedClaim] = []
        fin_lines: list[str] = []
        calc_ev = [r.evidence_id for r in arsenal.records if r.source_type == "financial_calculation"]

        for fa in financials[:3]:
            sched = fa.selected_payment_plan
            roi = fa.baseline_roi
            fa_ev = [e for e in calc_ev if fa.property_id in e] or calc_ev[:2] or default_ev
            c_fin = CitedClaim(
                claim_text=(
                    f"Property {fa.property_id}: DP {sched.down_payment:,.0f} EGP, "
                    f"periodic installment {sched.installment_amount:,.0f} EGP, "
                    f"nominal ROI {roi.total_roi_percentage:.1f}%, real ROI {roi.inflation_adjusted_real_roi_pct or 0:.1f}%."
                ),
                evidence_ids=fa_ev,
                claim_type="calculated",
            )
            fin_claims.append(c_fin)
            all_cited_claims.append(c_fin)

            fin_lines.append(
                f"- **{fa.property_id} ({sched.plan_name})**: Total Price = **{sched.total_price:,.0f} EGP**, "
                f"Down Payment = **{sched.down_payment:,.0f} EGP**, "
                f"{sched.number_of_installments} {sched.installment_frequency} installments of **{sched.installment_amount:,.0f} EGP** "
                f"(Economic NPV Cost @20% = **{sched.npv_present_value_egp or sched.total_paid:,.0f} EGP**). "
                f"{roi.holding_period_years}-Year Exit Value = **{roi.projected_exit_value:,.0f} EGP**, "
                f"Nominal ROI = **{roi.total_roi_percentage:.1f}%**, Inflation-Adjusted Real ROI = **{roi.inflation_adjusted_real_roi_pct or 0:.1f}%**, "
                f"Leveraged IRR = **{roi.leveraged_irr_annual_pct or 0:.1f}%/yr** "
                f"(vs Bank CD {roi.excess_return_vs_cd_pct or 0:+.1f} pp; FX break-even {roi.fx_breakeven_depreciation_pct or 0:.1f}%/yr) [{', '.join(fa_ev)}]."
            )

            if fa.strategy_comparisons:
                fin_lines.append("\n| Strategy Archetype | Down Payment | Monthly Eq. | NPV Cost (EGP) | Leveraged IRR | Real ROI | Fit Score |")
                fin_lines.append("|---|---|---|---|---|---|---|")
                for st in fa.strategy_comparisons:
                    fin_lines.append(
                        f"| {st.strategy_name} | {st.down_payment_egp:,.0f} ({st.down_payment_pct:.0f}%) | "
                        f"{st.monthly_equivalent_egp:,.0f} | {st.npv_cost_egp:,.0f} | "
                        f"{st.leveraged_irr_pct:.1f}% | {st.real_inflation_adjusted_roi_pct:.1f}% | {st.suitability_score:.0f}/100 |"
                    )

        if not financials:
            fin_lines.append("No deterministic payment or ROI models executed due to missing property/budget inputs.")

        sections.append(
            ReportSection(
                section_type="financial_analysis",
                title="5. Deterministic Financial Analysis & Investment Projections",
                content="\n".join(fin_lines),
                cited_claims=fin_claims,
            )
        )

        # 6. Market Context & Macro Drivers
        macro_rec_ids = [
            r.evidence_id
            for r in arsenal.records
            if r.evidence_id.startswith("E-MACRO")
        ]
        rag_rec_ids = [
            r.evidence_id
            for r in arsenal.records
            if r.source_type in ("rag_retrieval", "web_search") and not r.evidence_id.startswith("E-MACRO")
        ]
        mkt_ev = (macro_rec_ids[:2] + rag_rec_ids[:2]) or default_ev

        if macro_context:
            mkt_claim_txt = (
                f"Macro Snapshot ({macro_context.as_of_date}) for {macro_context.district}: "
                f"FX {macro_context.egp_per_usd:.1f} EGP/USD, CPI {macro_context.cpi_inflation_pct:.1f}%, Bank CD yield {macro_context.bank_cd_benchmark_pct:.1f}%."
            )
            drivers_str = "; ".join(macro_context.macro_drivers)
            mkt_body = (
                f"Macroeconomic Regime ({macro_context.as_of_date}) in **{macro_context.district}**: "
                f"Spot EGP/USD is **{macro_context.egp_per_usd:.1f} EGP** (projected depreciation {macro_context.expected_egp_depreciation_pct:.1f}%/yr), "
                f"CBE overnight deposit rate is **{macro_context.cbe_deposit_rate_pct:.2f}%**, risk-free Bank CD benchmark is "
                f"**{macro_context.bank_cd_benchmark_pct:.1f}%**, and headline CPI inflation is **{macro_context.cpi_inflation_pct:.1f}%**. "
                f"District median stands at **{macro_context.district_median_price_per_sqm:,.0f} EGP/sqm** with "
                f"**{macro_context.district_nominal_appreciation_pct:.1f}%/yr** nominal appreciation and **{macro_context.district_rental_yield_pct:.1f}%** gross rental yield. "
                f"Key Drivers: {drivers_str}" + (f" [{', '.join(mkt_ev)}]." if mkt_ev else ".")
            )
        else:
            mkt_claim_txt = "Macro Snapshot and District Benchmark market context retrieved for Egyptian residential districts."
            mkt_body = (
                f"Egyptian prime residential corridors continue to anchor retail and institutional inflation-hedging flows"
                + (f" [{', '.join(mkt_ev)}]." if mkt_ev else ".")
            )

        claim_mkt = CitedClaim(claim_text=mkt_claim_txt, evidence_ids=mkt_ev, claim_type="factual")
        all_cited_claims.append(claim_mkt)
        sections.append(
            ReportSection(
                section_type="market_context",
                title="6. Market Context & Regional Catalysts",
                content=mkt_body,
                cited_claims=[claim_mkt],
            )
        )

        # 7. Evidence Arsenal & Citations Registry
        citations_lines = ["| Evidence ID | Source Type | Reference | Retrieval Method | Confidence |", "|---|---|---|---|---|"]
        for r in arsenal.records:
            citations_lines.append(
                f"| {r.evidence_id} | {r.source_type} | {r.source_reference} | {r.retrieval_method} | {r.confidence:.2f} |"
            )
        sections.append(
            ReportSection(
                section_type="evidence_citations",
                title="7. Evidence Arsenal & Citations Registry",
                content="\n".join(citations_lines),
                cited_claims=[],
            )
        )

        # 8. Uncertainty & Limitations
        lim_lines = [
            "- **Implicit Financing & Inflation Risk:** Developer 0% installment plans embed financing spreads (~20%–30% over cash resale prices); realized real ROI depends on actual CPI and EGP/USD trajectory.",
            "- **Handover & Maintenance Deposits:** Off-plan delivery dates are subject to construction velocity; 8%–10% maintenance deposits and ~2.5% legal fees apply before handover.",
        ]
        # Check for conflicting evidence prices and disclose if found
        seen_prices: dict[str, set[float]] = {}
        for r in arsenal.records:
            pid = r.metadata.get("property_id")
            pr = r.metadata.get("price")
            if pid and isinstance(pr, (int, float)):
                seen_prices.setdefault(str(pid), set()).add(float(pr))
        for pid, pset in seen_prices.items():
            if len(pset) > 1:
                lim_lines.append(f"- **Source Conflict Disclosure ({pid}):** Conflicting price figures detected across sources ({sorted(pset)} EGP).")

        sections.append(
            ReportSection(
                section_type="uncertainty_limitations",
                title="8. Uncertainty & Limitations",
                content="\n".join(lim_lines),
                cited_claims=[],
            )
        )

        # 9. Final Synthesis & Advisory Recommendation
        syn_ev = [
            r.evidence_id
            for r in arsenal.records
            if r.source_type in ("financial_calculation", "property_tool", "developer_tool")
        ][:3] or default_ev
        if arsenal.get_by_id("E-ADV-SYNTHESIS") and "E-ADV-SYNTHESIS" not in syn_ev:
            syn_ev = ["E-ADV-SYNTHESIS", *syn_ev][:3]
        cite_tag = f" [{', '.join(syn_ev)}]" if syn_ev else ""

        if advisory_result and advisory_result.recommended_options:
            syn_claim_txt = advisory_result.primary_recommendation_summary
            ranked_lines = [
                f"**{advisory_result.primary_recommendation_summary}**{cite_tag}\n",
                f"{advisory_result.macro_guidance}{cite_tag}",
                "\n**Ranked Options:**",
            ]
            for opt in advisory_result.recommended_options[:3]:
                opt_evs = [eid for eid in (f"E-PROP-{opt.property_id}", f"E-CALC-ROI-{opt.property_id}", "E-ADV-SYNTHESIS") if arsenal.get_by_id(eid)] or syn_ev
                opt_tag = f" [{', '.join(opt_evs)}]" if opt_evs else ""
                ranked_lines.append(
                    f"- **#{opt.rank} {opt.project_name}** ({opt.developer_name}, Rating {opt.developer_rating}, {opt.location}) — "
                    f"Score {opt.composite_score}/100 | Strategy: {opt.recommended_strategy.strategy_name} "
                    f"(IRR {opt.recommended_strategy.leveraged_irr_pct:.1f}%/yr, USD-preserved {opt.usd_preserved_return_pct or 0:+.1f}%, "
                    f"Affordability: {opt.recommended_strategy.affordability_status}){opt_tag}"
                )
            ranked_lines.append("\n**Risk Mitigation Checklist:**")
            for chk in advisory_result.risk_mitigation_checklist:
                ranked_lines.append(f"- {chk}{cite_tag}")
            syn_body = "\n".join(ranked_lines)
        elif valuations:
            v = valuations[0]
            syn_claim_txt = v.explanation
            syn_body = f"{v.explanation} Ensure contract milestones and maintenance deposits are verified prior to commitment" + (f" [{', '.join(syn_ev)}]." if syn_ev else ".")
        else:
            diag_ev = [r.evidence_id for r in arsenal.records if "DIAG" in r.evidence_id] or syn_ev
            syn_ev = diag_ev
            syn_claim_txt = "Constraint Audit: 0 verified properties matched requested constraints."
            syn_body = (
                "No verified inventory met all stated constraints. Recommend relaxing location, unit type, or budget ceilings "
                "before committing capital" + (f" [{', '.join(syn_ev)}]." if syn_ev else ".")
            )

        claim_syn = CitedClaim(claim_text=syn_claim_txt, evidence_ids=syn_ev, claim_type="factual")
        all_cited_claims.append(claim_syn)
        sections.append(
            ReportSection(
                section_type="final_synthesis",
                title="9. Final Synthesis & Advisory Recommendation",
                content=syn_body,
                cited_claims=[claim_syn],
            )
        )

        # Apply Human-in-the-Loop section edits if provided
        if human_edits:
            for sec in sections:
                if sec.section_type in human_edits and human_edits[sec.section_type].strip():
                    sec.content = human_edits[sec.section_type].strip()
                    sec.human_edited = True

        cited_count = len([c for c in all_cited_claims if c.evidence_ids])
        uncited_count = len([c for c in all_cited_claims if not c.evidence_ids])

        return DraftReport(
            draft_number=draft_number,
            sections=sections,
            total_claims=len(all_cited_claims),
            cited_claims_count=cited_count,
            uncited_claims_count=uncited_count,
            metadata={"query": query, "total_evidence_available": len(arsenal.records), "human_edited": bool(human_edits)},
        )
