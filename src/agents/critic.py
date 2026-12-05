import re
import uuid
from typing import Any
from src.agents.prompts import load_prompt
from src.engine.validators import (
    validate_advisor_integrity,
    validate_installment_consistency,
    validate_roi_consistency,
    validate_valuation_consistency,
)
from src.models.critique import CritiqueIssue, CritiqueResult
from src.models.evidence import EvidenceArsenal
from src.models.financial import (
    FinancialAdvisorResult,
    FinancialAnalysis,
    PropertyValuationResult,
)
from src.models.property import PropertyListing
from src.models.report import CitedClaim, DraftReport, ReportSection
from src.models.research import ResearchPlan, UserPreferences

CITATION_PATTERN = re.compile(r"\[([A-Z0-9_-]+(?:\s*,\s*[A-Z0-9_-]+)*)\]")


def _extract_bracket_ids(text: str) -> list[str]:
    """Extracts explicit [E...] evidence IDs cited inside narrative report text."""
    found: list[str] = []
    for group in CITATION_PATTERN.findall(text):
        for token in group.split(","):
            tok = token.strip()
            if tok.startswith("E") and any(ch.isdigit() for ch in tok):
                found.append(tok)
    return found


def _extract_key_tokens(text: str) -> set[str]:
    """Extracts significant keywords and numbers for evidence grounding verification."""
    tokens = set(re.findall(r"[a-zA-Z]{4,}|\d[\d,\.]{2,}", text.lower()))
    stop = {"with", "from", "that", "this", "have", "over", "under", "egp", "years", "year", "research", "analysis", "report"}
    return tokens - stop


class CriticAgent:
    """
    Critic Agent that evaluates draft reports across all 7 rigorous verification dimensions:
    1. Evidence Existence (Claim objects + inline bracket [E...] IDs)
    2. Citation Support (Grounding overlap between claim text and cited EvidenceRecord)
    3. Numerical Consistency (Programmatic engine re-validation & cross-check)
    4. Constraint Satisfaction (Budget, location, bedrooms, impossible-query handling)
    5. Unsupported Claim Rate (Material numeric/factual sentences lacking citations)
    6. Conflicting Sources (Cross-evidence discrepancy detection & disclosure)
    7. Completeness (All 9 sections + all planned research tasks addressed)
    """

    def __init__(self) -> None:
        self.system_prompt = load_prompt("critic")

    def critique(
        self,
        draft: DraftReport,
        arsenal: EvidenceArsenal,
        plan: ResearchPlan | None = None,
        preferences: UserPreferences | None = None,
        properties: list[PropertyListing] | None = None,
        financial_results: list[FinancialAnalysis] | None = None,
        valuation_results: list[PropertyValuationResult] | None = None,
        advisory_result: FinancialAdvisorResult | None = None,
    ) -> CritiqueResult:
        issues: list[CritiqueIssue] = []
        valid_evidence_ids = {r.evidence_id for r in arsenal.records}
        checks_passed: dict[str, bool] = {
            "1_evidence_existence": True,
            "2_citation_support": True,
            "3_numerical_consistency": True,
            "4_constraint_satisfaction": True,
            "5_unsupported_claims": True,
            "6_conflicting_sources": True,
            "7_completeness": True,
        }

        total_citations = 0
        valid_citations = 0
        unsupported_sentences = 0
        material_sentences = 0

        # --- Check 1, 2, and 5: Evidence existence, citation support, and unsupported claims ---
        for sec in draft.sections:
            # 1a. Check CitedClaim objects
            for claim in sec.cited_claims:
                if not claim.evidence_ids:
                    checks_passed["5_unsupported_claims"] = False
                    issues.append(
                        CritiqueIssue(
                            issue_id=f"ISSUE_{uuid.uuid4().hex[:6]}",
                            category="unsupported_claim",
                            severity="major",
                            description=f"Claim in '{sec.title}' lacks supporting evidence ID: '{claim.claim_text[:70]}'",
                            affected_section=sec.title,
                            suggested_action="Link claim to existing Evidence Arsenal ID or remove speculative statement.",
                        )
                    )
                    continue

                claim_tokens = _extract_key_tokens(claim.claim_text)
                combined_ev_text = ""
                for eid in claim.evidence_ids:
                    total_citations += 1
                    rec = arsenal.get_by_id(eid)
                    if rec is not None:
                        valid_citations += 1
                        combined_ev_text += " " + rec.content + " " + str(rec.metadata)
                    else:
                        checks_passed["1_evidence_existence"] = False
                        issues.append(
                            CritiqueIssue(
                                issue_id=f"ISSUE_{uuid.uuid4().hex[:6]}",
                                category="invalid_citation",
                                severity="critical",
                                description=f"Cited evidence ID '{eid}' does not exist in Evidence Arsenal.",
                                affected_section=sec.title,
                                suggested_action=f"Remove fabricated ID '{eid}' or re-run retrieval.",
                            )
                        )

                # Check 2: Grounding overlap between claim and cited evidence content
                if combined_ev_text and claim_tokens:
                    ev_tokens = _extract_key_tokens(combined_ev_text)
                    overlap = claim_tokens & ev_tokens
                    if len(overlap) == 0:
                        checks_passed["2_citation_support"] = False
                        issues.append(
                            CritiqueIssue(
                                issue_id=f"ISSUE_{uuid.uuid4().hex[:6]}",
                                category="missing_evidence",
                                severity="major",
                                description=f"Cited evidence {claim.evidence_ids} does not clearly substantiate claim: '{claim.claim_text[:70]}'",
                                affected_section=sec.title,
                                suggested_action="Cite the exact matching evidence record or revise claim wording.",
                            )
                        )

            # 1b. Check inline [E...] bracket references in narrative text
            inline_ids = _extract_bracket_ids(sec.content)
            for eid in inline_ids:
                total_citations += 1
                if eid in valid_evidence_ids:
                    valid_citations += 1
                else:
                    checks_passed["1_evidence_existence"] = False
                    issues.append(
                        CritiqueIssue(
                            issue_id=f"ISSUE_{uuid.uuid4().hex[:6]}",
                            category="invalid_citation",
                            severity="critical",
                            description=f"Inline citation '[{eid}]' in '{sec.title}' does not exist in Evidence Arsenal.",
                            affected_section=sec.title,
                            suggested_action=f"Replace invalid inline reference '[{eid}]' with grounded evidence ID.",
                        )
                    )

            # 5. Scan narrative sentences with quantitative figures for missing citations
            if sec.section_type in ("executive_summary", "property_findings", "financial_analysis", "market_context", "final_synthesis"):
                for raw_line in sec.content.splitlines():
                    line = raw_line.strip()
                    if not line or line.startswith("|") or line.startswith("#") or line.startswith("---"):
                        continue
                    has_quant = bool(re.search(r"\b\d[\d,\.]*\s*(?:egp|%|sqm|years?|yrs?)\b", line, re.IGNORECASE))
                    if has_quant:
                        material_sentences += 1
                        line_cites = _extract_bracket_ids(line)
                        sec_has_cites = len(sec.cited_claims) > 0 and any(c.evidence_ids for c in sec.cited_claims)
                        if not line_cites and not sec_has_cites:
                            unsupported_sentences += 1

        if unsupported_sentences > 0:
            checks_passed["5_unsupported_claims"] = False
            issues.append(
                CritiqueIssue(
                    issue_id=f"ISSUE_{uuid.uuid4().hex[:6]}",
                    category="unsupported_claim",
                    severity="major",
                    description=f"Detected {unsupported_sentences} quantitative claim line(s) lacking explicit [E...] citations.",
                    affected_section="Narrative Grounding",
                    suggested_action="Attach deterministic or retrieved evidence IDs to every numeric claim.",
                )
            )

        # --- Check 3: Numerical Consistency ---
        fin_checks_total = 0
        fin_checks_passed = 0
        for fa in (financial_results or []):
            fin_checks_total += 2
            ok_i, msg_i = validate_installment_consistency(fa.selected_payment_plan)
            if ok_i:
                fin_checks_passed += 1
            else:
                checks_passed["3_numerical_consistency"] = False
                issues.append(
                    CritiqueIssue(
                        issue_id=f"ISSUE_{uuid.uuid4().hex[:6]}",
                        category="numerical_error",
                        severity="critical",
                        description=f"Installment error on {fa.property_id}: {msg_i}",
                        affected_section="5. Deterministic Financial Analysis & Investment Projections",
                        suggested_action="Re-run InstallmentCalcTool and regenerate financial section.",
                    )
                )

            ok_r, msg_r = validate_roi_consistency(fa.baseline_roi)
            if ok_r:
                fin_checks_passed += 1
            else:
                checks_passed["3_numerical_consistency"] = False
                issues.append(
                    CritiqueIssue(
                        issue_id=f"ISSUE_{uuid.uuid4().hex[:6]}",
                        category="numerical_error",
                        severity="critical",
                        description=f"ROI error on {fa.property_id}: {msg_r}",
                        affected_section="5. Deterministic Financial Analysis & Investment Projections",
                        suggested_action="Re-run ROIEstimatorTool and regenerate financial section.",
                    )
                )

        for val in (valuation_results or []):
            fin_checks_total += 1
            ok_v, msg_v = validate_valuation_consistency(val)
            if ok_v:
                fin_checks_passed += 1
            else:
                checks_passed["3_numerical_consistency"] = False
                issues.append(
                    CritiqueIssue(
                        issue_id=f"ISSUE_{uuid.uuid4().hex[:6]}",
                        category="numerical_error",
                        severity="critical",
                        description=f"Valuation error: {msg_v}",
                        affected_section="3. Property Findings & Inventory Attributes",
                        suggested_action="Re-run PropertyValuationTool.",
                    )
                )

        if advisory_result is not None:
            fin_checks_total += 1
            ok_a, msg_a = validate_advisor_integrity(advisory_result.model_dump())
            if ok_a:
                fin_checks_passed += 1
            else:
                checks_passed["3_numerical_consistency"] = False
                issues.append(
                    CritiqueIssue(
                        issue_id=f"ISSUE_{uuid.uuid4().hex[:6]}",
                        category="numerical_error",
                        severity="major",
                        description=f"Advisory ranking integrity error: {msg_a}",
                        affected_section="9. Final Synthesis & Advisory Recommendation",
                        suggested_action="Re-sort advisory options by composite score.",
                    )
                )

        fin_accuracy = (fin_checks_passed / fin_checks_total * 100.0) if fin_checks_total > 0 else 100.0

        # --- Check 4: Constraint Satisfaction ---
        if preferences:
            b_max = (plan.constraints_extracted.get("budget_max") if plan else None) or preferences.budget_max
            for p in (properties or []):
                if b_max and p.price > b_max * 1.05:
                    checks_passed["4_constraint_satisfaction"] = False
                    issues.append(
                        CritiqueIssue(
                            issue_id=f"ISSUE_{uuid.uuid4().hex[:6]}",
                            category="constraint_violation",
                            severity="major",
                            description=f"Property {p.project_name} ({p.price:,.0f} EGP) exceeds user max budget ({b_max:,.0f} EGP).",
                            affected_section="3. Property Findings & Inventory Attributes",
                            suggested_action="Filter out over-budget options or disclose stretch budget explicitly.",
                        )
                    )
                if preferences.min_bedrooms and p.bedrooms is not None and p.bedrooms < preferences.min_bedrooms:
                    checks_passed["4_constraint_satisfaction"] = False
                    issues.append(
                        CritiqueIssue(
                            issue_id=f"ISSUE_{uuid.uuid4().hex[:6]}",
                            category="constraint_violation",
                            severity="major",
                            description=f"Property {p.project_name} ({p.bedrooms} beds) has fewer than requested {preferences.min_bedrooms} bedrooms.",
                            affected_section="3. Property Findings & Inventory Attributes",
                            suggested_action="Re-search inventory matching minimum bedroom requirement.",
                        )
                    )

        # --- Check 6: Conflicting Sources ---
        prop_prices_seen: dict[str, set[float]] = {}
        for rec in arsenal.records:
            pid = rec.metadata.get("property_id")
            price = rec.metadata.get("price")
            if pid and isinstance(price, (int, float)):
                prop_prices_seen.setdefault(str(pid), set()).add(float(price))
        conflicts = [pid for pid, pset in prop_prices_seen.items() if len(pset) > 1]
        if conflicts:
            lim_sec = next((s for s in draft.sections if s.section_type == "uncertainty_limitations"), None)
            if not lim_sec or not any(pid in lim_sec.content or "conflict" in lim_sec.content.lower() for pid in conflicts):
                checks_passed["6_conflicting_sources"] = False
                issues.append(
                    CritiqueIssue(
                        issue_id=f"ISSUE_{uuid.uuid4().hex[:6]}",
                        category="conflicting_sources",
                        severity="minor",
                        description=f"Detected differing price figures across sources for {conflicts} without explicit conflict disclosure.",
                        affected_section="8. Uncertainty & Limitations",
                        suggested_action="Disclose source price discrepancies in Uncertainty & Limitations.",
                    )
                )

        # --- Check 7: Completeness ---
        expected_sections = {
            "executive_summary",
            "research_scope",
            "property_findings",
            "comparative_analysis",
            "financial_analysis",
            "market_context",
            "evidence_citations",
            "uncertainty_limitations",
            "final_synthesis",
        }
        present_sections = {s.section_type for s in draft.sections}
        missing = expected_sections - present_sections
        if missing:
            checks_passed["7_completeness"] = False
            issues.append(
                CritiqueIssue(
                    issue_id=f"ISSUE_{uuid.uuid4().hex[:6]}",
                    category="incomplete_coverage",
                    severity="critical",
                    description=f"Draft report is missing mandatory sections: {', '.join(sorted(missing))}.",
                    affected_section="Structure",
                    suggested_action="Instruct Writer to generate all 9 mandatory report sections.",
                )
            )

        if plan:
            failed_tasks = [t.task_id for t in plan.tasks if t.status in ("failed", "insufficient_data")]
            if failed_tasks and len(properties or []) == 0 and plan.query_category in ("property_search", "investment_advisory"):
                checks_passed["7_completeness"] = False
                issues.append(
                    CritiqueIssue(
                        issue_id=f"ISSUE_{uuid.uuid4().hex[:6]}",
                        category="missing_evidence",
                        severity="critical",
                        description=f"Core research tasks {failed_tasks} returned insufficient verified property inventory.",
                        affected_section="3. Property Findings & Inventory Attributes",
                        suggested_action="Exit with insufficient_evidence or relax constraints.",
                    )
                )

        if len(arsenal.records) < 3:
            checks_passed["7_completeness"] = False
            issues.append(
                CritiqueIssue(
                    issue_id=f"ISSUE_{uuid.uuid4().hex[:6]}",
                    category="missing_evidence",
                    severity="major",
                    description=f"Evidence Arsenal contains only {len(arsenal.records)} records (threshold >= 3).",
                    affected_section="Evidence",
                    suggested_action="Trigger secondary retrieval for missing evidence dimensions.",
                )
            )

        # Calculate honest metrics
        citation_precision = (valid_citations / total_citations * 100.0) if total_citations > 0 else 0.0
        unsupported_rate = (unsupported_sentences / material_sentences * 100.0) if material_sentences > 0 else 0.0
        critical_issues = [i for i in issues if i.severity == "critical"]
        major_issues = [i for i in issues if i.severity == "major"]
        minor_issues = [i for i in issues if i.severity == "minor"]

        score = max(0.0, 1.0 - (len(critical_issues) * 0.30 + len(major_issues) * 0.14 + len(minor_issues) * 0.04))

        if critical_issues or score < 0.60:
            verdict = "reject"
            re_research: list[str] = []
            if any(i.category in ("invalid_citation", "missing_evidence") for i in critical_issues):
                re_research.append("T01")
            if any(i.category == "numerical_error" for i in critical_issues):
                re_research.append("T05" if plan and any(t.task_id == "T05" for t in plan.tasks) else "T03")
            if not re_research:
                re_research = ["T01"]
            summary = (
                f"Draft rejected ({len(critical_issues)} critical, {len(major_issues)} major issues). "
                f"Re-routing tasks {re_research} to Researcher."
            )
        elif major_issues or score < 0.88:
            verdict = "accept_with_notes"
            re_research = []
            summary = (
                f"Draft approved with cautionary notes ({len(major_issues)} major, {len(minor_issues)} minor). "
                f"Score: {score * 100:.1f}%."
            )
        else:
            verdict = "accept"
            re_research = []
            summary = (
                f"Draft verified across 7 audit dimensions ({sum(checks_passed.values())}/7 checks passed, "
                f"{citation_precision:.1f}% citation precision, {fin_accuracy:.1f}% financial accuracy)."
            )

        return CritiqueResult(
            critique_id=f"CRIT_{uuid.uuid4().hex[:8].upper()}",
            draft_number=draft.draft_number,
            verdict=verdict,
            issues=issues,
            re_research_tasks=re_research,
            overall_score=round(score, 2),
            summary=summary,
            evidence_coverage_pct=round(min(100.0, (len(arsenal.records) / 6.0) * 100.0), 1),
            citation_precision_pct=round(citation_precision, 1),
            financial_accuracy_pct=round(fin_accuracy, 1),
            unsupported_claim_rate_pct=round(unsupported_rate, 1),
            checks_passed=checks_passed,
        )
