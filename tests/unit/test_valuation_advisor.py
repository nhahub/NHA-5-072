import pytest
from src.engine.advisor import compare_payment_strategies, generate_investment_advice
from src.engine.installments import calculate_installment_schedule
from src.engine.macro import get_macro_context, normalize_district_name
from src.engine.roi import compute_annual_irr, estimate_roi
from src.engine.scenarios import run_scenario_analysis
from src.engine.valuation import compute_valuation_loocv, estimate_property_fair_value
from src.engine.validators import (
    validate_advisor_integrity,
    validate_installment_consistency,
    validate_roi_consistency,
    validate_valuation_consistency,
)
from src.models.property import PropertyListing
from src.models.research import UserPreferences
from src.tools.investment_advisor import InvestmentAdvisorParams, InvestmentAdvisorTool
from src.tools.property_search import PropertySearchParams, PropertySearchTool


def test_macro_aliases_and_snapshot():
    assert normalize_district_name("Golden Square Fifth Settlement") == "New Cairo"
    assert normalize_district_name("Ras El Hekma") == "North Coast"
    assert normalize_district_name("New Zayed") == "Sheikh Zayed"

    snap = get_macro_context("New Cairo")
    assert snap.egp_per_usd > 30.0
    assert snap.bank_cd_benchmark_pct > 10.0
    assert snap.district_median_price_per_sqm > 40_000.0


def test_hedonic_valuation_deal_verdicts():
    # Overpriced New Cairo unit
    over_val = estimate_property_fair_value(
        location="New Cairo",
        property_type="apartment",
        area_sqm=160.0,
        bedrooms=3,
        finishing="semi_finished",
        asking_price_egp=22_000_000.0,
    )
    ok_over, msg_over = validate_valuation_consistency(over_val)
    assert ok_over, msg_over
    assert over_val.deal_verdict == "overpriced"
    assert over_val.over_under_pct > 8.0

    # Undervalued bargain in Sheikh Zayed
    under_val = estimate_property_fair_value(
        location="Sheikh Zayed",
        property_type="apartment",
        area_sqm=165.0,
        bedrooms=3,
        finishing="finished",
        asking_price_egp=11_000_000.0,
    )
    ok_under, msg_under = validate_valuation_consistency(under_val)
    assert ok_under, msg_under
    assert under_val.deal_verdict == "undervalued"
    assert under_val.over_under_pct < -8.0


def test_roi_irr_and_npv_mechanics():
    sched = calculate_installment_schedule(
        total_price=10_000_000.0,
        down_payment_pct=10.0,
        duration_years=8.0,
        installment_frequency="quarterly",
    )
    assert validate_installment_consistency(sched)[0]
    assert sched.npv_present_value_egp is not None
    assert sched.npv_present_value_egp < sched.total_paid

    roi_leveraged = estimate_roi(
        purchase_price=10_000_000.0,
        holding_period_years=5,
        annual_appreciation_rate=0.16,
        annual_rental_yield_rate=0.08,
        installment_schedule=sched,
    )
    roi_cash = estimate_roi(
        purchase_price=10_000_000.0,
        holding_period_years=5,
        annual_appreciation_rate=0.16,
        annual_rental_yield_rate=0.08,
        installment_schedule=None,
    )
    assert validate_roi_consistency(roi_leveraged)[0]
    assert roi_leveraged.inflation_adjusted_real_roi_pct < roi_leveraged.total_roi_percentage
    assert roi_leveraged.leveraged_irr_annual_pct > roi_cash.leveraged_irr_annual_pct


def test_irr_sanity_simple_cashflow():
    # Invest 100 at t=0, receive 121 at t=2 -> 10% annual IRR
    irr = compute_annual_irr([(0.0, -100.0), (2.0, 121.0)])
    assert abs(irr - 0.10) < 0.005


def test_multi_strategy_financial_advisor():
    s_res = PropertySearchTool().execute(PropertySearchParams(location="New Cairo", max_price=15_000_000.0, max_results=5))
    props = [PropertyListing(**d) for d in s_res.data]
    prefs = UserPreferences(
        budget_max=15_000_000.0,
        preferred_locations=["New Cairo"],
        available_down_payment=1_600_000.0,
        monthly_installment_capacity=140_000.0,
        investment_goal="capital_growth",
        holding_period_years=5,
    )
    advice = generate_investment_advice(props, prefs, "Maximize capital growth with limited upfront cash")
    assert validate_advisor_integrity(advice.model_dump())[0]
    assert len(advice.recommended_options) == len(props)
    assert advice.recommended_options[0].rank == 1
    assert len(advice.recommended_options[0].yearly_projection) == 5

    # Front-loaded 100% cash should exceed 1.6M available_down_payment capacity
    strats = compare_payment_strategies(props[0], prefs, get_macro_context("New Cairo"))
    cash_strat = next(s for s in strats if s.archetype == "front_loaded_cash")
    assert cash_strat.affordability_status == "exceeds_capacity"


def test_hybrid_valuation_loocv_and_attributions():
    loocv = compute_valuation_loocv(country="EG")
    assert loocv["sample_size"] >= 32
    assert loocv["r2_score"] > 0.70
    assert loocv["median_ape_pct"] < 25.0
    assert loocv["within_20pct_rate"] >= 45.0

    sa_loocv = compute_valuation_loocv(country="SA")
    assert sa_loocv["sample_size"] >= 40
    assert sa_loocv["median_ape_pct"] < 30.0
    assert sa_loocv["r2_score"] > 0.30

    val = estimate_property_fair_value(
        location="New Cairo",
        property_type="apartment",
        area_sqm=160.0,
        bedrooms=3,
        finishing="semi_finished",
        asking_price_egp=19_000_000.0,
    )
    assert val.model_method == "hybrid_ridge_hedonic_comps"
    assert val.ridge_prediction_egp is not None and val.ridge_prediction_egp > 0
    assert val.comps_prediction_egp is not None and val.comps_prediction_egp > 0
    assert val.loocv_mape_pct is not None and val.loocv_mape_pct > 0
    assert len(val.feature_contributions) >= 3


def test_fx_breakeven_and_four_regime_scenarios():
    sched = calculate_installment_schedule(
        total_price=10_000_000.0,
        down_payment_pct=10.0,
        duration_years=8.0,
        installment_frequency="quarterly",
    )
    roi_leveraged = estimate_roi(
        purchase_price=10_000_000.0,
        holding_period_years=5,
        annual_appreciation_rate=0.16,
        annual_rental_yield_rate=0.08,
        installment_schedule=sched,
    )
    assert roi_leveraged.fx_breakeven_depreciation_pct is not None
    assert roi_leveraged.fx_breakeven_depreciation_pct > 0

    scenarios = run_scenario_analysis(
        purchase_price=10_000_000.0,
        baseline_roi=roi_leveraged,
        installment_schedule=sched,
        include_macro_stress=True,
    )
    assert len(scenarios) == 4
    assert any("FX & Inflation Stress" in s.scenario_name for s in scenarios)


def test_cross_district_investment_advisor_tool():
    res = InvestmentAdvisorTool().execute(
        InvestmentAdvisorParams(
            budget_max=15_000_000.0,
            available_down_payment=2_500_000.0,
            monthly_installment_capacity=150_000.0,
            holding_period_years=5,
        )
    )
    options = res.data["recommended_options"]
    assert len(options) >= 3
    assert len({opt["location"] for opt in options}) > 1
    top = options[0]
    assert top["effective_cash_closing_egp"] > 0
    assert top["usd_preserved_return_pct"] is not None
    assert top["recommended_strategy"]["total_closing_cash_egp"] > 0
    assert len(top["recommended_strategy"]["horizon_projections"]) >= 3


def test_saudi_macro_valuation_search_and_advisor():
    assert normalize_district_name("الرياض") == "Riyadh"
    macro_sa = get_macro_context("Riyadh")
    assert macro_sa.country == "SA"
    assert macro_sa.currency == "SAR"
    assert macro_sa.fx_per_usd == pytest.approx(3.75, abs=0.05)
    assert macro_sa.bank_cd_benchmark_pct == pytest.approx(4.8, abs=0.5)

    sa_search = PropertySearchTool().execute(
        PropertySearchParams(country="SA", location="الرياض", max_results=20)
    )
    assert sa_search.success
    assert len(sa_search.data) >= 5
    props_sa = [PropertyListing(**d) for d in sa_search.data]
    assert all(p.country == "SA" and p.currency == "SAR" and p.location == "Riyadh" for p in props_sa)

    val_sa = estimate_property_fair_value(
        location="Riyadh",
        property_type="villa",
        area_sqm=300.0,
        bedrooms=4,
        finishing="finished",
        asking_price_egp=2_500_000.0,
    )
    ok_sa, msg_sa = validate_valuation_consistency(val_sa)
    assert ok_sa, msg_sa
    assert val_sa.country == "SA"
    assert val_sa.currency == "SAR"
    assert val_sa.predicted_fair_price_egp > 0

    prefs_sa = UserPreferences(
        budget_max=4_000_000.0,
        preferred_country="SA",
        preferred_locations=["Riyadh"],
        available_down_payment=600_000.0,
        monthly_installment_capacity=40_000.0,
        holding_period_years=5,
    )
    adv_sa = generate_investment_advice(props_sa[:5], prefs_sa, "Invest in Riyadh residential property")
    assert validate_advisor_integrity(adv_sa.model_dump())[0]
    assert len(adv_sa.recommended_options) >= 1
    top_sa = adv_sa.recommended_options[0]
    assert top_sa.country == "SA"
    assert top_sa.currency == "SAR"
    assert top_sa.price_usd is not None and top_sa.price_usd > 0
