from typing import Literal
from pydantic import BaseModel, Field


class InstallmentItem(BaseModel):
    """A scheduled installment event."""
    period_number: int
    due_month: int
    amount: float
    cumulative_paid: float
    remaining_balance: float


class InstallmentSchedule(BaseModel):
    """Complete installment schedule breakdown."""
    property_id: str
    plan_name: str
    total_price: float
    down_payment: float
    installment_amount: float
    installment_frequency: str
    number_of_installments: int
    duration_years: float
    schedule: list[InstallmentItem] = Field(default_factory=list)
    total_paid: float
    effective_annual_rate: float | None = 0.0
    npv_present_value_egp: float | None = None


class ROIResult(BaseModel):
    """Estimated return on investment and macro-adjusted projections."""
    property_id: str
    purchase_price: float
    holding_period_years: int
    annual_appreciation_rate: float
    projected_exit_value: float
    cumulative_capital_gain: float
    annual_rental_yield_rate: float | None = None
    cumulative_rental_income: float | None = None
    net_operating_expenses: float | None = None
    total_return_amount: float
    total_roi_percentage: float
    inflation_adjusted_real_roi_pct: float | None = None
    real_exit_value_today_egp: float | None = None
    usd_equivalent_return_pct: float | None = None
    leveraged_irr_annual_pct: float | None = None
    npv_of_installments_egp: float | None = None
    bank_cd_benchmark_roi_pct: float | None = None
    excess_return_vs_cd_pct: float | None = None
    fx_breakeven_depreciation_pct: float | None = None
    assumptions: list[str] = Field(default_factory=list)
    confidence_level: Literal["low", "medium", "high"] = "medium"
    evidence_ids: list[str] = Field(default_factory=list)


class ScenarioResult(BaseModel):
    """Outcome for a specific investment scenario."""
    scenario_name: str
    description: str
    parameters_changed: dict[str, float | str]
    financial_outcome: ROIResult
    comparison_to_base_delta_pct: float


class ComparableMatch(BaseModel):
    """Comparable property unit used in hedonic valuation."""
    property_id: str
    project_name: str
    developer_name: str
    location: str
    property_type: str
    area_sqm: float
    finishing: str | None = None
    price: float
    price_per_sqm: float
    similarity_score: float
    adjusted_price_per_sqm: float


class PropertyValuationResult(BaseModel):
    """Deterministic comparable-sales & hedonic property valuation result."""
    location: str
    sub_location: str | None = None
    country: str = "EG"
    currency: str = "EGP"
    property_type: str
    area_sqm: float
    bedrooms: int | None = None
    finishing: str = "semi_finished"
    delivery_status: str = "2026"
    predicted_fair_price_egp: float
    predicted_price_per_sqm: float
    valuation_low_egp: float
    valuation_high_egp: float
    npv_cash_equivalent_egp: float
    confidence_score: float = Field(ge=0.0, le=1.0)
    asking_price_egp: float | None = None
    over_under_pct: float | None = None
    deal_verdict: Literal["undervalued", "fair_value", "overpriced", "valuation_only"] = "valuation_only"
    adjustment_factors: dict[str, float] = Field(default_factory=dict)
    feature_contributions: dict[str, float] = Field(default_factory=dict)
    model_method: str = "hybrid_ridge_hedonic_comps"
    ridge_prediction_egp: float | None = None
    comps_prediction_egp: float | None = None
    loocv_mape_pct: float | None = None
    comparables: list[ComparableMatch] = Field(default_factory=list)
    explanation: str = ""
    evidence_ids: list[str] = Field(default_factory=list)


class MacroContextSnapshot(BaseModel):
    """Verified macroeconomic and district market intelligence snapshot."""
    as_of_date: str
    country: str = "EG"
    currency: str = "EGP"
    fx_per_usd: float = 50.5
    egp_per_usd: float
    expected_egp_depreciation_pct: float
    cbe_deposit_rate_pct: float
    bank_cd_benchmark_pct: float
    cpi_inflation_pct: float
    construction_inflation_pct: float
    district: str
    district_median_price_per_sqm: float
    district_nominal_appreciation_pct: float
    district_rental_yield_pct: float
    district_liquidity_score: float
    macro_drivers: list[str] = Field(default_factory=list)
    real_hedge_spread_pct: float
    evidence_ids: list[str] = Field(default_factory=list)


class StrategyEvaluation(BaseModel):
    """Deterministic comparison of a payment/leverage archetype."""
    strategy_name: str
    archetype: Literal["front_loaded_cash", "balanced_core", "back_loaded_leveraged"]
    currency: str = "EGP"
    down_payment_pct: float
    down_payment_egp: float
    duration_years: float
    effective_price_egp: float
    cash_discount_pct: float
    periodic_installment_egp: float
    installment_frequency: str
    monthly_equivalent_egp: float
    npv_cost_egp: float
    leveraged_irr_pct: float
    nominal_roi_pct: float
    real_inflation_adjusted_roi_pct: float
    excess_vs_bank_cd_pct: float
    affordability_status: Literal["affordable", "stretched", "exceeds_capacity"] = "affordable"
    suitability_score: float = Field(ge=0.0, le=100.0)
    total_closing_cash_egp: float | None = None
    horizon_projections: list[dict[str, float]] = Field(default_factory=list)
    rationale: str


class AdvisorOption(BaseModel):
    """Ranked property + payment strategy investment recommendation."""
    rank: int
    property_id: str
    project_name: str
    developer_name: str
    location: str
    country: str = "EG"
    currency: str = "EGP"
    price_egp: float
    price_usd: float | None = None
    fair_value_egp: float
    fair_value_gap_pct: float
    developer_rating: str
    recommended_strategy: StrategyEvaluation
    alternative_strategies: list[StrategyEvaluation] = Field(default_factory=list)
    composite_score: float = Field(ge=0.0, le=100.0)
    usd_preserved_return_pct: float | None = None
    effective_cash_closing_egp: float | None = None
    yearly_projection: list[dict[str, float]] = Field(default_factory=list)
    pros: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)


class FinancialAdvisorResult(BaseModel):
    """Comprehensive personalized investment advisory output."""
    user_objective: str
    macro_snapshot: MacroContextSnapshot
    recommended_options: list[AdvisorOption] = Field(default_factory=list)
    primary_recommendation_summary: str
    macro_guidance: str
    risk_mitigation_checklist: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)


class FinancialAnalysis(BaseModel):
    """Aggregated financial results for a property."""
    property_id: str
    selected_payment_plan: InstallmentSchedule
    baseline_roi: ROIResult
    scenarios: list[ScenarioResult] = Field(default_factory=list)
    valuation: PropertyValuationResult | None = None
    strategy_comparisons: list[StrategyEvaluation] = Field(default_factory=list)
    summary_notes: str | None = None
