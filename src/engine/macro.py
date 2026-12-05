import json
from functools import lru_cache
from pathlib import Path
from typing import Any
from config.settings import settings
from src.models.financial import MacroContextSnapshot

LOCATION_ALIASES: dict[str, str] = {
    "new cairo": "New Cairo",
    "fifth settlement": "New Cairo",
    "golden square": "New Cairo",
    "madinaty": "New Cairo",
    "katameya": "New Cairo",
    "sheikh zayed": "Sheikh Zayed",
    "new zayed": "Sheikh Zayed",
    "zayed": "Sheikh Zayed",
    "6th of october": "6th of October",
    "october": "6th of October",
    "new administrative capital": "New Administrative Capital",
    "new capital": "New Administrative Capital",
    "nac": "New Administrative Capital",
    "mostakbal city": "Mostakbal City",
    "mostakbal": "Mostakbal City",
    "north coast": "North Coast",
    "ras el hekma": "North Coast",
    "ras el hikma": "North Coast",
    "sidi abdel rahman": "North Coast",
    "sidi heneish": "North Coast",
    "capital gardens": "Capital Gardens / East Cairo",
}


def normalize_district_name(location: str | None) -> str:
    """Maps sub-districts and colloquial aliases to standardized macro district keys."""
    if not location:
        return "New Cairo"
    low = location.strip().lower()
    for alias, canonical in LOCATION_ALIASES.items():
        if alias in low:
            return canonical
    return "New Cairo"


@lru_cache(maxsize=4)
def load_macro_data(filepath_str: str | None = None) -> dict[str, Any]:
    path = Path(filepath_str) if filepath_str else (settings.RAW_DATA_DIR / "macro_indicators.json")
    if path.exists():
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {
        "as_of_date": "2026-Q1",
        "macro_indicators": {
            "egp_per_usd": 50.5,
            "expected_annual_egp_depreciation_vs_usd": 0.09,
            "cbe_overnight_deposit_rate": 0.2525,
            "bank_cd_benchmark_annual_yield": 0.235,
            "headline_cpi_inflation_annual": 0.165,
            "construction_cost_inflation_annual": 0.185,
            "implied_developer_financing_discount_rate": 0.20,
            "resale_cash_discount_typical_pct": 0.22,
        },
        "district_benchmarks": {},
    }


def get_macro_context(location: str | None = None, filepath: Path | None = None) -> MacroContextSnapshot:
    """Returns a grounded macroeconomic and district market benchmark snapshot."""
    data = load_macro_data(str(filepath) if filepath else None)
    macro = data.get("macro_indicators", {})
    benchmarks = data.get("district_benchmarks", {})

    canonical_district = normalize_district_name(location)
    d_info = benchmarks.get(canonical_district) or benchmarks.get("New Cairo") or {
        "median_price_per_sqm_egp": 75000.0,
        "annual_nominal_appreciation": 0.15,
        "default_gross_rental_yield": 0.075,
        "liquidity_score": 0.85,
        "macro_drivers": ["Sustained residential inflation-hedge demand."],
        "evidence_id": "E-MACRO-DEFAULT",
    }

    cpi_pct = round(float(macro.get("headline_cpi_inflation_annual", 0.165)) * 100.0, 2)
    app_pct = round(float(d_info.get("annual_nominal_appreciation", 0.15)) * 100.0, 2)
    rent_pct = round(float(d_info.get("default_gross_rental_yield", 0.075)) * 100.0, 2)
    real_spread = round((app_pct + rent_pct - 1.5) - cpi_pct, 2)

    return MacroContextSnapshot(
        as_of_date=data.get("as_of_date", "2026-Q1"),
        egp_per_usd=float(macro.get("egp_per_usd", 50.5)),
        expected_egp_depreciation_pct=round(float(macro.get("expected_annual_egp_depreciation_vs_usd", 0.09)) * 100.0, 2),
        cbe_deposit_rate_pct=round(float(macro.get("cbe_overnight_deposit_rate", 0.2525)) * 100.0, 2),
        bank_cd_benchmark_pct=round(float(macro.get("bank_cd_benchmark_annual_yield", 0.235)) * 100.0, 2),
        cpi_inflation_pct=cpi_pct,
        construction_inflation_pct=round(float(macro.get("construction_cost_inflation_annual", 0.185)) * 100.0, 2),
        district=canonical_district,
        district_median_price_per_sqm=float(d_info.get("median_price_per_sqm_egp", 75000.0)),
        district_nominal_appreciation_pct=app_pct,
        district_rental_yield_pct=rent_pct,
        district_liquidity_score=float(d_info.get("liquidity_score", 0.85)),
        macro_drivers=list(d_info.get("macro_drivers", [])),
        real_hedge_spread_pct=real_spread,
        evidence_ids=["E-MACRO-NAT", str(d_info.get("evidence_id", "E-MACRO-DIST"))],
    )
