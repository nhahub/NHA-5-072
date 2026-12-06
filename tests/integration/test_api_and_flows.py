from fastapi.testclient import TestClient
from src.api.main import app
from src.graph.workflow import build_workflow
from src.models.research import UserPreferences
from src.models.state import GraphState, WorkflowPhase

client = TestClient(app)


def test_workflow_unanswerable_triggers_insufficient_evidence():
    wf = build_workflow()
    state_out = wf.invoke(
        GraphState(
            user_query="Find me a beachfront palace in downtown Cairo for under 50,000 EGP.",
            user_preferences=UserPreferences(budget_max=50_000.0, preferred_locations=["Downtown Cairo"]),
        )
    )
    state = GraphState(**state_out) if isinstance(state_out, dict) else state_out
    assert state.phase == WorkflowPhase.INSUFFICIENT_EVIDENCE
    assert len(state.property_results) == 0


def test_workflow_valuation_query():
    wf = build_workflow()
    state_out = wf.invoke(
        GraphState(
            user_query="I found a 160 sqm 3-bedroom semi-finished apartment in New Cairo asking 19 million EGP — is this overpriced?",
            user_preferences=UserPreferences(preferred_locations=["New Cairo"]),
        )
    )
    state = GraphState(**state_out) if isinstance(state_out, dict) else state_out
    assert state.phase == WorkflowPhase.COMPLETE
    assert state.query_intent == "property_valuation"
    assert len(state.valuation_results) >= 1
    assert state.valuation_results[0].deal_verdict == "overpriced"


def test_workflow_advisory_query():
    wf = build_workflow()
    state_out = wf.invoke(
        GraphState(
            user_query="Where should I invest up to 15M EGP in New Cairo? Recommend best payment strategy.",
            user_preferences=UserPreferences(
                budget_max=15_000_000.0,
                preferred_locations=["New Cairo"],
                available_down_payment=2_000_000.0,
                monthly_installment_capacity=130_000.0,
                investment_goal="capital_growth",
            ),
        )
    )
    state = GraphState(**state_out) if isinstance(state_out, dict) else state_out
    assert state.phase == WorkflowPhase.COMPLETE
    assert state.advisory_result is not None
    assert len(state.advisory_result.recommended_options) >= 1
    assert state.macro_context is not None


def test_api_endpoints_and_hitl_revision():
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.json()["status"] == "healthy"

    val_resp = client.post(
        "/api/v1/financial/valuation",
        json={
            "location": "New Cairo",
            "property_type": "apartment",
            "area_sqm": 165.0,
            "bedrooms": 3,
            "finishing": "semi_finished",
            "asking_price_egp": 19_000_000.0,
        },
    )
    assert val_resp.status_code == 200
    assert val_resp.json()["deal_verdict"] == "overpriced"

    macro_resp = client.get("/api/v1/financial/macro", params={"location": "New Cairo"})
    assert macro_resp.status_code == 200
    assert macro_resp.json()["district"] == "New Cairo"

    adv_resp = client.post(
        "/api/v1/financial/advisor",
        json={
            "location": "New Cairo",
            "budget_max": 15_000_000.0,
            "available_down_payment": 2_000_000.0,
            "monthly_installment_capacity": 140_000.0,
        },
    )
    assert adv_resp.status_code == 200
    assert len(adv_resp.json()["recommended_options"]) >= 1

    res_resp = client.post(
        "/api/v1/research",
        json={"query": "Find a 3-bedroom apartment in New Cairo under 15M EGP"},
    )
    assert res_resp.status_code == 200
    payload = res_resp.json()
    rid = payload["research_id"]
    assert payload["status"] == "complete"

    # Human-in-the-loop revision + Critic re-audit
    rev_resp = client.post(
        f"/api/v1/research/{rid}/revise",
        json={"section_edits": {"executive_summary": "Edited executive brief for Mivida New Cairo [E-PROP-PROP_001]."}},
    )
    assert rev_resp.status_code == 200
    rev_data = rev_resp.json()
    assert rev_data["final_report"]["human_edited"] is True
    assert rev_data["critique"] is not None

    # Verify Figma-styled production Web UI & benchmark routes
    home = client.get("/")
    assert home.status_code == 200
    assert "ATLAS AQAR" in home.text
    assert "/static/app.js" in home.text

    css_resp = client.get("/static/styles.css")
    js_resp = client.get("/static/app.js")
    assert css_resp.status_code == 200
    assert js_resp.status_code == 200

    bm_resp = client.get("/api/v1/benchmarks/summary")
    assert bm_resp.status_code == 200
    assert bm_resp.json()["evaluation"]["total_cases"] == 30
