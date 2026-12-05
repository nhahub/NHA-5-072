import json
import math
from pathlib import Path
from typing import Any
from config.settings import settings
from src.engine.macro import get_macro_context, normalize_district_name
from src.models.financial import ComparableMatch, PropertyValuationResult
from src.models.property import Developer, PropertyListing

FINISHING_MULTIPLIERS: dict[str, float] = {
    "core_and_shell": 0.88,
    "semi_finished": 1.00,
    "finished": 1.15,
}

TIER_MULTIPLIERS: dict[str, float] = {
    "AAA": 1.12,
    "AA+": 1.07,
    "AA": 1.02,
    "AA-": 0.98,
    "A+": 0.95,
    "A": 0.91,
}

PROPERTY_TYPE_GROUPS: dict[str, str] = {
    "apartment": "multi_family",
    "studio": "multi_family",
    "duplex": "multi_family",
    "penthouse": "multi_family",
    "villa": "single_family",
    "townhouse": "single_family",
    "chalet": "coastal",
}

ADJACENT_DISTRICTS: set[tuple[str, str]] = {
    ("New Cairo", "Mostakbal City"),
    ("Mostakbal City", "New Cairo"),
    ("New Cairo", "New Administrative Capital"),
    ("New Administrative Capital", "New Cairo"),
    ("Mostakbal City", "New Administrative Capital"),
    ("New Administrative Capital", "Mostakbal City"),
    ("Sheikh Zayed", "6th of October"),
    ("6th of October", "Sheikh Zayed"),
    ("Capital Gardens / East Cairo", "New Administrative Capital"),
    ("New Administrative Capital", "Capital Gardens / East Cairo"),
    ("Capital Gardens / East Cairo", "New Cairo"),
    ("New Cairo", "Capital Gardens / East Cairo"),
}


def _delivery_multiplier(delivery_date: str | None) -> float:
    if not delivery_date:
        return 1.00
    low = delivery_date.lower()
    if "ready" in low:
        return 1.09
    if "2025" in low:
        return 1.04
    if "2026" in low:
        return 1.00
    if "2027" in low:
        return 0.96
    return 0.92


def _developer_multiplier(dev_name: str, dev_ratings: dict[str, str]) -> float:
    rating = dev_ratings.get(dev_name.lower(), "AA")
    return TIER_MULTIPLIERS.get(rating, 1.00)


def _load_properties_and_devs(
    properties_path: Path | None = None,
    developers_path: Path | None = None,
) -> tuple[list[PropertyListing], dict[str, str]]:
    p_path = properties_path or (settings.RAW_DATA_DIR / "properties.json")
    d_path = developers_path or (settings.RAW_DATA_DIR / "developers.json")

    props: list[PropertyListing] = []
    if p_path.exists():
        with open(p_path, "r", encoding="utf-8") as f:
            props = [PropertyListing(**item) for item in json.load(f)]

    dev_ratings: dict[str, str] = {}
    if d_path.exists():
        with open(d_path, "r", encoding="utf-8") as f:
            for d_raw in json.load(f):
                dev = Developer(**d_raw)
                if dev.financial_solvency_rating:
                    dev_ratings[dev.name.lower()] = dev.financial_solvency_rating
    return props, dev_ratings


def estimate_property_fair_value(
    location: str,
    property_type: str = "apartment",
    area_sqm: float = 150.0,
    bedrooms: int | None = None,
    finishing: str = "semi_finished",
    delivery_status: str = "2026",
    developer_name: str | None = None,
    sub_location: str | None = None,
    asking_price_egp: float | None = None,
    exclude_property_id: str | None = None,
    top_k_comps: int = 5,
    properties_path: Path | None = None,
    developers_path: Path | None = None,
) -> PropertyValuationResult:
    """
    Deterministic hedonic & comparable-sales valuation engine.
    Normalizes comparable transactions across finishing, delivery readiness, developer tier,
    and unit size economies of scale, then applies similarity-weighted valuation.
    """
    if area_sqm <= 0:
        raise ValueError("area_sqm must be positive.")

    props, dev_ratings = _load_properties_and_devs(properties_path, developers_path)
    target_district = normalize_district_name(location)
    macro = get_macro_context(target_district)
    target_type = property_type.lower().strip()
    target_fin = finishing.lower().strip() if finishing in FINISHING_MULTIPLIERS else "semi_finished"

    target_fin_mult = FINISHING_MULTIPLIERS.get(target_fin, 1.00)
    target_deliv_mult = _delivery_multiplier(delivery_status)
    target_dev_mult = _developer_multiplier(developer_name, dev_ratings) if developer_name else 1.02

    scored_comps: list[tuple[float, ComparableMatch]] = []
    for p in props:
        if exclude_property_id and p.property_id == exclude_property_id:
            continue

        comp_district = normalize_district_name(p.location)
        if comp_district == target_district:
            loc_sim = 1.0
        elif (comp_district, target_district) in ADJACENT_DISTRICTS:
            loc_sim = 0.35
        else:
            loc_sim = 0.04

        if sub_location and p.sub_location and sub_location.lower() in p.sub_location.lower():
            loc_sim *= 1.25

        comp_type = p.property_type.lower()
        if comp_type == target_type:
            type_sim = 1.0
        elif PROPERTY_TYPE_GROUPS.get(comp_type) == PROPERTY_TYPE_GROUPS.get(target_type):
            type_sim = 0.55
        else:
            type_sim = 0.12

        area_diff_ratio = abs(p.area_sqm - area_sqm) / max(50.0, area_sqm * 0.45)
        area_sim = math.exp(-area_diff_ratio)

        if bedrooms is not None and p.bedrooms is not None:
            bed_diff = abs(p.bedrooms - bedrooms)
            bed_sim = 1.0 if bed_diff == 0 else (0.75 if bed_diff == 1 else 0.45)
        else:
            bed_sim = 0.85

        similarity = round(min(1.0, loc_sim * type_sim * (0.65 * area_sim + 0.35 * bed_sim)), 4)

        # Normalize comparable price/sqm to standard baseline (semi_finished, 2026, AA tier)
        c_fin = FINISHING_MULTIPLIERS.get(p.finishing or "semi_finished", 1.00)
        c_deliv = _delivery_multiplier(p.delivery_date)
        c_dev = _developer_multiplier(p.developer_name, dev_ratings)
        scale_adj = max(0.88, min(1.12, math.pow(p.area_sqm / area_sqm, 0.08)))

        baseline_ppsqm = (p.price_per_sqm / (c_fin * c_deliv * c_dev)) * scale_adj
        target_adjusted_ppsqm = round(baseline_ppsqm * target_fin_mult * target_deliv_mult * target_dev_mult, 2)

        scored_comps.append(
            (
                similarity,
                ComparableMatch(
                    property_id=p.property_id,
                    project_name=p.project_name,
                    developer_name=p.developer_name,
                    location=p.location,
                    property_type=p.property_type,
                    area_sqm=p.area_sqm,
                    finishing=p.finishing,
                    price=p.price,
                    price_per_sqm=round(p.price_per_sqm, 2),
                    similarity_score=similarity,
                    adjusted_price_per_sqm=target_adjusted_ppsqm,
                ),
            )
        )

    scored_comps.sort(key=lambda item: item[0], reverse=True)
    top_matches = scored_comps[:top_k_comps]
    top_comps = [m for _, m in top_matches if m.similarity_score > 0.05]
    if not top_comps:
        top_comps = [m for _, m in top_matches]

    weight_sum = sum(max(0.01, c.similarity_score ** 1.5) for c in top_comps) or 1.0
    comp_weighted_ppsqm = sum(
        c.adjusted_price_per_sqm * max(0.01, c.similarity_score ** 1.5) for c in top_comps
    ) / weight_sum

    # Blend with macro district benchmark when similarity is weak
    max_sim = max((c.similarity_score for c in top_comps), default=0.2)
    macro_adjusted_ppsqm = macro.district_median_price_per_sqm * target_fin_mult * target_deliv_mult
    comp_trust = min(0.90, max(0.35, max_sim))
    predicted_ppsqm = round(comp_trust * comp_weighted_ppsqm + (1.0 - comp_trust) * macro_adjusted_ppsqm, 2)
    predicted_price = round(predicted_ppsqm * area_sqm, 2)

    # Confidence band from weighted comparable dispersion (minimum +/- 6%)
    variance = sum(
        max(0.01, c.similarity_score ** 1.5) * ((c.adjusted_price_per_sqm - predicted_ppsqm) ** 2)
        for c in top_comps
    ) / weight_sum
    rel_std = min(0.22, max(0.06, (math.sqrt(variance) / predicted_ppsqm) if predicted_ppsqm > 0 else 0.10))
    val_low = round(predicted_price * (1.0 - rel_std), 2)
    val_high = round(predicted_price * (1.0 + rel_std), 2)

    # Implied cash-equivalent value (~22% typical discount from 7-8 yr off-plan ticket)
    npv_cash_equiv = round(predicted_price * 0.78, 2)

    over_under_pct: float | None = None
    deal_verdict = "valuation_only"
    if asking_price_egp is not None and asking_price_egp > 0 and predicted_price > 0:
        over_under_pct = round(((asking_price_egp - predicted_price) / predicted_price) * 100.0, 2)
        if over_under_pct <= -8.0:
            deal_verdict = "undervalued"
        elif over_under_pct >= 8.0:
            deal_verdict = "overpriced"
        else:
            deal_verdict = "fair_value"

    conf_score = round(min(0.95, max(0.45, 0.45 + 0.5 * (sum(c.similarity_score for c in top_comps[:3]) / 3.0))), 2)

    if deal_verdict == "undervalued" and asking_price_egp is not None:
        verdict_phrase = f"Asking price ({asking_price_egp:,.0f} EGP) is {abs(over_under_pct or 0):.1f}% BELOW fair value (attractive bargain)."
    elif deal_verdict == "fair_value" and asking_price_egp is not None:
        verdict_phrase = f"Asking price ({asking_price_egp:,.0f} EGP) aligns within +/-8% of fair market value ({over_under_pct or 0:+.1f}%)."
    elif deal_verdict == "overpriced" and asking_price_egp is not None:
        verdict_phrase = f"Asking price ({asking_price_egp:,.0f} EGP) carries a {over_under_pct or 0:+.1f}% premium above comparable fair value."
    else:
        verdict_phrase = f"Estimated fair market value is {predicted_price:,.0f} EGP ({predicted_ppsqm:,.0f} EGP/sqm)."

    explanation = (
        f"Hedonic comparable valuation in {target_district} for {area_sqm:.0f} sqm {target_type} "
        f"({target_fin}, delivery {delivery_status}): {verdict_phrase} "
        f"Fair range: {val_low:,.0f} - {val_high:,.0f} EGP; cash-equivalent NPV value ~{npv_cash_equiv:,.0f} EGP."
    )

    ev_ids = [f"E-PROP-{c.property_id}" for c in top_comps[:3]] + list(macro.evidence_ids)

    return PropertyValuationResult(
        location=target_district,
        sub_location=sub_location,
        property_type=target_type,
        area_sqm=area_sqm,
        bedrooms=bedrooms,
        finishing=target_fin,
        delivery_status=delivery_status,
        predicted_fair_price_egp=predicted_price,
        predicted_price_per_sqm=predicted_ppsqm,
        valuation_low_egp=val_low,
        valuation_high_egp=val_high,
        npv_cash_equivalent_egp=npv_cash_equiv,
        confidence_score=conf_score,
        asking_price_egp=asking_price_egp,
        over_under_pct=over_under_pct,
        deal_verdict=deal_verdict,
        adjustment_factors={
            "finishing_multiplier": target_fin_mult,
            "delivery_multiplier": target_deliv_mult,
            "developer_tier_multiplier": target_dev_mult,
        },
        comparables=top_comps,
        explanation=explanation,
        evidence_ids=ev_ids,
    )
