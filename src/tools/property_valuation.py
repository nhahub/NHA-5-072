from pydantic import BaseModel, Field
from src.engine.valuation import estimate_property_fair_value
from src.models.evidence import EvidenceRecord
from src.tools.base import BaseTool, ToolResult


class PropertyValuationParams(BaseModel):
    location: str = Field(description="District or city name, e.g. 'New Cairo', 'Sheikh Zayed'")
    property_type: str = Field(default="apartment", description="apartment, villa, townhouse, duplex, chalet, studio")
    area_sqm: float = Field(gt=0, default=150.0, description="Built-up area in square meters")
    bedrooms: int | None = Field(default=None, ge=0, description="Number of bedrooms")
    finishing: str = Field(default="semi_finished", description="finished, semi_finished, or core_and_shell")
    delivery_status: str = Field(default="2026", description="Ready to Move or expected year like 2026")
    developer_name: str | None = Field(default=None, description="Optional developer name for tier adjustment")
    sub_location: str | None = Field(default=None, description="Optional sub-district e.g. Golden Square")
    asking_price_egp: float | None = Field(default=None, gt=0, description="Optional asking price to evaluate deal fairness")


class PropertyValuationTool(BaseTool):
    name = "PropertyValuationTool"
    description = (
        "Predicts fair market price and evaluates whether an asking price is undervalued, fair, or overpriced "
        "using hedonic comparable-sales normalization across location, area, finishing, delivery, and developer tier."
    )
    parameters_schema = PropertyValuationParams

    def execute(self, params: PropertyValuationParams) -> ToolResult:
        val = estimate_property_fair_value(
            location=params.location,
            property_type=params.property_type,
            area_sqm=params.area_sqm,
            bedrooms=params.bedrooms,
            finishing=params.finishing,
            delivery_status=params.delivery_status,
            developer_name=params.developer_name,
            sub_location=params.sub_location,
            asking_price_egp=params.asking_price_egp,
        )

        ev = EvidenceRecord(
            evidence_id="E-CALC-VAL-001",
            task_id="T_VALUATION",
            source_type="financial_calculation",
            source_reference="ValuationEngine.estimate_property_fair_value",
            retrieval_method="hedonic_comparable_sales",
            content=val.explanation,
            confidence=val.confidence_score,
            metadata=val.model_dump(),
        )

        return ToolResult(
            success=True,
            data=val.model_dump(),
            evidence_records=[ev],
        )
