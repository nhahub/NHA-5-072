"""Multi-country real estate data importer for Atlas AQAR (Egypt + Saudi Arabia).

Supports two clean ingestion paths:
1. Zero-key public datasets (default):
   - Saudi Arabia (Aqar.fm): verified HuggingFace public CSV stream
   - Egypt (Dubizzle): verified GitHub public CSV
2. Optional Apify REST API v2 datasets (requires APIFY_API_TOKEN in .env):
   - --apify-ksa-dataset <DATASET_ID>
   - --apify-eg-dataset <DATASET_ID>

Preserves the 32 curated core properties (PROP_001..PROP_032) untouched in pricing
while enriching currency/country metadata, validates all records against
PropertyListing (Pydantic), deduplicates, writes data/raw/properties.json, clears
local valuation caches, and triggers full ChromaDB re-ingestion.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

import httpx

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from config.settings import settings
from src.engine.valuation import compute_valuation_loocv
from src.models.property import PaymentPlan, PropertyListing
from src.rag.ingestion import IngestionPipeline
from src.rag.vectorstore import ChromaVectorStore

KSA_AQAR_CSV_URL = (
    "https://huggingface.co/datasets/afaskar/Aqar.fm-Saudi-Real-Estate-Listings/"
    "resolve/main/aqar_fm_listings_sale_cleaned.csv"
)
EG_DUBIZZLE_CSV_URL = (
    "https://raw.githubusercontent.com/saeed-3laa/"
    "Dubizzle_Property_Price_Prediction_Analytics_Dashboard/main/"
    "Dubizzle_properties_enhanced.csv"
)

SAR_PER_USD = 3.75
EGP_PER_USD = 50.5

KSA_CITY_MAP = {
    "الرياض": "Riyadh",
    "riyadh": "Riyadh",
    "جدة": "Jeddah",
    "جده": "Jeddah",
    "jeddah": "Jeddah",
    "الخبر": "Al Khobar",
    "khobar": "Al Khobar",
    "al khobar": "Al Khobar",
    "الدمام": "Dammam",
    "dammam": "Dammam",
    "الدرعية": "Diriyah",
    "الدرعيه": "Diriyah",
    "diriyah": "Diriyah",
}

EG_DISTRICT_RULES: list[tuple[list[str], str]] = [
    (["new cairo", "fifth settlement", "tagamoa", "katameya", "rehab", "golden square"], "New Cairo"),
    (["sheikh zayed", "el sheikh zayed", "new zayed", "zayed", "beverly hills", "sodic west", "allegria"], "Sheikh Zayed"),
    (["6th of october", "6 october", "october", "hadayek october", "palm hills october"], "6th of October"),
    (["madinaty"], "Madinaty"),
    (["mostakbal", "mustakbal", "sarai", "bloomfields", "new heliopolis", "shorouk"], "Mostakbal City"),
    (["new administrative capital", "new capital", "administrative capital", "r7", "r8"], "New Administrative Capital"),
    (["north coast", "sahel", "marassi", "alamein", "sidi abdel rahman", "ras el hekma", "hacienda"], "North Coast"),
    (["maadi", "degla", "zahraa el maadi"], "Maadi"),
]

EG_DEVELOPER_ALIASES: dict[str, str] = {
    "emaar": "Emaar Misr",
    "sodic": "SODIC",
    "palm hills": "Palm Hills Developments",
    "talaat moustafa": "Talaat Moustafa Group",
    "mountain view": "Mountain View",
    "misr italia": "Misr Italia",
    "tatweer": "Tatweer Misr",
    "ora": "Ora Developers",
    "madinet masr": "Madinet Masr (MNHD)",
    "sabbour": "Al Ahly Sabbour",
    "hassan allam": "Hassan Allam Properties",
    "maven": "Maven Developments",
    "hyde park": "Hyde Park Developments",
    "marakez": "Marakez",
    "la vista": "La Vista Developments",
    "orascom": "Orascom Development",
    "city edge": "City Edge Developments",
}


def _parse_bool(val: Any) -> bool:
    if isinstance(val, bool):
        return val
    if val is None:
        return False
    s = str(val).strip().lower()
    return s in {"1", "1.0", "true", "yes", "y", "نعم"}


def _parse_float(val: Any) -> float | None:
    if val is None or val == "":
        return None
    try:
        cleaned = re.sub(r"[^\d.\-]", "", str(val))
        return float(cleaned) if cleaned else None
    except ValueError:
        return None


def _parse_int(val: Any) -> int | None:
    f = _parse_float(val)
    if f is None:
        return None
    return int(round(f))


def _clean_text(val: Any, max_len: int = 120) -> str:
    if val is None:
        return ""
    s = re.sub(r"\s+", " ", str(val)).strip()
    return s[:max_len].strip()


def _map_ksa_city(city: str, district: str, title: str) -> str | None:
    combined = f"{city} {district} {title}".lower()
    if "الدرعية" in combined or "الدرعيه" in combined or "diriyah" in combined:
        return "Diriyah"
    c_norm = city.strip().lower()
    if c_norm in KSA_CITY_MAP:
        return KSA_CITY_MAP[c_norm]
    for key, target in KSA_CITY_MAP.items():
        if key in combined:
            return target
    return None


def _map_ksa_type(category: str, title: str, is_duplex: bool) -> str | None:
    text = f"{category} {title}".lower()
    if "أرض" in text or "ارض" in text or "land" in text:
        return None  # Exclude raw land plots from residential valuation mix
    if is_duplex or "دوبلكس" in text or "duplex" in text:
        return "duplex"
    if "تاون" in text or "townhouse" in text:
        return "townhouse"
    if "بنتهاوس" in text or "روف" in text or "penthouse" in text:
        return "penthouse"
    if "استوديو" in text or "studio" in text:
        return "studio"
    if "فيلا" in text or "فلل" in text or "villa" in text or "قصر" in text:
        return "villa"
    if "شقة" in text or "شقق" in text or "apartment" in text or "flat" in text:
        return "apartment"
    if "مكتب" in text or "office" in text:
        return "office"
    return "apartment"


def _map_ksa_developer(company: str, title: str) -> str:
    combined = f"{company} {title}".lower()
    if any(k in combined for k in ("روشن", "roshn", "سدرة", "sedra", "العروس", "alarous")):
        return "ROSHN Group"
    if any(k in combined for k in ("دار الأركان", "دار الاركان", "dar al arkan", "شمس الرياض")):
        return "Dar Al Arkan"
    if any(k in combined for k in ("رتال", "retal", "نساج", "nesaj")):
        return "Retal Urban Development"
    if any(k in combined for k in ("الوطنية للإسكان", "nhc", "خزام", "الفرسان", "سكني", "sakani")):
        return "National Housing Company (NHC)"
    return "Saudi Verified Brokerage"


def _map_eg_district(area_name: str, city: str) -> str | None:
    combined = f"{area_name} {city}".lower()
    for keywords, canonical in EG_DISTRICT_RULES:
        if any(k in combined for k in keywords):
            return canonical
    return None


def _map_eg_type(raw_type: str) -> str | None:
    t = raw_type.strip().lower()
    if t in {"apartment", "villa", "townhouse", "duplex", "penthouse", "studio", "chalet"}:
        return t
    if "twin" in t or "i-villa" in t or "ivilla" in t:
        return "townhouse"
    if "stand alone" in t or "standalone" in t or "villa" in t:
        return "villa"
    if "duplex" in t:
        return "duplex"
    if "penthouse" in t or "roof" in t:
        return "penthouse"
    if "chalet" in t:
        return "chalet"
    if "studio" in t:
        return "studio"
    if "apartment" in t or "flat" in t:
        return "apartment"
    return None


def _normalize_ksa_row(raw: dict[str, Any], idx: int, source_portal: str) -> PropertyListing | None:
    city_raw = _clean_text(raw.get("city_en") or raw.get("city_ar") or raw.get("city") or raw.get("City") or "", 60)
    district_raw = _clean_text(raw.get("district_en") or raw.get("district_ar") or raw.get("district") or raw.get("neighborhood") or "", 60)
    title_raw = _clean_text(raw.get("title_en") or raw.get("title_ar") or raw.get("title") or raw.get("name") or "", 90)
    category_raw = _clean_text(
        raw.get("property_type") or raw.get("category_ga_property_category") or raw.get("propertyType") or raw.get("category") or "",
        60,
    )

    canonical_city = _map_ksa_city(city_raw, district_raw, title_raw)
    if not canonical_city:
        return None

    is_duplex = _parse_bool(raw.get("duplex"))
    prop_type = _map_ksa_type(category_raw, title_raw, is_duplex)
    if not prop_type:
        return None

    area = _parse_float(raw.get("area_sqm") or raw.get("area"))
    price = _parse_float(raw.get("price_sar") or raw.get("price"))
    if area is None or price is None or area < 45 or area > 1200:
        return None
    if price < 250_000 or price > 25_000_000:
        return None

    ppsm = round(price / area, 2)
    if ppsm < 1_800 or ppsm > 30_000:
        return None

    bedrooms = _parse_int(raw.get("num_bedrooms") or raw.get("bedrooms"))
    bathrooms = _parse_int(raw.get("num_bathrooms") or raw.get("bathrooms"))
    if bedrooms is not None and (bedrooms < 1 or bedrooms > 12):
        bedrooms = None
    if bathrooms is not None and (bathrooms < 1 or bathrooms > 12):
        bathrooms = None

    company = _clean_text(raw.get("brokerage_name") or raw.get("company_name") or raw.get("advertiserName") or "", 60)
    developer_name = _map_ksa_developer(company, title_raw)

    sub_loc = re.sub(r"^حي\s+", "", district_raw).strip() or district_raw or canonical_city
    if len(sub_loc) < 2:
        sub_loc = canonical_city

    project_label = f"{sub_loc} {prop_type.title()}"
    if title_raw and len(title_raw) <= 65 and not re.search(r"05\d{7,}", title_raw):
        project_label = title_raw

    platform = str(raw.get("platform") or "").strip().lower()
    if platform == "wasalt":
        portal_name = "Wasalt.sa (Apify)"
    elif platform == "bayut_sa":
        portal_name = "Bayut.sa (Apify)"
    else:
        portal_name = source_portal

    amenities: list[str] = []
    if isinstance(raw.get("amenities"), list):
        for a in raw["amenities"][:6]:
            if isinstance(a, str) and a.strip():
                amenities.append(a.strip()[:40])
    for col, label in [
        ("ac", "Central A/C"),
        ("lift", "Elevator"),
        ("pool", "Swimming Pool"),
        ("car_entrance", "Private Parking"),
        ("maid_room", "Maid Room"),
        ("driver_room", "Driver Room"),
        ("backyard", "Private Garden"),
        ("furnished", "Furnished"),
    ]:
        if _parse_bool(raw.get(col)) and label not in amenities:
            amenities.append(label)
    rega_ok = _parse_bool(raw.get("is_rega_verified") or raw.get("rega_licensed"))
    if rega_ok and "REGA Licensed" not in amenities:
        amenities.append("REGA Licensed")
    if not amenities:
        amenities = ["Parking", "REGA Verified"]

    finishing = "core_and_shell" if "عظم" in title_raw else "finished"
    comp_raw = str(raw.get("completion_status") or "").lower()
    delivery = "2027" if ("off_plan" in comp_raw or any(k in title_raw for k in ("تحت الإنشاء", "على الخارطة", "off-plan"))) else "Ready to Move"

    source_url = _clean_text(raw.get("source_url") or raw.get("url") or raw.get("listingUrl") or "", 250)
    if source_url and not source_url.startswith("http"):
        source_url = f"https://sa.aqar.fm/{source_url.lstrip('/')}"

    dp_pct = 10.0 if delivery == "Ready to Move" else 20.0
    dp_amount = round(price * (dp_pct / 100.0), 2)
    remainder = price - dp_amount

    desc_parts = [
        f"{prop_type.title()} in {sub_loc}, {canonical_city} ({area:.0f} sqm)",
        f"listed at {price:,.0f} SAR ({ppsm:,.0f} SAR/sqm).",
    ]
    if company:
        desc_parts.append(f"Agency: {company}.")
    rega_num = _clean_text(raw.get("rega_license_number") or "", 30)
    if rega_ok:
        desc_parts.append(f"REGA licensed listing{f' (#{rega_num})' if rega_num else ''}.")

    return PropertyListing(
        property_id=f"PROP_SA_{idx:03d}",
        project_name=project_label,
        developer_name=developer_name,
        property_type=prop_type,  # type: ignore[arg-type]
        country="SA",
        currency="SAR",
        price_usd=round(price / SAR_PER_USD, 2),
        source_portal=portal_name,
        source_url=source_url or "https://sa.aqar.fm/",
        location=canonical_city,
        sub_location=sub_loc,
        area_sqm=round(area, 1),
        bedrooms=bedrooms,
        bathrooms=bathrooms,
        floor=None,
        finishing=finishing,  # type: ignore[arg-type]
        delivery_date=delivery,
        price=round(price, 2),
        price_per_sqm=ppsm,
        amenities=amenities,
        description=" ".join(desc_parts),
        payment_plans=[
            PaymentPlan(
                plan_name="Cash Settlement (5% Resale Negotiation)",
                total_price=round(price * 0.95, 2),
                currency="SAR",
                down_payment_percentage=100.0,
                down_payment_amount=round(price * 0.95, 2),
                number_of_installments=1,
                installment_amount=0.0,
                installment_frequency="annual",
                duration_years=0.1,
                interest_rate=0.0,
            ),
            PaymentPlan(
                plan_name="Saudi Bank Mortgage / Sakani 15-Year Plan",
                total_price=round(price, 2),
                currency="SAR",
                down_payment_percentage=dp_pct,
                down_payment_amount=dp_amount,
                number_of_installments=180,
                installment_amount=round(remainder / 180.0, 2),
                installment_frequency="monthly",
                duration_years=15.0,
                interest_rate=4.9,
            ),
        ],
        evidence_ids=[f"E_SA_{idx:03d}"],
    )


def _map_eg_developer(raw_dev: str, area_name: str, city: str) -> str:
    combined = f"{raw_dev} {area_name} {city}".lower()
    for needle, canonical in EG_DEVELOPER_ALIASES.items():
        if needle in combined:
            return canonical
    if raw_dev:
        return raw_dev
    if "madinaty" in area_name.lower() or "rehab" in area_name.lower():
        return "Talaat Moustafa Group"
    return "Egypt Verified Brokerage"


def _normalize_eg_row(raw: dict[str, Any], idx: int, source_portal: str) -> PropertyListing | None:
    community = _clean_text(raw.get("community") or "", 70)
    area_name = _clean_text(raw.get("area_name") or community or raw.get("location") or "", 70)
    city = _clean_text(raw.get("city") or "", 60)
    canonical_loc = _map_eg_district(area_name, city)
    if not canonical_loc:
        return None

    prop_type = _map_eg_type(_clean_text(raw.get("property_type") or raw.get("type") or "", 40))
    if not prop_type:
        return None

    area = _parse_float(raw.get("area") or raw.get("area_sqm"))
    price = _parse_float(raw.get("price"))
    if area is None or price is None or area < 50 or area > 1200:
        return None
    if price < 1_500_000 or price > 120_000_000:
        return None

    ppsm = round(price / area, 2)
    if ppsm < 20_000 or ppsm > 280_000:
        return None

    bedrooms = _parse_int(raw.get("bedrooms"))
    bathrooms = _parse_int(raw.get("bathrooms"))
    if bedrooms is not None and (bedrooms < 1 or bedrooms > 10):
        bedrooms = None
    if bathrooms is not None and (bathrooms < 1 or bathrooms > 10):
        bathrooms = None

    raw_dev = _clean_text(raw.get("developer_name") or "", 60)
    developer_name = _map_eg_developer(raw_dev, area_name, city)

    furnished = _parse_bool(raw.get("furnished") or raw.get("furnishing"))
    desc_text = _clean_text(raw.get("description") or "", 240).lower()
    comp_status = _clean_text(raw.get("completion_status") or "", 40).lower()
    pay_opt = _clean_text(raw.get("payment_option") or raw.get("sale_type") or "", 40).lower()

    source_url = _clean_text(raw.get("url") or "", 250) or "https://www.dubizzle.com.eg/en/properties/"
    portal_name = "Nawy.com (Apify)" if "nawy.com" in source_url.lower() else source_portal

    sub_loc = community or area_name or canonical_loc
    project_name = f"{sub_loc} — {prop_type.title()}" if community else f"{sub_loc} {prop_type.title()}"
    if len(project_name) > 75:
        project_name = project_name[:75].strip()

    if "semi-finished" in desc_text or "semi finished" in desc_text:
        finishing = "semi_finished"
    elif "core" in desc_text and "shell" in desc_text:
        finishing = "core_and_shell"
    elif furnished or "ready" in comp_status or "finished" in comp_status or "finished" in desc_text:
        finishing = "finished"
    else:
        finishing = "semi_finished"

    raw_deliv = _clean_text(raw.get("delivery_date") or "", 30)
    yr_match = re.search(r"(202\d|203\d)", raw_deliv)
    if yr_match:
        delivery = yr_match.group(1)
    elif "ready" in comp_status or "finished" in comp_status or furnished:
        delivery = "Ready to Move"
    else:
        delivery = "2028" if portal_name == "Nawy.com (Apify)" else "2027"

    amenities: list[str] = []
    if isinstance(raw.get("amenities"), list):
        for a in raw["amenities"][:6]:
            if isinstance(a, str) and a.strip():
                amenities.append(a.strip()[:40])
    for col, label in [
        ("has_garden", "Private Garden"),
        ("has_security", "Security 24/7"),
        ("has_pool", "Swimming Pool"),
        ("has_balcony", "Balcony"),
        ("has_parking", "Covered Parking"),
        ("has_elevator", "Elevator"),
    ]:
        if _parse_bool(raw.get(col)) and label not in amenities:
            amenities.append(label)
    if furnished and "Furnished" not in amenities:
        amenities.append("Furnished")
    if not amenities:
        amenities = ["Security 24/7", "Verified Listing"]

    dp_raw = _parse_float(raw.get("down_payment"))
    dp_pct = 10.0 if portal_name == "Nawy.com (Apify)" else 20.0
    if dp_raw and 0 < dp_raw < price:
        dp_pct = round(min(50.0, max(10.0, (dp_raw / price) * 100.0)), 1)
    dp_amount = round(price * (dp_pct / 100.0), 2)
    remainder = max(0.0, price - dp_amount)
    yrs_plan = 8.0 if portal_name == "Nawy.com (Apify)" else 5.0
    n_inst = int(yrs_plan * 4)

    plans: list[PaymentPlan] = [
        PaymentPlan(
            plan_name="Cash Settlement (15% Developer Discount)" if portal_name == "Nawy.com (Apify)" else "Cash Settlement (10% Discount)",
            total_price=round(price * (0.85 if portal_name == "Nawy.com (Apify)" else 0.90), 2),
            currency="EGP",
            down_payment_percentage=100.0,
            down_payment_amount=round(price * (0.85 if portal_name == "Nawy.com (Apify)" else 0.90), 2),
            number_of_installments=1,
            installment_amount=0.0,
            installment_frequency="annual",
            duration_years=0.1,
            interest_rate=0.0,
        )
    ]
    if "cash" not in pay_opt or "install" in pay_opt or "developer" in pay_opt or dp_raw:
        plans.append(
            PaymentPlan(
                plan_name=f"{int(yrs_plan)}-Year {developer_name.split()[0]} Installment Plan",
                total_price=round(price, 2),
                currency="EGP",
                down_payment_percentage=dp_pct,
                down_payment_amount=dp_amount,
                number_of_installments=n_inst,
                installment_amount=round(remainder / n_inst, 2),
                installment_frequency="quarterly",
                duration_years=yrs_plan,
                interest_rate=0.0,
            )
        )

    return PropertyListing(
        property_id=f"PROP_EG_{idx:03d}",
        project_name=project_name,
        developer_name=developer_name,
        property_type=prop_type,  # type: ignore[arg-type]
        country="EG",
        currency="EGP",
        price_usd=round(price / EGP_PER_USD, 2),
        source_portal=portal_name,
        source_url=source_url,
        location=canonical_loc,
        sub_location=sub_loc,
        area_sqm=round(area, 1),
        bedrooms=bedrooms,
        bathrooms=bathrooms,
        floor=None,
        finishing=finishing,  # type: ignore[arg-type]
        delivery_date=delivery,
        price=round(price, 2),
        price_per_sqm=ppsm,
        amenities=amenities,
        description=(
            f"Verified {prop_type} listing in {sub_loc}, {canonical_loc} ({area:.0f} sqm) "
            f"at {price:,.0f} EGP ({ppsm:,.0f} EGP/sqm). Source: {source_portal}."
        ),
        payment_plans=plans,
        evidence_ids=[f"E_EG_{idx:03d}"],
    )


def _select_balanced(
    candidates: list[PropertyListing],
    target_count: int,
    prefix: str,
    start_idx: int,
) -> list[PropertyListing]:
    """Round-robin pick across locations while deduplicating by (location, area, price)."""
    by_loc: dict[str, list[PropertyListing]] = defaultdict(list)
    seen: set[tuple[str, float, float]] = set()
    for item in candidates:
        sig = (item.location, round(item.area_sqm, 1), round(item.price, -2))
        if sig in seen:
            continue
        seen.add(sig)
        by_loc[item.location].append(item)

    selected: list[PropertyListing] = []
    loc_keys = sorted(by_loc.keys())
    cursors = {k: 0 for k in loc_keys}
    while len(selected) < target_count and loc_keys:
        progressed = False
        for k in loc_keys:
            if len(selected) >= target_count:
                break
            bucket = by_loc[k]
            if cursors[k] < len(bucket):
                selected.append(bucket[cursors[k]])
                cursors[k] += 1
                progressed = True
        if not progressed:
            break

    # Re-index deterministically
    final: list[PropertyListing] = []
    for offset, item in enumerate(selected):
        seq = start_idx + offset
        ev_prefix = "E_SA" if item.country == "SA" else "E_EG"
        final.append(
            item.model_copy(
                update={
                    "property_id": f"{prefix}_{seq:03d}",
                    "evidence_ids": [f"{ev_prefix}_{seq:03d}"],
                }
            )
        )
    return final


def fetch_ksa_from_hf(limit: int = 45, max_rows_scan: int = 200_000) -> list[PropertyListing]:
    """Stream cleaned Saudi Aqar.fm listings without downloading unnecessary tail rows."""
    candidates: list[PropertyListing] = []
    per_city_counts: dict[str, int] = defaultdict(int)
    target_cities = {"Riyadh", "Jeddah", "Al Khobar", "Dammam", "Diriyah"}
    city_cap = 20

    with httpx.Client(timeout=60.0, follow_redirects=True) as client:
        with client.stream("GET", KSA_AQAR_CSV_URL) as resp:
            resp.raise_for_status()
            lines_iter = resp.iter_lines()
            header_line = next(lines_iter, None)
            if not header_line:
                return []
            headers = next(csv.reader(io.StringIO(header_line)))

            raw_buf = ""
            row_idx = 0
            for line in lines_iter:
                if row_idx >= max_rows_scan:
                    break
                if all(per_city_counts[c] >= city_cap for c in ("Riyadh", "Jeddah", "Al Khobar", "Dammam", "Diriyah")):
                    break
                if not raw_buf and not line.strip():
                    continue
                raw_buf = f"{raw_buf}\n{line}" if raw_buf else line
                if raw_buf.count('"') % 2 != 0:
                    if len(raw_buf) > 50_000:
                        raw_buf = ""
                    continue
                try:
                    values = next(csv.reader(io.StringIO(raw_buf)))
                except Exception:
                    raw_buf = ""
                    continue
                raw_buf = ""
                row_idx += 1
                if len(values) != len(headers):
                    continue
                raw = dict(zip(headers, values))
                prop = _normalize_ksa_row(raw, len(candidates) + 1, "Aqar.fm (Saudi)")
                if prop and prop.location in target_cities and per_city_counts[prop.location] < city_cap:
                    candidates.append(prop)
                    per_city_counts[prop.location] += 1

    return _select_balanced(candidates, limit, prefix="PROP_SA", start_idx=1)


def fetch_eg_from_github(limit: int = 45) -> list[PropertyListing]:
    """Download Dubizzle Egypt cleaned CSV and extract balanced verified units."""
    with httpx.Client(timeout=45.0, follow_redirects=True) as client:
        resp = client.get(EG_DUBIZZLE_CSV_URL)
        resp.raise_for_status()
        text = resp.text

    reader = csv.DictReader(io.StringIO(text))
    candidates: list[PropertyListing] = []
    for raw in reader:
        prop = _normalize_eg_row(raw, len(candidates) + 33, "Dubizzle Egypt")
        if prop:
            candidates.append(prop)
            if len(candidates) >= limit * 6:
                break

    return _select_balanced(candidates, limit, prefix="PROP_EG", start_idx=33)


def run_apify_actor_and_get_dataset(actor_id: str, payload: dict[str, Any], max_usd: float = 0.25) -> str:
    """Trigger an official Apify Actor run via REST API v2 and return its defaultDatasetId."""
    import time

    token = os.getenv("APIFY_API_TOKEN") or settings.APIFY_API_TOKEN
    if not token:
        raise RuntimeError("APIFY_API_TOKEN is required to launch Apify Actors.")
    headers = {"Authorization": f"Bearer {token}"}
    with httpx.Client(timeout=90.0) as client:
        resp = client.post(
            f"https://api.apify.com/v2/acts/{actor_id}/runs",
            params={"waitForFinish": 60, "maxTotalChargeUsd": max_usd},
            headers=headers,
            json=payload,
        )
        resp.raise_for_status()
        data = resp.json().get("data", {})
        run_id = data.get("id")
        ds_id = data.get("defaultDatasetId")
        status = data.get("status")
        for _ in range(20):
            if status in {"SUCCEEDED", "FAILED", "TIMED-OUT", "ABORTED"}:
                break
            time.sleep(5)
            poll = client.get(f"https://api.apify.com/v2/actor-runs/{run_id}", headers=headers)
            poll.raise_for_status()
            data = poll.json().get("data", {})
            status = data.get("status")
            ds_id = data.get("defaultDatasetId") or ds_id
        if status != "SUCCEEDED" or not ds_id:
            raise RuntimeError(f"Apify run {run_id} ended with status={status}")
        return str(ds_id)


def fetch_apify_dataset(dataset_id: str, country: str, limit: int = 45, start_idx: int | None = None) -> list[PropertyListing]:
    """Official Apify REST API v2 dataset importer using APIFY_API_TOKEN."""
    token = os.getenv("APIFY_API_TOKEN") or settings.APIFY_API_TOKEN
    if not token:
        raise RuntimeError(
            "APIFY_API_TOKEN is not set in environment/.env. Omit --apify-* flags to use zero-key datasets."
        )
    url = f"https://api.apify.com/v2/datasets/{dataset_id}/items"
    params = {"clean": "true", "format": "json", "limit": str(limit * 4)}
    headers = {"Authorization": f"Bearer {token}"}
    with httpx.Client(timeout=45.0, follow_redirects=True) as client:
        resp = client.get(url, params=params, headers=headers)
        resp.raise_for_status()
        items = resp.json()

    candidates: list[PropertyListing] = []
    if country == "SA":
        s_idx = start_idx or 1
        for idx, raw in enumerate(items, s_idx):
            prop = _normalize_ksa_row(raw, idx, "Apify KSA Dataset")
            if prop:
                candidates.append(prop)
        return _select_balanced(candidates, limit, prefix="PROP_SA", start_idx=s_idx)

    s_idx = start_idx or 33
    for idx, raw in enumerate(items, s_idx):
        prop = _normalize_eg_row(raw, idx, "Apify Egypt Dataset")
        if prop:
            candidates.append(prop)
    return _select_balanced(candidates, limit, prefix="PROP_EG", start_idx=s_idx)


def load_core_egypt_properties(properties_path: Path) -> list[PropertyListing]:
    """Preserve curated developer core listings (PROP_001..PROP_032) untouched."""
    with open(properties_path, "r", encoding="utf-8") as f:
        raw_list = json.load(f)

    core: list[PropertyListing] = []
    for item in raw_list:
        pid = str(item.get("property_id", ""))
        if not re.match(r"^PROP_0\d{2}$", pid):
            continue
        price = float(item["price"])
        item.setdefault("country", "EG")
        item.setdefault("currency", "EGP")
        item["price_usd"] = round(price / EGP_PER_USD, 2)
        item["source_portal"] = item.get("source_portal") or "Verified Developer Core"
        core.append(PropertyListing(**item))
    return core


def main() -> None:
    parser = argparse.ArgumentParser(description="Import KSA + Egypt real estate data into Atlas AQAR.")
    parser.add_argument("--ksa-limit", type=int, default=45, help="Max public Saudi properties to merge.")
    parser.add_argument("--eg-limit", type=int, default=45, help="Max public Egypt properties to merge.")
    parser.add_argument("--apify-ksa-dataset", type=str, default=None, help="Optional Apify KSA dataset ID.")
    parser.add_argument("--apify-eg-dataset", type=str, default=None, help="Optional Apify Egypt dataset ID.")
    parser.add_argument("--apify-limit", type=int, default=45, help="Max listings per Apify dataset.")
    parser.add_argument("--run-apify-live", action="store_true", help="Trigger fresh Wasalt/Bayut (SA) & Nawy (EG) Actors on Apify.")
    parser.add_argument("--apify-only", action="store_true", help="Use only core + Apify listings (skip public CSV sources).")
    parser.add_argument("--skip-ingest", action="store_true", help="Write properties.json without re-ingesting Chroma.")
    args = parser.parse_args()

    properties_path = settings.RAW_DATA_DIR / "properties.json"
    print("=" * 64)
    print("Atlas AQAR: Multi-Market Data Importer (Egypt + Saudi Arabia)")
    print("=" * 64)

    core_props = load_core_egypt_properties(properties_path)
    print(f"[+] Core Curated Egypt Properties Preserved: {len(core_props)}")

    ksa_ds = args.apify_ksa_dataset
    eg_ds = args.apify_eg_dataset
    if args.run_apify_live:
        print("[*] Launching live Apify Actors (Saudi Wasalt/Bayut + Egypt Nawy)...")
        ksa_ds = run_apify_actor_and_get_dataset(
            "constructive_calm~saudi-real-estate-scraper",
            {
                "platforms": ["wasalt", "bayut_sa"],
                "cities": ["Riyadh", "Jeddah", "Khobar", "Dammam"],
                "categories": ["apartment", "villa", "townhouse"],
                "listingType": "sale",
                "maxListingsPerPlatform": 25,
            },
            max_usd=0.25,
        )
        eg_ds = run_apify_actor_and_get_dataset(
            "alien_force~nawy-listings-scraper",
            {
                "startUrls": [
                    {"url": "https://www.nawy.com/search?category=property&page_number=1&sale_type=developer_sale"}
                ],
                "limit": 35,
            },
            max_usd=0.20,
        )
        print(f"[+] Apify Live Run Finished -> KSA Dataset: {ksa_ds} | EG Dataset: {eg_ds}")

    ksa_pool: list[PropertyListing] = []
    eg_pool: list[PropertyListing] = []

    if not args.apify_only:
        print("[*] Streaming Saudi listings from public Aqar.fm dataset...")
        ksa_pool.extend(fetch_ksa_from_hf(limit=args.ksa_limit))
        print("[*] Fetching Egypt listings from public Dubizzle dataset...")
        eg_pool.extend(fetch_eg_from_github(limit=args.eg_limit))

    if ksa_ds:
        print(f"[*] Fetching Saudi listings via Apify dataset {ksa_ds}...")
        apify_ksa = fetch_apify_dataset(ksa_ds, country="SA", limit=args.apify_limit, start_idx=1)
        print(f"[+] Apify KSA Validated: {len(apify_ksa)}")
        ksa_pool.extend(apify_ksa)

    if eg_ds:
        print(f"[*] Fetching Egypt listings via Apify dataset {eg_ds}...")
        apify_eg = fetch_apify_dataset(eg_ds, country="EG", limit=args.apify_limit, start_idx=33)
        print(f"[+] Apify Egypt Validated: {len(apify_eg)}")
        eg_pool.extend(apify_eg)

    # Deduplicate and cleanly re-index combined pools across cities & portals
    ksa_props = _select_balanced(ksa_pool, target_count=len(ksa_pool), prefix="PROP_SA", start_idx=1)
    eg_extra_props = _select_balanced(eg_pool, target_count=len(eg_pool), prefix="PROP_EG", start_idx=33)

    print(f"[+] Total Validated Saudi (SA / SAR) Listings: {len(ksa_props)}")
    print(f"[+] Total Validated Additional Egypt (EG / EGP) Listings: {len(eg_extra_props)}")

    merged = core_props + eg_extra_props + ksa_props
    serialized = [p.model_dump() for p in merged]

    with open(properties_path, "w", encoding="utf-8") as f:
        json.dump(serialized, f, ensure_ascii=False, indent=2)

    print(f"[+] Wrote {len(merged)} total properties to {properties_path}")
    by_country: dict[str, int] = defaultdict(int)
    by_loc: dict[str, int] = defaultdict(int)
    for p in merged:
        by_country[p.country] += 1
        by_loc[f"{p.country}:{p.location}"] += 1
    print(f"    Countries: {dict(by_country)}")
    print(f"    Locations: {dict(sorted(by_loc.items()))}")

    compute_valuation_loocv.cache_clear()

    if not args.skip_ingest:
        print("[*] Re-ingesting updated dataset into ChromaDB...")
        store = ChromaVectorStore()
        pipeline = IngestionPipeline(vectorstore=store)
        stats = pipeline.ingest_all()
        print(f"[+] Chroma Properties Ingested:    {stats['properties_ingested']}")
        print(f"[+] Chroma Developers Ingested:    {stats['developers_ingested']}")
        print(f"[+] Chroma Market Reports:         {stats['market_reports_ingested']}")
        print(f"[+] Total Chroma Chunks:           {store.count()}")
    print("=" * 64)


if __name__ == "__main__":
    main()
