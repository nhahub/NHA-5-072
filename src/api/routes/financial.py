from fastapi import APIRouter, Query
from src.api.schemas import AdvisorRequest, InstallmentRequest, ROIRequest, ValuationRequest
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
    params = ROIEstimatorParams(
        purchase_price=req.purchase_price,
        holding_period_years=req.holding_period_years,
        annual_appreciation_rate=req.annual_appreciation_rate,
        annual_rental_yield_rate=req.annual_rental_yield_rate,
        property_id=req.property_id,
    )
    return roi_tool.execute(params).data


@router.post("/scenarios")
def analyze_scenarios(req: ROIRequest) -> list[dict]:
    params = ScenarioAnalyzerParams(
        purchase_price=req.purchase_price,
        base_appreciation_rate=req.annual_appreciation_rate,
        base_rental_yield=req.annual_rental_yield_rate or 0.07,
        holding_period_years=req.holding_period_years,
        property_id=req.property_id,
    )
    return scenario_tool.execute(params).data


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
