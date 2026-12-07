from pydantic import BaseModel, Field
from src.engine.macro import get_macro_context
from src.models.evidence import EvidenceRecord
from src.tools.base import BaseTool, ToolResult


class MacroContextParams(BaseModel):
    location: str | None = Field(default="New Cairo", description="Target city or district for macro & yield benchmarks")


class MacroContextTool(BaseTool):
    name = "MacroContextTool"
    description = (
        "Retrieves verified Egyptian macroeconomic indicators (EGP/USD, CBE policy & Bank CD yields, "
        "CPI & construction inflation) alongside district appreciation and rental yield benchmarks."
    )
    parameters_schema = MacroContextParams

    def execute(self, params: MacroContextParams) -> ToolResult:
        snap = get_macro_context(params.location)

        content = (
            f"Macro Snapshot ({snap.as_of_date} · {snap.country}) for {snap.district}: "
            f"FX ~{snap.fx_per_usd:.2f} {snap.currency}/USD (est. {snap.expected_egp_depreciation_pct:.1f}%/yr depreciation), "
            f"Policy rate {snap.cbe_deposit_rate_pct:.2f}%, Bank CD/Deposit benchmark {snap.bank_cd_benchmark_pct:.1f}%, "
            f"Headline CPI {snap.cpi_inflation_pct:.1f}%. District median {snap.district_median_price_per_sqm:,.0f} {snap.currency}/sqm, "
            f"nominal appreciation {snap.district_nominal_appreciation_pct:.1f}%/yr, rental yield {snap.district_rental_yield_pct:.1f}%."
        )

        ev = EvidenceRecord(
            evidence_id="E-MACRO-001",
            task_id="T_MACRO",
            source_type="rag_retrieval",
            source_reference=f"macro_indicators.json#{snap.district}",
            retrieval_method="macro_benchmark_lookup",
            content=content,
            confidence=0.92,
            metadata=snap.model_dump(),
        )

        return ToolResult(
            success=True,
            data=snap.model_dump(),
            evidence_records=[ev],
        )
