import pytest
from src.engine.advisor import compare_payment_strategies, generate_investment_advice
from src.engine.installments import calculate_installment_schedule
from src.engine.macro import get_macro_context, normalize_district_name
from src.engine.roi import compute_annual_irr, estimate_roi
from src.engine.valuation import estimate_property_fair_value
from src.engine.validators import (
    validate_advisor_integrity,
    validate_installment_consistency,
    validate_roi_consistency,
    validate_valuation_consistency,
)
from src.models.property import PropertyListing
from src.models.research import UserPreferences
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
