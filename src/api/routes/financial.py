from fastapi import APIRouter, Query
from src.api.schemas import AdvisorRequest, InstallmentRequest, ROIRequest, ValuationRequest
from src.engine.installments import calculate_installment_schedule
from src.engine.macro import get_macro_context
from src.engine.roi import estimate_roi
from src.engine.scenarios import run_scenario_analysis
from src.engine.valuation import compute_valuation_loocv
from src.tools.installment_calc import InstallmentCalcParams, InstallmentCalcTool
from src.tools.investment_advisor import InvestmentAdvisorParams, InvestmentAdvisorTool
from src.tools.macro_context import MacroContextParams, MacroContextTool
from src.tools.property_valuation import PropertyValuationParams, PropertyValuationTool
from src.tools.roi_estimator import ROIEstimatorParams, ROIEstimatorTool
from src.tools.scenario_analyzer import ScenarioAnalyzerParams, ScenarioAnalyzerTool

router = APIRouter(prefix="/financial", tags=["Financial"])

inst_tool = InstallmentCalcTool()
roi_tool = ROIEstimatorTool()
scenario_tool = ScenarioAnalyzerTool()
valuation_tool = PropertyValuationTool()
macro_tool = MacroContextTool()
advisor_tool = InvestmentAdvisorTool()


@router.post("/installments")
def calculate_installments(req: InstallmentRequest) -> dict:
    params = InstallmentCalcParams(
        total_price=req.total_price,
        down_payment_pct=req.down_payment_pct,
        duration_years=req.duration_years,
        frequency=req.frequency,  # type: ignore[arg-type]
        interest_rate=req.interest_rate,
        property_id=req.property_id,
    )
    return inst_tool.execute(params).data


@router.post("/roi")
def estimate_property_roi(req: ROIRequest) -> dict:
    macro = get_macro_context(req.location)
    disc = 0.06 if macro.country == "SA" else 0.20
    sched = None
    if req.down_payment_pct is not None and req.duration_years is not None:
        sched = calculate_installment_schedule(
            total_price=req.purchase_price,
            down_payment_pct=req.down_payment_pct,
            duration_years=req.duration_years,
            installment_frequency=req.frequency,  # type: ignore[arg-type]
            property_id=req.property_id,
            annual_discount_rate=disc,
        )
    res = estimate_roi(
        purchase_price=req.purchase_price,
        holding_period_years=req.holding_period_years,
        annual_appreciation_rate=req.annual_appreciation_rate,
        annual_rental_yield_rate=req.annual_rental_yield_rate,
        property_id=req.property_id,
        cpi_inflation_rate=macro.cpi_inflation_pct / 100.0,
        egp_depreciation_rate=macro.expected_egp_depreciation_pct / 100.0,
        bank_cd_annual_rate=macro.bank_cd_benchmark_pct / 100.0,
        installment_schedule=sched,
    )
    return res.model_dump()


@router.post("/scenarios")
def analyze_scenarios(req: ROIRequest) -> list[dict]:
    macro = get_macro_context(req.location)
    disc = 0.06 if macro.country == "SA" else 0.20
    sched = None
    if req.down_payment_pct is not None and req.duration_years is not None:
        sched = calculate_installment_schedule(
            total_price=req.purchase_price,
            down_payment_pct=req.down_payment_pct,
            duration_years=req.duration_years,
            installment_frequency=req.frequency,  # type: ignore[arg-type]
            property_id=req.property_id,
            annual_discount_rate=disc,
        )
    base_roi = estimate_roi(
        purchase_price=req.purchase_price,
        holding_period_years=req.holding_period_years,
        annual_appreciation_rate=req.annual_appreciation_rate,
        annual_rental_yield_rate=req.annual_rental_yield_rate,
        property_id=req.property_id,
        cpi_inflation_rate=macro.cpi_inflation_pct / 100.0,
        egp_depreciation_rate=macro.expected_egp_depreciation_pct / 100.0,
        bank_cd_annual_rate=macro.bank_cd_benchmark_pct / 100.0,
        installment_schedule=sched,
    )
    scenarios = run_scenario_analysis(
        purchase_price=req.purchase_price,
        baseline_roi=base_roi,
        cpi_inflation_rate=macro.cpi_inflation_pct / 100.0,
        egp_depreciation_rate=macro.expected_egp_depreciation_pct / 100.0,
        bank_cd_annual_rate=macro.bank_cd_benchmark_pct / 100.0,
        installment_schedule=sched,
        include_macro_stress=True,
    )
    return [sc.model_dump() for sc in scenarios]


@router.get("/valuation/diagnostics")
def get_valuation_diagnostics(country: str = Query(default="EG")) -> dict:
    """Returns Leave-One-Out Cross-Validation metrics and hybrid Ridge+Comps metadata."""
    return {
        "model_method": "hybrid_ridge_hedonic_comps",
        "country": country,
        "ridge_alpha": 2.0,
        "features": [
            "district_one_hot",
            "property_type_group",
            "log_area_sqm",
            "finishing_tier",
            "delivery_horizon",
            "developer_solvency_tier",
            "amenity_count",
            "payment_plan_duration",
        ],
        "loocv": compute_valuation_loocv(country=country),
    }


@router.post("/valuation")
def evaluate_property_price(req: ValuationRequest) -> dict:
    params = PropertyValuationParams(
        location=req.location,
        property_type=req.property_type,
        area_sqm=req.area_sqm,
        bedrooms=req.bedrooms,
        finishing=req.finishing,
        delivery_status=req.delivery_status,
        developer_name=req.developer_name,
        sub_location=req.sub_location,
        asking_price_egp=req.asking_price_egp,
    )
    return valuation_tool.execute(params).data


@router.get("/macro")
def get_macro_snapshot(location: str = Query(default="New Cairo")) -> dict:
    return macro_tool.execute(MacroContextParams(location=location)).data


@router.post("/advisor")
def run_investment_advisor(req: AdvisorRequest) -> dict:
    params = InvestmentAdvisorParams(
        user_objective=req.user_objective,
        location=req.location,
        budget_max=req.budget_max,
        available_down_payment=req.available_down_payment,
        monthly_installment_capacity=req.monthly_installment_capacity,
        investment_goal=req.investment_goal,
        risk_tolerance=req.risk_tolerance,
        holding_period_years=req.holding_period_years,
    )
    return advisor_tool.execute(params).data
