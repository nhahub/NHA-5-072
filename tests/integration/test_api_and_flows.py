from fastapi.testclient import TestClient
from src.api.main import app
from src.graph.edges import route_after_critique
from src.graph.workflow import build_workflow
from src.models.critique import CritiqueResult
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
    bm_json = bm_resp.json()
    assert bm_json["evaluation"]["total_cases"] == 30
    assert bm_json["valuation_loocv"]["sample_size"] >= 32
    assert len(bm_json["ablation"]) == 4

    # Valuation LOOCV diagnostics + 4-regime scenarios + feedback loop
    diag_resp = client.get("/api/v1/financial/valuation/diagnostics")
    assert diag_resp.status_code == 200
    assert diag_resp.json()["loocv"]["sample_size"] >= 32
    assert diag_resp.json()["loocv"]["r2_score"] > 0.70

    sc_resp = client.post(
        "/api/v1/financial/scenarios",
        json={
            "purchase_price": 12_000_000.0,
            "holding_period_years": 5,
            "annual_appreciation_rate": 0.16,
            "annual_rental_yield_rate": 0.075,
            "location": "New Cairo",
            "down_payment_pct": 10.0,
            "duration_years": 8.0,
        },
    )
    assert sc_resp.status_code == 200
    sc_data = sc_resp.json()
    assert len(sc_data) == 4
    assert any("FX & Inflation Stress" in item["scenario_name"] for item in sc_data)

    fb_resp = client.post(
        f"/api/v1/research/{rid}/feedback",
        json={"rating": 5, "helpful": True, "comment": "Helpful cross-district breakdown", "category": "advisory"},
    )
    assert fb_resp.status_code == 200
    fb_list = fb_resp.json()["user_feedback"]
    assert len(fb_list) == 1
    assert fb_list[0]["rating"] == 5


def test_workflow_open_ended_cross_district_advisory():
    wf = build_workflow()
    state_out = wf.invoke(
        GraphState(
            user_query="Where should I invest 15M EGP across Egypt with 2M down payment and 140k monthly?",
        )
    )
    state = GraphState(**state_out) if isinstance(state_out, dict) else state_out
    assert state.phase == WorkflowPhase.COMPLETE
    assert state.advisory_result is not None
    districts = {opt.location for opt in state.advisory_result.recommended_options}
    assert len(districts) > 1
    assert any(step.get("phase") == "advise" for step in state.agent_trajectory)


def test_route_after_critique_reject_and_bounds():
    reject_crit = CritiqueResult(
        critique_id="CRIT_T1",
        draft_number=1,
        verdict="reject",
        overall_score=0.5,
        summary="Missing evidence",
    )
    st = GraphState(user_query="New Cairo investment", critique=reject_crit, retry_count=0, max_retries=3)
    assert route_after_critique(st) == "research"
    assert st.retry_count == 1

    st_capped = GraphState(user_query="New Cairo investment", critique=reject_crit, retry_count=3, max_retries=3)
    assert route_after_critique(st_capped) == "insufficient_evidence"


def test_multi_country_saudi_and_egypt_api_flows():
    all_props_resp = client.post("/api/v1/properties/search", json={"max_results": 300})
    assert all_props_resp.status_code == 200
    all_props = all_props_resp.json()
    assert len(all_props) >= 180
    countries = {p["country"] for p in all_props}
    assert {"EG", "SA"}.issubset(countries)
    portals = {p.get("source_portal") for p in all_props}
    assert any("Apify" in str(sp) for sp in portals)

    sa_search = client.post(
        "/api/v1/properties/search",
        json={"country": "SA", "location": "الرياض", "max_results": 20},
    )
    assert sa_search.status_code == 200
    sa_list = sa_search.json()
    assert len(sa_list) >= 5
    assert all(p["country"] == "SA" and p["currency"] == "SAR" for p in sa_list)

    val_sa = client.post(
        "/api/v1/financial/valuation",
        json={
            "location": "Riyadh",
            "property_type": "apartment",
            "area_sqm": 160.0,
            "bedrooms": 3,
            "finishing": "finished",
            "asking_price_egp": 1_200_000.0,
        },
    )
    assert val_sa.status_code == 200
    val_json = val_sa.json()
    assert val_json["country"] == "SA"
    assert val_json["currency"] == "SAR"

    sa_diag = client.get("/api/v1/financial/valuation/diagnostics", params={"country": "SA"})
    assert sa_diag.status_code == 200
    assert sa_diag.json()["loocv"]["sample_size"] >= 40

    sa_macro = client.get("/api/v1/financial/macro", params={"location": "Riyadh"})
    assert sa_macro.status_code == 200
    assert sa_macro.json()["country"] == "SA"
    assert sa_macro.json()["currency"] == "SAR"
    assert sa_macro.json()["fx_per_usd"] == 3.75

    sa_research = client.post(
        "/api/v1/research",
        json={
            "query": "Where should I invest up to 2.5M SAR in Riyadh, Saudi Arabia? Compare cash vs Saudi mortgage.",
            "preferences": {
                "preferred_country": "SA",
                "preferred_locations": ["Riyadh"],
                "budget_max": 2_500_000.0,
                "available_down_payment": 400_000.0,
                "monthly_installment_capacity": 30_000.0,
            },
        },
    )
    assert sa_research.status_code == 200
    sa_res_json = sa_research.json()
    assert sa_res_json["status"] == "complete"
    assert sa_res_json["macro_context"]["country"] == "SA"
    assert sa_res_json["macro_context"]["currency"] == "SAR"
