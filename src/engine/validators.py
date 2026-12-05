import math
from typing import Any
from src.models.financial import InstallmentSchedule, PropertyValuationResult, ROIResult


def validate_installment_consistency(schedule: InstallmentSchedule, tolerance: float = 1.0) -> tuple[bool, str]:
    """
    Validates arithmetic consistency between down payment, installments, and total contracted price.
    """
    calculated_sum = schedule.down_payment + sum(item.amount for item in schedule.schedule)
    difference = abs(calculated_sum - schedule.total_paid)

    if difference > tolerance:
        return False, f"Installment sum ({calculated_sum:.2f}) does not match total paid ({schedule.total_paid:.2f}), diff: {difference:.2f}"

    if schedule.total_paid <= 0:
        return False, "Total paid must be positive."

    if schedule.npv_present_value_egp is not None and schedule.npv_present_value_egp > schedule.total_paid + tolerance:
        return False, f"NPV ({schedule.npv_present_value_egp:.2f}) cannot exceed nominal total paid ({schedule.total_paid:.2f}) under positive discount rate."

    return True, "Installment schedule is numerically valid."


def validate_roi_consistency(roi: ROIResult) -> tuple[bool, str]:
    """
    Validates arithmetic bounds and consistency of ROI calculations.
    """
    if roi.purchase_price <= 0:
        return False, "Purchase price must be positive."

    expected_gain = roi.projected_exit_value - roi.purchase_price
    if abs(expected_gain - roi.cumulative_capital_gain) > 1.0:
        return False, f"Capital gain discrepancy: projected - purchase ({expected_gain:.2f}) != recorded ({roi.cumulative_capital_gain:.2f})"

    expected_roi_pct = (roi.total_return_amount / roi.purchase_price) * 100.0
    if abs(expected_roi_pct - roi.total_roi_percentage) > 0.15:
        return False, f"ROI percentage discrepancy: expected {expected_roi_pct:.2f}% vs recorded {roi.total_roi_percentage:.2f}%"

    if roi.inflation_adjusted_real_roi_pct is not None and roi.inflation_adjusted_real_roi_pct > roi.total_roi_percentage + 0.1:
        return False, "Real inflation-adjusted ROI cannot exceed nominal ROI under positive inflation."

    return True, "ROI calculation is numerically consistent."


def validate_valuation_consistency(val: PropertyValuationResult) -> tuple[bool, str]:
    """Validates internal consistency of hedonic property valuation intervals and verdict."""
    if val.predicted_fair_price_egp <= 0 or val.predicted_price_per_sqm <= 0:
        return False, "Predicted fair price and price/sqm must be positive."
    if not (val.valuation_low_egp <= val.predicted_fair_price_egp <= val.valuation_high_egp):
        return False, "Predicted fair price falls outside [valuation_low, valuation_high]."
    expected_price = val.predicted_price_per_sqm * val.area_sqm
    if abs(expected_price - val.predicted_fair_price_egp) / val.predicted_fair_price_egp > 0.01:
        return False, "Predicted price inconsistent with price_per_sqm * area_sqm."
    return True, "Valuation bounds and per-sqm arithmetic are valid."


def validate_advisor_integrity(advisor_data: dict[str, Any]) -> tuple[bool, str]:
    """Checks ranking monotonicity and numerical sanity of Financial Advisor outputs."""
    options = advisor_data.get("recommended_options", [])
    if not options:
        return True, "No ranked options to validate."
    scores = [o.get("composite_score", 0.0) for o in options]
    if scores != sorted(scores, reverse=True):
        return False, "Recommended options are not monotonically sorted by composite_score."
    return True, "Financial advisor options are ranked and consistent."
