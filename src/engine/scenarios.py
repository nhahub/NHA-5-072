from typing import Any
from src.engine.roi import estimate_roi
from src.models.financial import InstallmentSchedule, ROIResult, ScenarioResult


def run_scenario_analysis(
    purchase_price: float,
    baseline_roi: ROIResult,
    custom_scenarios: list[dict[str, Any]] | None = None,
    cpi_inflation_rate: float = 0.165,
    egp_depreciation_rate: float = 0.09,
    bank_cd_annual_rate: float = 0.235,
    installment_schedule: InstallmentSchedule | None = None,
    rental_start_year: int = 1,
    include_macro_stress: bool = False,
) -> list[ScenarioResult]:
    """
    Evaluates sensitivity scenarios across Conservative, Base, High-Growth,
    and optional FX/Inflation Shock regimes while preserving installment leverage and macro hurdles.
    """
    base_app = baseline_roi.annual_appreciation_rate
    base_rent = baseline_roi.annual_rental_yield_rate if baseline_roi.annual_rental_yield_rate is not None else 0.07

    default_list = [
        {
            "name": "Conservative Market",
            "description": "Slower price appreciation (-5 pp) and softer rental yield (-2 pp).",
            "appreciation_rate": max(0.04, base_app - 0.05),
            "rental_yield": max(0.035, base_rent - 0.02),
            "cpi_inflation_rate": cpi_inflation_rate,
            "egp_depreciation_rate": egp_depreciation_rate,
        },
        {
            "name": "Base Market Case",
            "description": "Expected district appreciation, rental absorption, and baseline macro FX/CPI.",
            "appreciation_rate": base_app,
            "rental_yield": base_rent,
            "cpi_inflation_rate": cpi_inflation_rate,
            "egp_depreciation_rate": egp_depreciation_rate,
        },
        {
            "name": "High-Growth Prime Case",
            "description": "Accelerated infrastructure catalysts (+6 pp appreciation, +2 pp rental yield).",
            "appreciation_rate": base_app + 0.06,
            "rental_yield": base_rent + 0.02,
            "cpi_inflation_rate": cpi_inflation_rate,
            "egp_depreciation_rate": egp_depreciation_rate,
        },
    ]
    if include_macro_stress:
        default_list.append(
            {
                "name": "FX & Inflation Stress",
                "description": "Macro shock (+6 pp CPI inflation and +7 pp EGP depreciation) testing real-asset hedge resilience.",
                "appreciation_rate": base_app + 0.02,
                "rental_yield": base_rent,
                "cpi_inflation_rate": cpi_inflation_rate + 0.06,
                "egp_depreciation_rate": egp_depreciation_rate + 0.07,
            }
        )

    scenarios_to_run = custom_scenarios or default_list

    results: list[ScenarioResult] = []
    for sc in scenarios_to_run:
        app_rate = float(sc.get("appreciation_rate", base_app))
        rent_rate = float(sc.get("rental_yield", base_rent))
        holding_years = int(sc.get("holding_period_years", sc.get("holding_years", baseline_roi.holding_period_years)))
        sc_cpi = float(sc.get("cpi_inflation_rate", cpi_inflation_rate))
        sc_fx = float(sc.get("egp_depreciation_rate", egp_depreciation_rate))

        outcome = estimate_roi(
            purchase_price=purchase_price,
            holding_period_years=holding_years,
            annual_appreciation_rate=app_rate,
            annual_rental_yield_rate=rent_rate,
            property_id=baseline_roi.property_id,
            cpi_inflation_rate=sc_cpi,
            egp_depreciation_rate=sc_fx,
            bank_cd_annual_rate=bank_cd_annual_rate,
            installment_schedule=installment_schedule,
            rental_start_year=rental_start_year,
        )

        delta_pct = round(outcome.total_roi_percentage - baseline_roi.total_roi_percentage, 2)

        results.append(
            ScenarioResult(
                scenario_name=sc["name"],
                description=sc["description"],
                parameters_changed={
                    "annual_appreciation_rate": f"{app_rate * 100:.1f}%",
                    "annual_rental_yield_rate": f"{rent_rate * 100:.1f}%",
                    "cpi_inflation_rate": f"{sc_cpi * 100:.1f}%",
                    "egp_depreciation_rate": f"{sc_fx * 100:.1f}%",
                    "holding_period_years": holding_years,
                },
                financial_outcome=outcome,
                comparison_to_base_delta_pct=delta_pct,
            )
        )

    return results
