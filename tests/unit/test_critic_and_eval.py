from src.agents.critic import CriticAgent
from src.evaluation.metrics import run_critic_adversarial_efficacy_check
from src.models.evidence import EvidenceArsenal, EvidenceRecord
from src.models.property import PropertyListing
from src.models.report import CitedClaim, DraftReport, ReportSection
from src.models.research import ResearchPlan, ResearchTask, UserPreferences


def test_critic_adversarial_efficacy_catches_all_flaws():
    efficacy = run_critic_adversarial_efficacy_check()
    assert efficacy["detection_rate_pct"] == 100.0
    assert efficacy["defects_caught"] == 5
    assert efficacy["total_flawed_cases"] == 5


def test_critic_detects_constraint_violation_and_source_conflict():
    critic = CriticAgent()
    arsenal = EvidenceArsenal()
    arsenal.add(
        EvidenceRecord(
            evidence_id="E001",
            task_id="T01",
            source_type="property_tool",
            source_reference="properties.json#PROP_001",
            content="Mivida New Cairo 14,500,000 EGP.",
            metadata={"property_id": "PROP_001", "price": 14_500_000.0},
        )
    )
    arsenal.add(
        EvidenceRecord(
            evidence_id="E002",
            task_id="T01",
            source_type="web_search",
            source_reference="web_listing",
            content="Mivida New Cairo listed at 16,200,000 EGP.",
            metadata={"property_id": "PROP_001", "price": 16_200_000.0},
        )
    )
    arsenal.add(
        EvidenceRecord(
            evidence_id="E003",
            task_id="T02",
            source_type="developer_tool",
            source_reference="developers.json#DEV_001",
            content="Emaar Misr AAA rating.",
        )
    )

    plan = ResearchPlan(
        plan_id="PLAN_1",
        original_query="Apartment under 10M EGP",
        interpreted_intent="Search",
        tasks=[ResearchTask(task_id="T01", description="Search", task_type="property_search", completion_criteria="Found", status="completed")],
        execution_order=["T01"],
    )
    prefs = UserPreferences(budget_max=10_000_000.0, min_bedrooms=4)
    props = [
        PropertyListing(
            property_id="PROP_001",
            project_name="Mivida",
            developer_name="Emaar Misr",
            property_type="apartment",
            location="New Cairo",
            area_sqm=170.0,
            bedrooms=3,
            price=14_500_000.0,
            price_per_sqm=85294.12,
        )
    ]

    sec_types = [
        ("executive_summary", "1. Executive Summary"),
        ("research_scope", "2. Research Scope & Criteria"),
        ("property_findings", "3. Property Findings & Inventory Attributes"),
        ("comparative_analysis", "4. Comparative Analysis"),
        ("financial_analysis", "5. Deterministic Financial Analysis & Investment Projections"),
        ("market_context", "6. Market Context & Regional Catalysts"),
        ("evidence_citations", "7. Evidence Arsenal & Citations Registry"),
        ("uncertainty_limitations", "8. Uncertainty & Limitations"),
        ("final_synthesis", "9. Final Synthesis & Advisory Recommendation"),
    ]
    sections = [
        ReportSection(
            section_type=t,  # type: ignore[arg-type]
            title=title,
            content="Mivida in New Cairo costs 14,500,000 EGP [E001].",
            cited_claims=[CitedClaim(claim_text="Mivida New Cairo 14,500,000 EGP", evidence_ids=["E001"])] if t == "executive_summary" else [],
        )
        for t, title in sec_types
    ]

    res = critic.critique(DraftReport(sections=sections), arsenal, plan, prefs, properties=props)
    assert not res.checks_passed["4_constraint_satisfaction"]
    assert not res.checks_passed["6_conflicting_sources"]
    assert any(i.category == "constraint_violation" for i in res.issues)
    assert any(i.category == "conflicting_sources" for i in res.issues)
