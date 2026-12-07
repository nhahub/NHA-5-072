from typing import Any
from pydantic import BaseModel, Field
from src.models.critique import CritiqueResult
from src.models.financial import (
    FinancialAdvisorResult,
    MacroContextSnapshot,
    PropertyValuationResult,
)
from src.models.report import FinalReport
from src.models.research import InvestmentGoal, RiskTolerance, UserPreferences


class ResearchRequest(BaseModel):
    query: str = Field(description="Natural-language investment, valuation, or property-search request")
    preferences: UserPreferences | None = None
    session_id: str | None = "default_session"


class ReviseReportRequest(BaseModel):
    section_edits: dict[str, str] = Field(description="Mapping of section_type -> edited markdown content")


class FeedbackRequest(BaseModel):
    rating: int = Field(default=5, ge=1, le=5, description="User rating 1-5")
    helpful: bool = Field(default=True, description="Whether recommendation/report was helpful")
    comment: str = Field(default="", description="Optional qualitative user feedback")
    category: str = Field(default="general", description="Feedback category")


class ResearchResponse(BaseModel):
    research_id: str
    status: str
    query_intent: str = "property_search"
    final_report: FinalReport | None = None
    critique: CritiqueResult | None = None
    valuation_results: list[PropertyValuationResult] = Field(default_factory=list)
    macro_context: MacroContextSnapshot | None = None
    advisory_result: FinancialAdvisorResult | None = None
    evidence_count: int = 0
    trajectory: list[dict[str, Any]] = Field(default_factory=list)
    user_feedback: list[dict[str, Any]] = Field(default_factory=list)


class PropertySearchRequest(BaseModel):
    location: str | None = None
    country: str | None = None
    property_type: str | None = None
    min_price: float | None = None
    max_price: float | None = None
    bedrooms: int | None = None
    finishing: str | None = None
    developer_name: str | None = None
    max_results: int = Field(default=32, ge=1, le=500)


class InstallmentRequest(BaseModel):
    total_price: float
    down_payment_pct: float = 10.0
    duration_years: float = 7.0
    frequency: str = "quarterly"
    interest_rate: float = 0.0
    property_id: str = "PROP_CALC"


class ROIRequest(BaseModel):
    purchase_price: float
    holding_period_years: int = 5
    annual_appreciation_rate: float = 0.12
    annual_rental_yield_rate: float | None = 0.07
    property_id: str = "PROP_CALC"
    location: str = "New Cairo"
    down_payment_pct: float | None = None
    duration_years: float | None = None
    frequency: str = "quarterly"


class ValuationRequest(BaseModel):
    location: str = "New Cairo"
    property_type: str = "apartment"
    area_sqm: float = Field(gt=0, default=160.0)
    bedrooms: int | None = 3
    finishing: str = "semi_finished"
    delivery_status: str = "2026"
    developer_name: str | None = None
    sub_location: str | None = None
    asking_price_egp: float | None = None


class AdvisorRequest(BaseModel):
    user_objective: str = "Optimize real estate investment allocation"
    location: str | None = None
    budget_max: float | None = None
    available_down_payment: float | None = None
    monthly_installment_capacity: float | None = None
    investment_goal: InvestmentGoal = "balanced"
    risk_tolerance: RiskTolerance = "moderate"
    holding_period_years: int = Field(default=5, ge=2, le=15)
