import math
from typing import Literal
from src.models.financial import InstallmentSchedule, ROIResult


def compute_annual_irr(cashflows: list[tuple[float, float]]) -> float:
    """
    Computes annualized Internal Rate of Return (IRR) via bisection for irregular timed cashflows.
    cashflows: list of (time_in_years, amount) where negative is outflow and positive is inflow.
    Returns annualized rate (e.g. 0.245 for 24.5%).
    """
    if not cashflows:
        return 0.0

    def npv_at(rate: float) -> float:
        total = 0.0
        for t, cf in cashflows:
            total += cf / math.pow(1.0 + rate, t)
        return total

    low, high = -0.80, 3.00
    f_low = npv_at(low)
    f_high = npv_at(high)
    if f_low * f_high > 0:
        return 0.0

    for _ in range(60):
        mid = 0.5 * (low + high)
        f_mid = npv_at(mid)
        if abs(f_mid) < 1e-4:
            return round(mid, 4)
        if (f_low < 0 and f_mid < 0) or (f_low > 0 and f_mid > 0):
            low = mid
            f_low = f_mid
        else:
            high = mid
    return round(0.5 * (low + high), 4)


def estimate_roi(
    purchase_price: float,
    holding_period_years: int = 5,
    annual_appreciation_rate: float = 0.12,
    annual_rental_yield_rate: float | None = 0.07,
    annual_operating_expense_rate: float = 0.015,
    property_id: str = "prop_calc",
    evidence_ids: list[str] | None = None,
    cpi_inflation_rate: float = 0.165,
    egp_depreciation_rate: float = 0.09,
    bank_cd_annual_rate: float = 0.235,
    installment_schedule: InstallmentSchedule | None = None,
    rental_start_year: int = 1,
) -> ROIResult:
    """
    Deterministically computes capital appreciation, rental yield, inflation-adjusted real ROI,
    USD-equivalent return, leveraged cash-flow IRR, and Bank CD opportunity-cost spread.
    """
    if purchase_price <= 0:
        raise ValueError("Purchase price must be positive.")
    if holding_period_years <= 0:
        raise ValueError("Holding period must be at least 1 year.")

    projected_exit_value = round(purchase_price * ((1.0 + annual_appreciation_rate) ** holding_period_years), 2)
    cumulative_capital_gain = round(projected_exit_value - purchase_price, 2)

    assumptions = [
        f"Annual capital appreciation estimated at {annual_appreciation_rate * 100:.1f}%.",
        f"Holding period set to {holding_period_years} years.",
        f"Macro CPI benchmark {cpi_inflation_rate * 100:.1f}%/yr; EGP/USD depreciation {egp_depreciation_rate * 100:.1f}%/yr; Bank CD benchmark {bank_cd_annual_rate * 100:.1f}%/yr.",
    ]

    cumulative_rental_income: float | None = None
    net_operating_expenses: float | None = None
    active_rental_years = max(0, holding_period_years - max(0, rental_start_year - 1))

    if annual_rental_yield_rate and annual_rental_yield_rate > 0:
        effective_yield = max(0.0, annual_rental_yield_rate - annual_operating_expense_rate)
        net_rent_annual = purchase_price * effective_yield
        cumulative_rental_income = round(net_rent_annual * active_rental_years, 2)
        net_operating_expenses = round((purchase_price * annual_operating_expense_rate) * active_rental_years, 2)
        total_return_amount = round(cumulative_capital_gain + cumulative_rental_income, 2)
        assumptions.append(f"Gross rental yield estimated at {annual_rental_yield_rate * 100:.1f}% (net active years: {active_rental_years}).")
        assumptions.append(f"Operating & vacancy expense allowance estimated at {annual_operating_expense_rate * 100:.1f}% annually.")
    else:
        total_return_amount = cumulative_capital_gain
        assumptions.append("Pure capital growth strategy; rental income not factored.")

    total_roi_percentage = round((total_return_amount / purchase_price) * 100.0, 2)

    # Real (inflation-adjusted) and USD-adjusted returns
    nominal_multiple = (purchase_price + total_return_amount) / purchase_price
    inflation_factor = (1.0 + cpi_inflation_rate) ** holding_period_years
    fx_factor = (1.0 + egp_depreciation_rate) ** holding_period_years
    real_exit_value_today = round(projected_exit_value / inflation_factor, 2)
    real_roi_pct = round(((nominal_multiple / inflation_factor) - 1.0) * 100.0, 2)
    usd_equiv_roi_pct = round(((nominal_multiple / fx_factor) - 1.0) * 100.0, 2)

    # Benchmark vs Risk-Free Bank CD (compound opportunity cost on capital)
    cd_roi_pct = round((((1.0 + bank_cd_annual_rate) ** holding_period_years) - 1.0) * 100.0, 2)

    # Leveraged Cashflow IRR & NPV
    cashflows: list[tuple[float, float]] = []
    npv_installments: float | None = None
    if installment_schedule is not None:
        npv_installments = installment_schedule.npv_present_value_egp
        cashflows.append((0.0, -installment_schedule.down_payment))
        remaining_balance_at_exit = 0.0
        for item in installment_schedule.schedule:
            t_yr = item.due_month / 12.0
            if t_yr <= holding_period_years:
                cashflows.append((t_yr, -item.amount))
            else:
                remaining_balance_at_exit += item.amount
        if annual_rental_yield_rate and annual_rental_yield_rate > 0:
            net_yr_rent = purchase_price * max(0.0, annual_rental_yield_rate - annual_operating_expense_rate)
            for y in range(max(1, rental_start_year), holding_period_years + 1):
                cashflows.append((float(y), net_yr_rent))
        cashflows.append((float(holding_period_years), projected_exit_value - remaining_balance_at_exit))
    else:
        cashflows.append((0.0, -purchase_price))
        if annual_rental_yield_rate and annual_rental_yield_rate > 0:
            net_yr_rent = purchase_price * max(0.0, annual_rental_yield_rate - annual_operating_expense_rate)
            for y in range(max(1, rental_start_year), holding_period_years + 1):
                cashflows.append((float(y), net_yr_rent))
        cashflows.append((float(holding_period_years), projected_exit_value))

    irr_annual_pct = round(compute_annual_irr(cashflows) * 100.0, 2)
    excess_vs_cd = round(irr_annual_pct - (bank_cd_annual_rate * 100.0), 2)
    # Annual EGP depreciation rate above which USD cash outperforms property nominal wealth
    fx_breakeven = round((math.pow(max(0.01, nominal_multiple), 1.0 / holding_period_years) - 1.0) * 100.0, 2)

    confidence: Literal["low", "medium", "high"] = "medium"
    if holding_period_years > 7:
        confidence = "low"
    elif holding_period_years <= 3 and annual_appreciation_rate <= 0.16:
        confidence = "high"

    return ROIResult(
        property_id=property_id,
        purchase_price=purchase_price,
        holding_period_years=holding_period_years,
        annual_appreciation_rate=annual_appreciation_rate,
        projected_exit_value=projected_exit_value,
        cumulative_capital_gain=cumulative_capital_gain,
        annual_rental_yield_rate=annual_rental_yield_rate,
        cumulative_rental_income=cumulative_rental_income,
        net_operating_expenses=net_operating_expenses,
        total_return_amount=total_return_amount,
        total_roi_percentage=total_roi_percentage,
        inflation_adjusted_real_roi_pct=real_roi_pct,
        real_exit_value_today_egp=real_exit_value_today,
        usd_equivalent_return_pct=usd_equiv_roi_pct,
        leveraged_irr_annual_pct=irr_annual_pct,
        npv_of_installments_egp=npv_installments,
        bank_cd_benchmark_roi_pct=cd_roi_pct,
        excess_return_vs_cd_pct=excess_vs_cd,
        fx_breakeven_depreciation_pct=fx_breakeven,
        assumptions=assumptions,
        confidence_level=confidence,
        evidence_ids=evidence_ids or [],
    )
