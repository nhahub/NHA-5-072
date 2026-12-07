import json
from pathlib import Path
from typing import Literal
from config.settings import settings
from src.engine.installments import calculate_installment_schedule
from src.engine.macro import convert_to_usd, get_macro_context
from src.engine.roi import estimate_roi
from src.engine.valuation import estimate_property_fair_value
from src.models.financial import (
    AdvisorOption,
    FinancialAdvisorResult,
    MacroContextSnapshot,
    PropertyValuationResult,
    StrategyEvaluation,
)
from src.models.property import Developer, PropertyListing
from src.models.research import UserPreferences

SOLVENCY_SCORES: dict[str, float] = {
    "AAA": 98.0,
    "AA+": 92.0,
    "AA": 86.0,
    "AA-": 80.0,
    "A+": 74.0,
    "A": 68.0,
}


def _load_developer_ratings(developers_path: Path | None = None) -> dict[str, str]:
    path = developers_path or (settings.RAW_DATA_DIR / "developers.json")
    ratings: dict[str, str] = {}
    if path.exists():
        with open(path, "r", encoding="utf-8") as f:
            for item in json.load(f):
                dev = Developer(**item)
                ratings[dev.name.lower()] = dev.financial_solvency_rating or "AA"
    return ratings


def _delivery_year_offset(delivery_date: str | None) -> int:
    if not delivery_date or "ready" in delivery_date.lower():
        return 1
    if "2025" in delivery_date or "2026" in delivery_date:
        return 1
    if "2027" in delivery_date:
        return 2
    return 3


def compare_payment_strategies(
    prop: PropertyListing,
    preferences: UserPreferences,
    macro: MacroContextSnapshot,
) -> list[StrategyEvaluation]:
    """
    Models the 3 canonical real-estate investment payment archetypes requested by buyers:
    1. Front-Loaded / Cash-Heavy (high upfront payment capturing cash discount)
    2. Balanced Core (moderate down payment, medium installment horizon)
    3. Back-Loaded / Leveraged Long-Horizon (low down payment, maximum inflation-erosion leverage)
    """
    holding_years = max(2, preferences.holding_period_years)
    cpi = macro.cpi_inflation_pct / 100.0
    fx_dep = macro.expected_egp_depreciation_pct / 100.0
    cd_rate = macro.bank_cd_benchmark_pct / 100.0
    app_rate = macro.district_nominal_appreciation_pct / 100.0
    rent_rate = macro.district_rental_yield_pct / 100.0
    cur = prop.currency or ("SAR" if prop.country == "SA" else "EGP")
    disc_rate = 0.06 if prop.country == "SA" else 0.20
    rental_start = _delivery_year_offset(prop.delivery_date)

    # Check if property already specifies a cash discount plan
    cash_discount_pct = 8.0 if prop.country == "SA" else 22.0
    for plan in prop.payment_plans:
        if plan.down_payment_percentage >= 99.0 and plan.total_price < prop.price:
            cash_discount_pct = round(((prop.price - plan.total_price) / prop.price) * 100.0, 1)
            break

    max_plan_years = max((p.duration_years for p in prop.payment_plans), default=8.0)
    if max_plan_years < 3.0:
        max_plan_years = 6.0

    dp_threshold = 1_500_000 if prop.country == "SA" else 15_000_000
    archetypes: list[tuple[str, Literal["front_loaded_cash", "balanced_core", "back_loaded_leveraged"], float, float, float]] = [
        ("Front-Loaded Cash Discount", "front_loaded_cash", 100.0, 0.25, cash_discount_pct),
        ("Balanced Core (20% DP / 5-Yr)", "balanced_core", 20.0, min(5.0, max(3.0, max_plan_years)), 3.0 if prop.country == "SA" else 6.0),
        ("Back-Loaded Leveraged (5-10% DP / Extended)", "back_loaded_leveraged", 10.0 if prop.price > dp_threshold else 5.0, max(7.0, max_plan_years), 0.0),
    ]

    evals: list[StrategyEvaluation] = []
    for name, arch, dp_pct, yrs, disc_pct in archetypes:
        eff_price = round(prop.price * (1.0 - disc_pct / 100.0), 2)
        sched = calculate_installment_schedule(
            total_price=eff_price,
            down_payment_pct=dp_pct,
            duration_years=yrs,
            installment_frequency="quarterly",
            property_id=prop.property_id,
            plan_name=name,
            annual_discount_rate=disc_rate,
        )
        roi = estimate_roi(
            purchase_price=eff_price,
            holding_period_years=holding_years,
            annual_appreciation_rate=app_rate,
            annual_rental_yield_rate=rent_rate,
            property_id=prop.property_id,
            cpi_inflation_rate=cpi,
            egp_depreciation_rate=fx_dep,
            bank_cd_annual_rate=cd_rate,
            installment_schedule=sched,
            rental_start_year=rental_start,
        )

        monthly_eq = round((sched.installment_amount / 3.0), 2) if sched.number_of_installments > 0 else 0.0
        # Total cash closing requirement includes 8% maintenance deposit + 2.5% closing/legal fees
        total_closing_cash = round(sched.down_payment + eff_price * 0.105, 2)

        # Multi-horizon exit sensitivity (2yr handover flip, 5yr core, 8yr full cycle)
        horizon_projs: list[dict[str, float]] = []
        for h_yr in (2, 5, 8):
            h_roi = estimate_roi(
                purchase_price=eff_price,
                holding_period_years=h_yr,
                annual_appreciation_rate=app_rate,
                annual_rental_yield_rate=rent_rate,
                property_id=prop.property_id,
                cpi_inflation_rate=cpi,
                egp_depreciation_rate=fx_dep,
                bank_cd_annual_rate=cd_rate,
                installment_schedule=sched,
                rental_start_year=rental_start,
            )
            horizon_projs.append({
                "horizon_years": float(h_yr),
                "nominal_roi_pct": h_roi.total_roi_percentage,
                "real_roi_pct": h_roi.inflation_adjusted_real_roi_pct or 0.0,
                "usd_return_pct": h_roi.usd_equivalent_return_pct or 0.0,
                "leveraged_irr_pct": h_roi.leveraged_irr_annual_pct or 0.0,
                "excess_vs_cd_pct": h_roi.excess_return_vs_cd_pct or 0.0,
                "fx_breakeven_pct": h_roi.fx_breakeven_depreciation_pct or 0.0,
            })

        # Affordability assessment against user constraints
        afford_status: Literal["affordable", "stretched", "exceeds_capacity"] = "affordable"
        if preferences.available_down_payment is not None and sched.down_payment > preferences.available_down_payment:
            ratio = sched.down_payment / max(1.0, preferences.available_down_payment)
            afford_status = "exceeds_capacity" if ratio > 1.2 else "stretched"
        if preferences.monthly_installment_capacity is not None and monthly_eq > preferences.monthly_installment_capacity:
            ratio = monthly_eq / max(1.0, preferences.monthly_installment_capacity)
            if ratio > 1.25:
                afford_status = "exceeds_capacity"
            elif afford_status == "affordable":
                afford_status = "stretched"

        # Suitability score (0-100)
        irr = roi.leveraged_irr_annual_pct or 0.0
        real_roi = roi.inflation_adjusted_real_roi_pct or 0.0
        excess_cd = roi.excess_return_vs_cd_pct or 0.0

        score = 52.0
        score += min(28.0, max(-15.0, (irr - 18.0) * 1.1))
        score += min(12.0, max(-12.0, real_roi * 0.25))

        if afford_status == "affordable":
            score += 12.0
        elif afford_status == "stretched":
            score -= 8.0
        else:
            score -= 30.0

        if preferences.investment_goal == "capital_growth" and arch == "back_loaded_leveraged":
            score += 8.0
        elif preferences.investment_goal == "rental_yield" and arch in ("front_loaded_cash", "balanced_core"):
            score += 7.0
        elif preferences.investment_goal == "personal_use" and arch == "balanced_core":
            score += 7.0

        if preferences.risk_tolerance == "conservative" and arch == "front_loaded_cash":
            score += 6.0
        elif preferences.risk_tolerance == "aggressive" and arch == "back_loaded_leveraged":
            score += 6.0

        rationale = (
            f"DP {sched.down_payment:,.0f} {cur} ({dp_pct:.0f}%), monthly eq. {monthly_eq:,.0f} {cur}, "
            f"NPV cost {sched.npv_present_value_egp or eff_price:,.0f} {cur}, leveraged IRR {irr:.1f}%/yr "
            f"({excess_cd:+.1f} pp vs Bank CD)."
        )

        evals.append(
            StrategyEvaluation(
                strategy_name=name,
                archetype=arch,
                currency=cur,
                down_payment_pct=dp_pct,
                down_payment_egp=sched.down_payment,
                duration_years=yrs,
                effective_price_egp=eff_price,
                cash_discount_pct=disc_pct,
                periodic_installment_egp=sched.installment_amount,
                installment_frequency="quarterly",
                monthly_equivalent_egp=monthly_eq,
                npv_cost_egp=sched.npv_present_value_egp or eff_price,
                leveraged_irr_pct=irr,
                nominal_roi_pct=roi.total_roi_percentage,
                real_inflation_adjusted_roi_pct=real_roi,
                excess_vs_bank_cd_pct=excess_cd,
                affordability_status=afford_status,
                suitability_score=round(max(0.0, min(100.0, score)), 1),
                total_closing_cash_egp=total_closing_cash,
                horizon_projections=horizon_projs,
                rationale=rationale,
            )
        )

    evals.sort(key=lambda s: s.suitability_score, reverse=True)
    return evals


def generate_investment_advice(
    properties: list[PropertyListing],
    preferences: UserPreferences,
    user_objective: str,
    macro: MacroContextSnapshot | None = None,
    valuations: dict[str, PropertyValuationResult] | None = None,
    developers_path: Path | None = None,
) -> FinancialAdvisorResult:
    """
    Synthesizes Macro Economics + Comparable Fair Valuation + Developer Solvency + 3 Payment Archetypes
    into a ranked, personalized Financial Advisory Portfolio Recommendation.
    """
    target_loc = preferences.preferred_locations[0] if preferences.preferred_locations else (properties[0].location if properties else "New Cairo")
    macro_snap = macro or get_macro_context(target_loc)
    dev_ratings = _load_developer_ratings(developers_path)
    holding_years = max(2, preferences.holding_period_years)

    options: list[AdvisorOption] = []
    ev_ids: list[str] = list(macro_snap.evidence_ids)

    for prop in properties[:6]:
        prop_macro = get_macro_context(prop.location)
        val = (valuations or {}).get(prop.property_id) or estimate_property_fair_value(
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

        strategies = compare_payment_strategies(prop, preferences, prop_macro)
        best_strat = strategies[0]
        alt_strats = strategies[1:]

        dev_rating = dev_ratings.get(prop.developer_name.lower(), "AA")
        dev_score = SOLVENCY_SCORES.get(dev_rating, 82.0)

        # Fair value gap: negative means discounted bargain
        gap_pct = val.over_under_pct if val.over_under_pct is not None else 0.0
        val_score = max(40.0, min(100.0, 78.0 - gap_pct * 1.4))

        # Budget alignment
        budget_score = 88.0
        if preferences.budget_max and prop.price > preferences.budget_max:
            over_ratio = (prop.price - preferences.budget_max) / preferences.budget_max
            budget_score = max(20.0, 80.0 - over_ratio * 150.0)

        # Composite score weighted by user risk tolerance and goal
        if preferences.risk_tolerance == "conservative":
            composite = 0.35 * best_strat.suitability_score + 0.35 * dev_score + 0.20 * val_score + 0.10 * budget_score
        else:
            composite = 0.48 * best_strat.suitability_score + 0.20 * dev_score + 0.22 * val_score + 0.10 * budget_score

        # Multi-year wealth projection
        app_rate = prop_macro.district_nominal_appreciation_pct / 100.0
        rent_rate = prop_macro.district_rental_yield_pct / 100.0
        cpi = prop_macro.cpi_inflation_pct / 100.0
        cd_rate = prop_macro.bank_cd_benchmark_pct / 100.0
        rental_start = _delivery_year_offset(prop.delivery_date)

        yearly_proj: list[dict[str, float]] = []
        cum_rent = 0.0
        for yr in range(1, holding_years + 1):
            prop_val = round(best_strat.effective_price_egp * ((1.0 + app_rate) ** yr), 0)
            if yr >= rental_start:
                cum_rent += round(best_strat.effective_price_egp * max(0.0, rent_rate - 0.015), 0)
            total_wealth = prop_val + cum_rent
            real_wealth = round(total_wealth / ((1.0 + cpi) ** yr), 0)
            cd_alt = round(best_strat.effective_price_egp * ((1.0 + cd_rate) ** yr), 0)
            yearly_proj.append(
                {
                    "year": float(yr),
                    "nominal_property_value_egp": prop_val,
                    "cumulative_net_rent_egp": cum_rent,
                    "total_nominal_wealth_egp": total_wealth,
                    "real_inflation_adjusted_wealth_egp": real_wealth,
                    "bank_cd_alternative_egp": cd_alt,
                }
            )

        pros = [
            f"Best-fit payment strategy: {best_strat.strategy_name} (IRR {best_strat.leveraged_irr_pct:.1f}%/yr).",
            f"Valuation check: {val.deal_verdict.replace('_', ' ')} ({gap_pct:+.1f}% vs fair market benchmark).",
            f"Developer solvency {dev_rating} with {prop_macro.district} liquidity score {prop_macro.district_liquidity_score:.2f}.",
        ]
        risks = []
        if best_strat.affordability_status != "affordable":
            risks.append(f"Payment schedule is {best_strat.affordability_status.replace('_', ' ')} relative to stated cash/monthly capacity.")
        if prop.delivery_date and "ready" not in prop.delivery_date.lower():
            risks.append(f"Off-plan delivery ({prop.delivery_date}) defers rental cashflow and carries handover execution risk.")
        if best_strat.excess_vs_bank_cd_pct < 0:
            risks.append(f"IRR trails risk-free {prop_macro.bank_cd_benchmark_pct:.1f}% bank CDs; value rests on long-term USD/inflation hedging.")
        if not risks:
            risks.append("8%-10% maintenance deposit due prior to key handover adds to cash outlay.")

        ev_ids.extend([f"E-PROP-{prop.property_id}", f"E-CALC-ROI-{prop.property_id}"])

        fx_dep_pct = prop_macro.expected_egp_depreciation_pct / 100.0
        usd_preserved = round((((1.0 + best_strat.nominal_roi_pct / 100.0) / ((1.0 + fx_dep_pct) ** holding_years)) - 1.0) * 100.0, 2)

        options.append(
            AdvisorOption(
                rank=1,
                property_id=prop.property_id,
                project_name=prop.project_name,
                developer_name=prop.developer_name,
                location=prop.location,
                country=prop.country,
                currency=prop.currency,
                price_egp=prop.price,
                price_usd=prop.price_usd or convert_to_usd(prop.price, prop.currency),
                fair_value_egp=val.predicted_fair_price_egp,
                fair_value_gap_pct=round(gap_pct, 2),
                developer_rating=dev_rating,
                recommended_strategy=best_strat,
                alternative_strategies=alt_strats,
                composite_score=round(composite, 1),
                usd_preserved_return_pct=usd_preserved,
                effective_cash_closing_egp=best_strat.total_closing_cash_egp,
                yearly_projection=yearly_proj,
                pros=pros,
                risks=risks,
            )
        )

    options.sort(key=lambda o: o.composite_score, reverse=True)
    for idx, opt in enumerate(options, start=1):
        opt.rank = idx

    districts_evaluated = sorted({o.location for o in options})
    dist_scope = f" across {len(districts_evaluated)} districts ({', '.join(districts_evaluated)})" if len(districts_evaluated) > 1 else ""
    if options:
        top = options[0]
        summary = (
            f"Top Recommendation (#1{dist_scope}): {top.project_name} by {top.developer_name} in {top.location} "
            f"(Score {top.composite_score}/100, Developer Rating {top.developer_rating}). "
            f"Optimal structure: {top.recommended_strategy.strategy_name} — "
            f"DP {top.recommended_strategy.down_payment_egp:,.0f} {top.currency} (Total w/ closing fees: "
            f"{top.effective_cash_closing_egp or top.recommended_strategy.down_payment_egp:,.0f} {top.currency}), "
            f"Monthly Eq. {top.recommended_strategy.monthly_equivalent_egp:,.0f} {top.currency}, "
            f"Leveraged IRR {top.recommended_strategy.leveraged_irr_pct:.1f}%/yr "
            f"({top.recommended_strategy.excess_vs_bank_cd_pct:+.1f} pp vs Bank CD; "
            f"USD-preserved return {top.usd_preserved_return_pct or 0:+.1f}%)."
        )
    else:
        summary = "No verified inventory matched the stated constraints to build a ranked portfolio allocation."

    macro_guidance = (
        f"Macro Regime ({macro_snap.as_of_date} · {macro_snap.country}): Spot FX ~{macro_snap.fx_per_usd:.2f} {macro_snap.currency}/USD "
        f"(est. {macro_snap.expected_egp_depreciation_pct:.1f}%/yr depreciation), "
        f"CPI inflation {macro_snap.cpi_inflation_pct:.1f}%, Bank deposit/CD yield {macro_snap.bank_cd_benchmark_pct:.1f}%. "
        f"0% extended developer plans (Back-Loaded Leverage) reduce effective NPV cost when nominal inflation/discount rates are high, "
        f"whereas Cash Discount plans suit Ready-to-Move rental-yield buyers."
    )

    checklist = [
        "Verify developer NUCA/land allocation and escrow milestone compliance before signing.",
        "Budget an extra 8%-10% maintenance deposit and ~2.5% legal/club transfer fees.",
        "Stress-test monthly installment affordability against a +20% household buffer.",
        "Confirm contractual delay penalties and finishing specifications in writing.",
    ]

    # Deduplicate evidence IDs while preserving order
    seen: set[str] = set()
    unique_evs = [eid for eid in ev_ids if not (eid in seen or seen.add(eid))]

    return FinancialAdvisorResult(
        user_objective=user_objective,
        macro_snapshot=macro_snap,
        recommended_options=options,
        primary_recommendation_summary=summary,
        macro_guidance=macro_guidance,
        risk_mitigation_checklist=checklist,
        evidence_ids=unique_evs,
    )
