import json
from functools import lru_cache
from pathlib import Path
from typing import Any
from config.settings import settings
from src.models.financial import MacroContextSnapshot

LOCATION_ALIASES: dict[str, str] = {
    # Egypt
    "new cairo": "New Cairo",
    "fifth settlement": "New Cairo",
    "golden square": "New Cairo",
    "madinaty": "New Cairo",
    "katameya": "New Cairo",
    "maadi": "New Cairo",
    "nasr city": "New Cairo",
    "التجمع": "New Cairo",
    "القاهرة الجديدة": "New Cairo",
    "مدينتي": "New Cairo",
    "sheikh zayed": "Sheikh Zayed",
    "new zayed": "Sheikh Zayed",
    "zayed": "Sheikh Zayed",
    "الشيخ زايد": "Sheikh Zayed",
    "6th of october": "6th of October",
    "october": "6th of October",
    "6 october": "6th of October",
    "أكتوبر": "6th of October",
    "new administrative capital": "New Administrative Capital",
    "new capital": "New Administrative Capital",
    "nac": "New Administrative Capital",
    "العاصمة الادارية": "New Administrative Capital",
    "العاصمة الإدارية": "New Administrative Capital",
    "mostakbal city": "Mostakbal City",
    "mostakbal": "Mostakbal City",
    "المستقبل": "Mostakbal City",
    "north coast": "North Coast",
    "ras el hekma": "North Coast",
    "ras el hikma": "North Coast",
    "sidi abdel rahman": "North Coast",
    "sidi heneish": "North Coast",
    "الساحل": "North Coast",
    "رأس الحكمة": "North Coast",
    "capital gardens": "Capital Gardens / East Cairo",
    # Saudi Arabia
    "riyadh": "Riyadh",
    "الرياض": "Riyadh",
    "al narjis": "Riyadh",
    "النرجس": "Riyadh",
    "al malqa": "Riyadh",
    "الملقا": "Riyadh",
    "hittin": "Riyadh",
    "حطين": "Riyadh",
    "al yasmin": "Riyadh",
    "الياسمين": "Riyadh",
    "saudi": "Riyadh",
    "ksa": "Riyadh",
    "السعودية": "Riyadh",
    "السعوديه": "Riyadh",
    "jeddah": "Jeddah",
    "جدة": "Jeddah",
    "جده": "Jeddah",
    "obhur": "Jeddah",
    "أبحر": "Jeddah",
    "al khobar": "Al Khobar",
    "khobar": "Al Khobar",
    "الخبر": "Al Khobar",
    "dammam": "Dammam",
    "الدمام": "Dammam",
    "dhahran": "Al Khobar",
    "الظهران": "Al Khobar",
    "diriyah": "Diriyah",
    "الدرعية": "Diriyah",
    "roshn": "Riyadh",
}

SAUDI_DISTRICTS: set[str] = {"Riyadh", "Jeddah", "Al Khobar", "Dammam", "Diriyah"}


def infer_country_from_location(location: str | None) -> str:
    """Infers canonical country code ('EG' or 'SA') from district or alias."""
    if not location:
        return "EG"
    canon = normalize_district_name(location)
    if canon in SAUDI_DISTRICTS:
        return "SA"
    low = location.lower()
    if any(k in low for k in ("saudi", "ksa", "riyadh", "jeddah", "khobar", "dammam", "diriyah", "السعودي", "الرياض", "جدة", "جده", "الدمام", "الخبر")):
        return "SA"
    return "EG"


def normalize_district_name(location: str | None) -> str:
    """Maps sub-districts and colloquial Arabic/English aliases to standardized macro district keys."""
    if not location:
        return "New Cairo"
    low = location.strip().lower()
    for alias, canonical in LOCATION_ALIASES.items():
        if alias in low:
            return canonical
    return "New Cairo"


def convert_to_usd(amount: float, currency: str = "EGP", filepath: Path | None = None) -> float:
    """Converts EGP, SAR, or USD amounts to USD using verified national FX rates."""
    cur = (currency or "EGP").upper()
    if cur == "USD":
        return round(amount, 2)
    data = load_macro_data(str(filepath) if filepath else None)
    if cur == "SAR":
        rate = float(data.get("saudi_macro_indicators", {}).get("sar_per_usd", 3.75))
        return round(amount / max(0.01, rate), 2)
    rate = float(data.get("macro_indicators", {}).get("egp_per_usd", 50.5))
    return round(amount / max(0.01, rate), 2)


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
        "saudi_macro_indicators": {
            "sar_per_usd": 3.75,
            "expected_annual_sar_depreciation_vs_usd": 0.0,
            "sama_repo_rate": 0.05,
            "bank_deposit_benchmark_annual_yield": 0.048,
            "headline_cpi_inflation_annual": 0.022,
            "construction_cost_inflation_annual": 0.045,
        },
        "district_benchmarks": {},
    }


def get_macro_context(location: str | None = None, filepath: Path | None = None) -> MacroContextSnapshot:
    """Returns a grounded macroeconomic and district market benchmark snapshot for Egypt or Saudi Arabia."""
    data = load_macro_data(str(filepath) if filepath else None)
    eg_macro = data.get("macro_indicators", {})
    sa_macro = data.get("saudi_macro_indicators", {})
    benchmarks = data.get("district_benchmarks", {})

    canonical_district = normalize_district_name(location)
    country_code = "SA" if canonical_district in SAUDI_DISTRICTS or infer_country_from_location(location) == "SA" else "EG"

    if country_code == "SA":
        d_info = benchmarks.get(canonical_district) or benchmarks.get("Riyadh") or {
            "median_price_per_sqm": 7200.0,
            "annual_nominal_appreciation": 0.115,
            "default_gross_rental_yield": 0.068,
            "liquidity_score": 0.90,
            "macro_drivers": ["Vision 2030 residential expansion with USD-pegged SAR stability."],
            "evidence_id": "E-MACRO-RUH",
        }
        fx_rate = float(sa_macro.get("sar_per_usd", 3.75))
        fx_dep_pct = round(float(sa_macro.get("expected_annual_sar_depreciation_vs_usd", 0.0)) * 100.0, 2)
        policy_pct = round(float(sa_macro.get("sama_repo_rate", 0.05)) * 100.0, 2)
        cd_pct = round(float(sa_macro.get("bank_deposit_benchmark_annual_yield", 0.048)) * 100.0, 2)
        cpi_pct = round(float(sa_macro.get("headline_cpi_inflation_annual", 0.022)) * 100.0, 2)
        const_pct = round(float(sa_macro.get("construction_cost_inflation_annual", 0.045)) * 100.0, 2)
        app_pct = round(float(d_info.get("annual_nominal_appreciation", 0.11)) * 100.0, 2)
        rent_pct = round(float(d_info.get("default_gross_rental_yield", 0.068)) * 100.0, 2)
        real_spread = round((app_pct + rent_pct - 1.5) - cpi_pct, 2)
        return MacroContextSnapshot(
            as_of_date=data.get("as_of_date", "2026-Q1"),
            country="SA",
            currency="SAR",
            fx_per_usd=fx_rate,
            egp_per_usd=float(eg_macro.get("egp_per_usd", 50.5)),
            expected_egp_depreciation_pct=fx_dep_pct,
            cbe_deposit_rate_pct=policy_pct,
            bank_cd_benchmark_pct=cd_pct,
            cpi_inflation_pct=cpi_pct,
            construction_inflation_pct=const_pct,
            district=canonical_district if canonical_district in SAUDI_DISTRICTS else "Riyadh",
            district_median_price_per_sqm=float(d_info.get("median_price_per_sqm", d_info.get("median_price_per_sqm_egp", 7200.0))),
            district_nominal_appreciation_pct=app_pct,
            district_rental_yield_pct=rent_pct,
            district_liquidity_score=float(d_info.get("liquidity_score", 0.85)),
            macro_drivers=list(d_info.get("macro_drivers", [])),
            real_hedge_spread_pct=real_spread,
            evidence_ids=["E-MACRO-KSA", str(d_info.get("evidence_id", "E-MACRO-RUH"))],
        )

    d_info = benchmarks.get(canonical_district) or benchmarks.get("New Cairo") or {
        "median_price_per_sqm_egp": 75000.0,
        "annual_nominal_appreciation": 0.15,
        "default_gross_rental_yield": 0.075,
        "liquidity_score": 0.85,
        "macro_drivers": ["Sustained residential inflation-hedge demand."],
        "evidence_id": "E-MACRO-DEFAULT",
    }
    cpi_pct = round(float(eg_macro.get("headline_cpi_inflation_annual", 0.165)) * 100.0, 2)
    app_pct = round(float(d_info.get("annual_nominal_appreciation", 0.15)) * 100.0, 2)
    rent_pct = round(float(d_info.get("default_gross_rental_yield", 0.075)) * 100.0, 2)
    real_spread = round((app_pct + rent_pct - 1.5) - cpi_pct, 2)
    fx_egp = float(eg_macro.get("egp_per_usd", 50.5))

    return MacroContextSnapshot(
        as_of_date=data.get("as_of_date", "2026-Q1"),
        country="EG",
        currency="EGP",
        fx_per_usd=fx_egp,
        egp_per_usd=fx_egp,
        expected_egp_depreciation_pct=round(float(eg_macro.get("expected_annual_egp_depreciation_vs_usd", 0.09)) * 100.0, 2),
        cbe_deposit_rate_pct=round(float(eg_macro.get("cbe_overnight_deposit_rate", 0.2525)) * 100.0, 2),
        bank_cd_benchmark_pct=round(float(eg_macro.get("bank_cd_benchmark_annual_yield", 0.235)) * 100.0, 2),
        cpi_inflation_pct=cpi_pct,
        construction_inflation_pct=round(float(eg_macro.get("construction_cost_inflation_annual", 0.185)) * 100.0, 2),
        district=canonical_district,
        district_median_price_per_sqm=float(d_info.get("median_price_per_sqm_egp", 75000.0)),
        district_nominal_appreciation_pct=app_pct,
        district_rental_yield_pct=rent_pct,
        district_liquidity_score=float(d_info.get("liquidity_score", 0.85)),
        macro_drivers=list(d_info.get("macro_drivers", [])),
        real_hedge_spread_pct=real_spread,
        evidence_ids=["E-MACRO-NAT", str(d_info.get("evidence_id", "E-MACRO-DIST"))],
    )
