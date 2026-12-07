import json
from pathlib import Path
from pydantic import BaseModel, Field
from src.engine.macro import LOCATION_ALIASES, infer_country_from_location
from src.tools.base import BaseTool, ToolResult
from src.models.property import PropertyListing
from src.models.evidence import EvidenceRecord
from config.settings import settings


class PropertySearchParams(BaseModel):
    location: str | None = Field(default=None, description="Location/city filter, e.g. 'New Cairo', 'Riyadh'")
    country: str | None = Field(default=None, description="Country code filter: 'EG' (Egypt) or 'SA' (Saudi Arabia)")
    sub_location: str | None = Field(default=None, description="Sub-district, e.g. 'Golden Square', 'Al Narjis'")
    property_type: str | None = Field(default=None, description="Type: apartment, villa, townhouse, duplex, chalet, studio")
    min_price: float | None = Field(default=None, description="Minimum price in EGP")
    max_price: float | None = Field(default=None, description="Maximum price in EGP")
    min_area_sqm: float | None = Field(default=None, description="Minimum area in sqm")
    bedrooms: int | None = Field(default=None, description="Number of bedrooms")
    finishing: str | None = Field(default=None, description="finished, semi_finished, core_and_shell")
    developer_name: str | None = Field(default=None, description="Developer name")
    max_results: int = Field(default=5, description="Maximum number of results to return")


class PropertySearchTool(BaseTool):
    name = "PropertySearchTool"
    description = "Searches verified real-estate property listings using specific query filters."
    parameters_schema = PropertySearchParams

    def __init__(self, data_path: Path | None = None) -> None:
        self.data_path = data_path or (settings.RAW_DATA_DIR / "properties.json")
        self._cache: list[PropertyListing] | None = None

    def _load_data(self) -> list[PropertyListing]:
        if self._cache is not None:
            return self._cache
        if not self.data_path.exists():
            return []
        with open(self.data_path, "r", encoding="utf-8") as f:
            raw = json.load(f)
            self._cache = [PropertyListing(**item) for item in raw]
            return self._cache

    @staticmethod
    def _matches_location(query_loc: str, prop: PropertyListing) -> bool:
        q = query_loc.strip().lower()
        haystack = f"{prop.location} {prop.sub_location or ''}".lower()
        if q in haystack:
            return True
        canonical = LOCATION_ALIASES.get(q)
        if canonical and canonical.lower() in prop.location.lower():
            return True
        return False

    def execute(self, params: PropertySearchParams) -> ToolResult:
        listings = self._load_data()
        results: list[PropertyListing] = []

        target_country: str | None = params.country.upper() if params.country and params.country.upper() in ("EG", "SA") else None
        if not target_country and params.location:
            if infer_country_from_location(params.location) == "SA":
                target_country = "SA"
        elif not target_country and (params.min_price is not None or params.max_price is not None):
            target_country = "EG"

        for p in listings:
            if target_country and p.country != target_country:
                continue
            if params.location and not self._matches_location(params.location, p):
                continue
            if params.sub_location and (not p.sub_location or params.sub_location.lower() not in p.sub_location.lower()):
                continue
            if params.property_type and params.property_type.lower() != p.property_type.lower():
                continue
            if params.min_price is not None and p.price < params.min_price:
                continue
            if params.max_price is not None and p.price > params.max_price:
                continue
            if params.min_area_sqm is not None and p.area_sqm < params.min_area_sqm:
                continue
            if params.bedrooms is not None and (p.bedrooms is None or p.bedrooms < params.bedrooms):
                continue
            if params.finishing and p.finishing != params.finishing.lower():
                continue
            if params.developer_name and params.developer_name.lower() not in p.developer_name.lower():
                continue
            results.append(p)
            if len(results) >= params.max_results:
                break

        evidence: list[EvidenceRecord] = []
        for r in results:
            content_desc = (
                f"Property {r.property_id} ({r.country}): {r.project_name} by {r.developer_name} located in {r.location} "
                f"({r.sub_location or 'N/A'}). Type: {r.property_type}, Area: {r.area_sqm} sqm, "
                f"Bedrooms: {r.bedrooms}, Finishing: {r.finishing or 'N/A'}, Price: {r.price:,.0f} {r.currency} "
                f"({r.price_per_sqm:,.0f} {r.currency}/sqm). Delivery: {r.delivery_date or 'TBD'}."
            )
            evidence.append(
                EvidenceRecord(
                    evidence_id=f"E-PROP-{r.property_id}",
                    task_id="T_PROP_SEARCH",
                    source_type="property_tool",
                    source_reference=f"properties.json#{r.property_id}",
                    retrieval_method="metadata_filter",
                    content=content_desc,
                    metadata={"property_id": r.property_id, "price": r.price, "location": r.location},
                )
            )

        return ToolResult(
            success=True,
            data=[r.model_dump() for r in results],
            evidence_records=evidence,
        )
