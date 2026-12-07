from pydantic import BaseModel, Field
from src.engine.advisor import generate_investment_advice
from src.models.evidence import EvidenceRecord
from src.models.property import PropertyListing
from src.models.research import InvestmentGoal, RiskTolerance, UserPreferences
from src.tools.base import BaseTool, ToolResult
from src.tools.property_search import PropertySearchParams, PropertySearchTool


class InvestmentAdvisorParams(BaseModel):
    user_objective: str = Field(default="Optimize risk-adjusted real estate investment", description="Investor goal")
    location: str | None = Field(default=None, description="Target location")
    budget_max: float | None = Field(default=None, gt=0, description="Maximum unit total price (EGP)")
    available_down_payment: float | None = Field(default=None, gt=0, description="Available upfront cash for down payment (EGP)")
    monthly_installment_capacity: float | None = Field(default=None, gt=0, description="Affordable monthly installment (EGP)")
    investment_goal: InvestmentGoal = Field(default="balanced")
    risk_tolerance: RiskTolerance = Field(default="moderate")
    holding_period_years: int = Field(default=5, ge=2, le=15)


class InvestmentAdvisorTool(BaseTool):
    name = "InvestmentAdvisorTool"
    description = (
        "Ranks investment opportunities across Front-Loaded Cash, Balanced Core, and Back-Loaded Leveraged payment "
        "strategies using macro inflation/FX, developer solvency, fair-value margin, IRR, and user affordability."
    )
    parameters_schema = InvestmentAdvisorParams

    def execute(self, params: InvestmentAdvisorParams) -> ToolResult:
        search_tool = PropertySearchTool()
        s_res = search_tool.execute(
            PropertySearchParams(
                location=params.location,
                max_price=params.budget_max,
                max_results=32 if not params.location else 8,
            )
        )
        raw_list = s_res.data or []
        if not params.location and len(raw_list) > 6:
            # Select diverse cross-district candidates within budget
            selected: list[dict] = []
            seen_locs: set[str] = set()
            for item in raw_list:
                if item["location"] not in seen_locs:
                    selected.append(item)
                    seen_locs.add(item["location"])
            for item in raw_list:
                if len(selected) >= 6:
                    break
                if item not in selected:
                    selected.append(item)
            raw_list = selected[:6]
        props = [PropertyListing(**d) for d in raw_list]
        prefs = UserPreferences(
            budget_max=params.budget_max,
            preferred_locations=[params.location] if params.location else [],
            available_down_payment=params.available_down_payment,
            monthly_installment_capacity=params.monthly_installment_capacity,
            investment_goal=params.investment_goal,
            risk_tolerance=params.risk_tolerance,
            holding_period_years=params.holding_period_years,
        )
        advice = generate_investment_advice(
            properties=props,
            preferences=prefs,
            user_objective=params.user_objective,
        )

        ev = EvidenceRecord(
            evidence_id="E-ADV-001",
            task_id="T_ADVISORY",
            source_type="financial_calculation",
            source_reference="FinancialAdvisorEngine.generate_investment_advice",
            retrieval_method="multi_strategy_scoring",
            content=f"{advice.primary_recommendation_summary} | {advice.macro_guidance}",
            confidence=0.90 if props else 0.65,
            metadata=advice.model_dump(),
        )

        return ToolResult(
            success=True,
            data=advice.model_dump(),
            evidence_records=[ev],
        )
