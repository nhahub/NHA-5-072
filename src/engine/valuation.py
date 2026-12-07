import json
import math
from functools import lru_cache
from pathlib import Path
from typing import Any
import numpy as np
from config.settings import settings
from src.engine.macro import get_macro_context, infer_country_from_location, normalize_district_name
from src.models.financial import ComparableMatch, PropertyValuationResult
from src.models.property import Developer, PropertyListing

FINISHING_MULTIPLIERS: dict[str, float] = {
    "core_and_shell": 0.88,
    "semi_finished": 1.00,
    "finished": 1.15,
}

FINISHING_SCORES: dict[str, float] = {
    "core_and_shell": -1.0,
    "semi_finished": 0.0,
    "finished": 1.0,
}

TIER_MULTIPLIERS: dict[str, float] = {
    "AAA": 1.12,
    "AA+": 1.07,
    "AA": 1.02,
    "AA-": 0.98,
    "A+": 0.95,
    "A": 0.91,
}

TIER_SCORES: dict[str, float] = {
    "AAA": 98.0,
    "AA+": 92.0,
    "AA": 86.0,
    "AA-": 80.0,
    "A+": 74.0,
    "A": 68.0,
}

CANONICAL_DISTRICTS: list[str] = [
    "Sheikh Zayed",
    "6th of October",
    "New Administrative Capital",
    "Mostakbal City",
    "North Coast",
    "Capital Gardens / East Cairo",
    "Riyadh",
    "Jeddah",
    "Al Khobar",
    "Dammam",
    "Diriyah",
]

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


def _delivery_score(delivery_date: str | None) -> float:
    if not delivery_date:
        return 0.0
    low = delivery_date.lower()
    if "ready" in low:
        return 1.0
    if "2025" in low:
        return 0.5
    if "2026" in low:
        return 0.0
    if "2027" in low:
        return -0.5
    return -1.0


def _developer_multiplier(dev_name: str, dev_ratings: dict[str, str]) -> float:
    rating = dev_ratings.get(dev_name.lower(), "AA")
    return TIER_MULTIPLIERS.get(rating, 1.00)


def _developer_score(dev_name: str | None, dev_ratings: dict[str, str]) -> float:
    if not dev_name:
        return 86.0
    rating = dev_ratings.get(dev_name.lower(), "AA")
    return TIER_SCORES.get(rating, 86.0)


def _plan_duration_years(prop: PropertyListing) -> float:
    if not prop.payment_plans:
        return 6.0
    durations = [p.duration_years for p in prop.payment_plans if p.duration_years > 0.5]
    return sum(durations) / len(durations) if durations else 6.0


def _plan_duration_multiplier(duration_years: float) -> float:
    # Longer 0% developer schedules bake higher nominal price/sqm into sticker price
    return max(0.91, min(1.11, 1.0 + 0.015 * (duration_years - 6.0)))


def _featurize(
    district: str,
    property_type: str,
    area_sqm: float,
    finishing: str,
    delivery_status: str | None,
    developer_name: str | None,
    amenity_count: int,
    plan_years: float,
    dev_ratings: dict[str, str],
) -> np.ndarray:
    """Builds a 15-dimensional log-linear hedonic feature vector."""
    dist_oh = [1.0 if district == d else 0.0 for d in CANONICAL_DISTRICTS]
    grp = PROPERTY_TYPE_GROUPS.get(property_type.lower().strip(), "multi_family")
    is_sf = 1.0 if grp == "single_family" else 0.0
    is_coastal = 1.0 if grp == "coastal" else 0.0
    log_area = math.log(max(30.0, area_sqm) / 150.0)
    fin_s = FINISHING_SCORES.get(finishing, 0.0)
    deliv_s = _delivery_score(delivery_status)
    dev_s = (_developer_score(developer_name, dev_ratings) - 85.0) / 15.0
    amen_s = (min(8, max(0, amenity_count)) - 4.0) / 4.0
    dur_s = (max(0.5, min(12.0, plan_years)) - 6.0) / 4.0

    return np.array(
        [1.0, *dist_oh, is_sf, is_coastal, log_area, fin_s, deliv_s, dev_s, amen_s, dur_s],
        dtype=np.float64,
    )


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


def _fit_ridge_ppsqm(
    train_props: list[PropertyListing],
    sample_weights: list[float],
    target_vec: np.ndarray,
    dev_ratings: dict[str, str],
    ridge_alpha: float = 2.0,
    country: str = "EG",
) -> float:
    """Fits closed-form Weighted Ridge Regression on log(price_per_sqm) and predicts target."""
    if len(train_props) < 5:
        return 7200.0 if country == "SA" else 75_000.0

    X_rows = []
    y_vals = []
    w_vals = []
    for prop, w in zip(train_props, sample_weights):
        if prop.price_per_sqm <= 0:
            continue
        dist = normalize_district_name(prop.location)
        vec = _featurize(
            district=dist,
            property_type=prop.property_type,
            area_sqm=prop.area_sqm,
            finishing=prop.finishing or "semi_finished",
            delivery_status=prop.delivery_date,
            developer_name=prop.developer_name,
            amenity_count=len(prop.amenities),
            plan_years=_plan_duration_years(prop),
            dev_ratings=dev_ratings,
        )
        X_rows.append(vec)
        y_vals.append(math.log(prop.price_per_sqm))
        w_vals.append(max(0.15, w))

    X = np.vstack(X_rows)
    y = np.array(y_vals, dtype=np.float64)
    W = np.diag(np.array(w_vals, dtype=np.float64))

    pen = np.eye(X.shape[1], dtype=np.float64) * ridge_alpha
    pen[0, 0] = 0.0  # Do not regularize bias intercept

    XtWX = X.T @ W @ X + pen
    XtWy = X.T @ W @ y
    beta = np.linalg.solve(XtWX, XtWy)
    pred_log = float(target_vec @ beta)
    lo_log, hi_log = (7.4, 10.6) if country == "SA" else (9.5, 12.6)
    return float(math.exp(max(lo_log, min(hi_log, pred_log))))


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
    include_loocv: bool = True,
) -> PropertyValuationResult:
    """
    Hybrid Weighted Ridge Hedonic Regression + Comparable-Sales Ensemble valuation engine.
    Normalizes comparable transactions across finishing, delivery readiness, developer tier,
    unit area scale, and financing duration, then blends local kernel comps with Ridge regression.
    """
    if area_sqm <= 0:
        raise ValueError("area_sqm must be positive.")

    props, dev_ratings = _load_properties_and_devs(properties_path, developers_path)
    target_country = infer_country_from_location(location)
    target_district = normalize_district_name(location)
    macro = get_macro_context(target_district)
    currency = macro.currency
    target_type = property_type.lower().strip()
    target_fin = finishing.lower().strip() if finishing in FINISHING_MULTIPLIERS else "semi_finished"

    target_fin_mult = FINISHING_MULTIPLIERS.get(target_fin, 1.00)
    target_deliv_mult = _delivery_multiplier(delivery_status)
    target_dev_mult = _developer_multiplier(developer_name, dev_ratings) if developer_name else 1.02
    target_plan_years = 6.5

    scored_comps: list[tuple[float, ComparableMatch]] = []
    train_props: list[PropertyListing] = []
    train_weights: list[float] = []

    for p in props:
        if exclude_property_id and p.property_id == exclude_property_id:
            continue
        if p.country != target_country:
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
        train_props.append(p)
        train_weights.append(0.25 + 0.75 * similarity)

        # Normalize comparable price/sqm to standard baseline (semi_finished, 2026, AA tier, 6.5yr plan)
        c_fin = FINISHING_MULTIPLIERS.get(p.finishing or "semi_finished", 1.00)
        c_deliv = _delivery_multiplier(p.delivery_date)
        c_dev = _developer_multiplier(p.developer_name, dev_ratings)
        c_dur = _plan_duration_multiplier(_plan_duration_years(p))
        scale_adj = max(0.88, min(1.12, math.pow(p.area_sqm / area_sqm, 0.08)))

        baseline_ppsqm = (p.price_per_sqm / (c_fin * c_deliv * c_dev * c_dur)) * scale_adj
        target_adjusted_ppsqm = round(
            baseline_ppsqm * target_fin_mult * target_deliv_mult * target_dev_mult * _plan_duration_multiplier(target_plan_years),
            2,
        )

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

    # Fit Weighted Ridge Hedonic Regression in log(EGP/sqm) space
    target_vec = _featurize(
        district=target_district,
        property_type=target_type,
        area_sqm=area_sqm,
        finishing=target_fin,
        delivery_status=delivery_status,
        developer_name=developer_name,
        amenity_count=4,
        plan_years=target_plan_years,
        dev_ratings=dev_ratings,
    )
    ridge_raw_ppsqm = _fit_ridge_ppsqm(train_props, train_weights, target_vec, dev_ratings, country=target_country)
    macro_adjusted_ppsqm = macro.district_median_price_per_sqm * target_fin_mult * target_deliv_mult
    ridge_ppsqm = round(
        max(0.45 * macro_adjusted_ppsqm, min(2.2 * macro_adjusted_ppsqm, ridge_raw_ppsqm)),
        2,
    )

    if not top_comps:
        predicted_ppsqm = round(macro_adjusted_ppsqm, 2)
        comp_weighted_ppsqm = predicted_ppsqm
        predicted_price = round(predicted_ppsqm * area_sqm, 2)
        comps_price = predicted_price
        ridge_price = predicted_price
        comp_weight = 0.0
        ridge_weight = 0.0
        val_low = round(predicted_price * 0.88, 2)
        val_high = round(predicted_price * 1.12, 2)
        rel_std = 0.12
    else:
        # Blend similarity-weighted comps, Ridge hedonic model, and macro anchor
        max_sim = max((c.similarity_score for c in top_comps), default=0.2)
        comp_weight = min(0.65, max(0.32, max_sim * 0.72))
        ridge_weight = 0.25
        macro_weight = max(0.05, 1.0 - comp_weight - ridge_weight)
        predicted_ppsqm = round(
            comp_weight * comp_weighted_ppsqm
            + ridge_weight * ridge_ppsqm
            + macro_weight * macro_adjusted_ppsqm,
            2,
        )
        predicted_price = round(predicted_ppsqm * area_sqm, 2)
        comps_price = round(comp_weighted_ppsqm * area_sqm, 2)
        ridge_price = round(ridge_ppsqm * area_sqm, 2)

        # Confidence band from comparable + model dispersion (minimum +/- 6%)
        variance = sum(
            max(0.01, c.similarity_score ** 1.5) * ((c.adjusted_price_per_sqm - predicted_ppsqm) ** 2)
            for c in top_comps
        ) / weight_sum
        model_spread = abs(comp_weighted_ppsqm - ridge_ppsqm) * 0.35
        total_std = math.sqrt(variance + model_spread ** 2)
        rel_std = min(0.22, max(0.06, (total_std / predicted_ppsqm) if predicted_ppsqm > 0 else 0.10))
        val_low = round(predicted_price * (1.0 - rel_std), 2)
        val_high = round(predicted_price * (1.0 + rel_std), 2)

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

    # Feature attribution breakdown (% delta relative to district semi-finished baseline)
    base_dist = macro.district_median_price_per_sqm
    feature_contributions = {
        "district_baseline_ppsqm": round(base_dist, 0),
        "finishing_premium_pct": round((target_fin_mult - 1.0) * 100.0, 1),
        "delivery_readiness_pct": round((target_deliv_mult - 1.0) * 100.0, 1),
        "developer_tier_pct": round((target_dev_mult - 1.0) * 100.0, 1),
        "hedonic_comps_residual_pct": round(((predicted_ppsqm - macro_adjusted_ppsqm) / max(1.0, macro_adjusted_ppsqm)) * 100.0, 1),
    }

    loocv_mape = compute_valuation_loocv(target_country)["mape_pct"] if include_loocv and not properties_path else None

    if deal_verdict == "undervalued" and asking_price_egp is not None:
        verdict_phrase = f"Asking price ({asking_price_egp:,.0f} {currency}) is {abs(over_under_pct or 0):.1f}% BELOW fair value (attractive bargain)."
    elif deal_verdict == "fair_value" and asking_price_egp is not None:
        verdict_phrase = f"Asking price ({asking_price_egp:,.0f} {currency}) aligns within +/-8% of fair market value ({over_under_pct or 0:+.1f}%)."
    elif deal_verdict == "overpriced" and asking_price_egp is not None:
        verdict_phrase = f"Asking price ({asking_price_egp:,.0f} {currency}) carries a {over_under_pct or 0:+.1f}% premium above comparable fair value."
    else:
        verdict_phrase = f"Estimated fair market value is {predicted_price:,.0f} {currency} ({predicted_ppsqm:,.0f} {currency}/sqm)."

    explanation = (
        f"Hybrid Ridge + Comparable valuation in {target_district} ({target_country}) for {area_sqm:.0f} sqm {target_type} "
        f"({target_fin}, delivery {delivery_status}): {verdict_phrase} "
        f"Fair range: {val_low:,.0f} - {val_high:,.0f} {currency}; Ridge estimate {ridge_price:,.0f} {currency}, "
        f"Comps estimate {comps_price:,.0f} {currency}, cash-equivalent NPV ~{npv_cash_equiv:,.0f} {currency}."
    )

    ev_ids = [f"E-PROP-{c.property_id}" for c in top_comps[:3]] + list(macro.evidence_ids)

    return PropertyValuationResult(
        location=target_district,
        sub_location=sub_location,
        country=target_country,
        currency=currency,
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
            "comp_weight": round(comp_weight, 3),
            "ridge_weight": round(ridge_weight, 3),
        },
        feature_contributions=feature_contributions,
        model_method="hybrid_ridge_hedonic_comps",
        ridge_prediction_egp=ridge_price,
        comps_prediction_egp=comps_price,
        loocv_mape_pct=loocv_mape,
        comparables=top_comps,
        explanation=explanation,
        evidence_ids=ev_ids,
    )


@lru_cache(maxsize=4)
def compute_valuation_loocv(country: str = "EG") -> dict[str, Any]:
    """
    Runs true Leave-One-Out Cross-Validation (LOOCV) across verified listings for a single country.
    Each unit's fair price is predicted while strictly excluding that unit from training/comps.
    """
    all_props, _ = _load_properties_and_devs()
    props = [p for p in all_props if p.country == country][:50]
    if not props:
        return {"sample_size": 0, "mae_egp": 0.0, "mape_pct": 0.0, "median_ape_pct": 0.0, "r2_score": 0.0, "within_20pct_rate": 0.0}

    actuals: list[float] = []
    preds: list[float] = []
    apes: list[float] = []

    for p in props:
        res = estimate_property_fair_value(
            location=p.location,
            property_type=p.property_type,
            area_sqm=p.area_sqm,
            bedrooms=p.bedrooms,
            finishing=p.finishing or "semi_finished",
            delivery_status=p.delivery_date or "2026",
            developer_name=p.developer_name,
            sub_location=p.sub_location,
            exclude_property_id=p.property_id,
            include_loocv=False,
        )
        actuals.append(p.price)
        preds.append(res.predicted_fair_price_egp)
        apes.append(abs(res.predicted_fair_price_egp - p.price) / max(1.0, p.price) * 100.0)

    act_arr = np.array(actuals, dtype=np.float64)
    pred_arr = np.array(preds, dtype=np.float64)
    mae = float(np.mean(np.abs(pred_arr - act_arr)))
    rmse = float(np.sqrt(np.mean((pred_arr - act_arr) ** 2)))
    mape = float(np.mean(apes))
    med_ape = float(np.median(apes))
    ss_res = float(np.sum((act_arr - pred_arr) ** 2))
    ss_tot = float(np.sum((act_arr - np.mean(act_arr)) ** 2))
    r2 = round(1.0 - (ss_res / ss_tot), 4) if ss_tot > 0 else 0.0
    within_20 = round(sum(1 for a in apes if a <= 20.0) / len(apes) * 100.0, 1)

    return {
        "sample_size": len(props),
        "mae_egp": round(mae, 0),
        "rmse_egp": round(rmse, 0),
        "mape_pct": round(mape, 2),
        "median_ape_pct": round(med_ape, 2),
        "r2_score": r2,
        "within_20pct_rate": within_20,
    }
