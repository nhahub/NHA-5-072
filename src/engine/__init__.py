from src.engine.installments import (
    calculate_installment_schedule,
    schedule_from_payment_plan,
    compute_schedule_npv,
)
from src.engine.roi import estimate_roi, compute_annual_irr
from src.engine.scenarios import run_scenario_analysis
from src.engine.macro import get_macro_context, normalize_district_name
from src.engine.valuation import estimate_property_fair_value
from src.engine.advisor import compare_payment_strategies, generate_investment_advice
from src.engine.validators import (
    validate_installment_consistency,
    validate_roi_consistency,
    validate_valuation_consistency,
    validate_advisor_integrity,
)

__all__ = [
    "calculate_installment_schedule",
    "schedule_from_payment_plan",
    "compute_schedule_npv",
    "estimate_roi",
    "compute_annual_irr",
    "run_scenario_analysis",
    "get_macro_context",
    "normalize_district_name",
    "estimate_property_fair_value",
    "compare_payment_strategies",
    "generate_investment_advice",
    "validate_installment_consistency",
    "validate_roi_consistency",
    "validate_valuation_consistency",
    "validate_advisor_integrity",
]
