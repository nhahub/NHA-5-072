import json
from pathlib import Path
from typing import Any
from config.settings import settings
from src.rag.vectorstore import ChromaVectorStore


class IngestionPipeline:
    """Ingests raw property, developer, market report, and macro benchmark datasets into Chroma."""

    def __init__(self, vectorstore: ChromaVectorStore | None = None) -> None:
        self.vectorstore = vectorstore or ChromaVectorStore()

    def ingest_all(self, raw_dir: Path | None = None) -> dict[str, int]:
        target_dir = raw_dir or settings.RAW_DATA_DIR
        stats = {
            "properties_ingested": self.ingest_properties(target_dir / "properties.json"),
            "developers_ingested": self.ingest_developers(target_dir / "developers.json"),
            "market_reports_ingested": self.ingest_market_reports(target_dir / "market_reports.json"),
            "macro_benchmarks_ingested": self.ingest_macro_indicators(target_dir / "macro_indicators.json"),
        }
        return stats

    def ingest_properties(self, filepath: Path) -> int:
        if not filepath.exists():
            return 0
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)

        ids, docs, metas = [], [], []
        for p in data:
            doc_id = f"doc_prop_{p['property_id']}"
            cur = p.get("currency", "EGP")
            ctry = p.get("country", "EG")
            content = (
                f"Project ({ctry}): {p['project_name']} | Developer: {p['developer_name']} | Type: {p['property_type']} | "
                f"Location: {p['location']} ({p.get('sub_location') or 'Central'}) | Area: {p['area_sqm']} sqm | "
                f"Bedrooms: {p.get('bedrooms')} | Finishing: {p.get('finishing') or 'N/A'} | Price: {p['price']:,.0f} {cur} | "
                f"Price/sqm: {p['price_per_sqm']:,.0f} {cur} | Delivery: {p.get('delivery_date')} | "
                f"Description: {p.get('description', '')} | Amenities: {', '.join(p.get('amenities', []))}."
            )
            meta: dict[str, Any] = {
                "doc_type": "property",
                "country": str(ctry),
                "currency": str(cur),
                "property_id": str(p["property_id"]),
                "project_name": str(p["project_name"]),
                "developer_name": str(p["developer_name"]),
                "location": str(p["location"]),
                "property_type": str(p["property_type"]),
                "price": float(p["price"]),
                "area_sqm": float(p["area_sqm"]),
                "bedrooms": int(p.get("bedrooms") or 0),
            }
            ids.append(doc_id)
            docs.append(content)
            metas.append(meta)

        if ids:
            self.vectorstore.add_documents(ids, docs, metas)
        return len(ids)

    def ingest_developers(self, filepath: Path) -> int:
        if not filepath.exists():
            return 0
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)

        ids, docs, metas = [], [], []
        for d in data:
            doc_id = f"doc_dev_{d['developer_id']}"
            content = (
                f"Developer: {d['name']} | Established: {d.get('established_year')} | HQ: {d.get('headquarters')} | "
                f"Total Delivered Units: {d.get('total_delivered_units')} | Rating: {d.get('financial_solvency_rating')} | "
                f"Notable Projects: {', '.join(d.get('notable_projects', []))} | "
                f"Reputation & Track Record: {d.get('reputation_notes')}."
            )
            meta = {
                "doc_type": "developer",
                "developer_id": str(d["developer_id"]),
                "developer_name": str(d["name"]),
                "rating": str(d.get("financial_solvency_rating") or "N/A"),
            }
            ids.append(doc_id)
            docs.append(content)
            metas.append(meta)

        if ids:
            self.vectorstore.add_documents(ids, docs, metas)
        return len(ids)

    def ingest_market_reports(self, filepath: Path) -> int:
        if not filepath.exists():
            return 0
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)

        ids, docs, metas = [], [], []
        for r in data:
            doc_id = f"doc_mkt_{r['report_id']}"
            content = (
                f"Title: {r['title']} | Region: {r['region']} | Date: {r['publication_date']} | "
                f"Source: {r['source']} | Summary: {r.get('summary', '')} | Content: {r['content']}"
            )
            meta = {
                "doc_type": "market_report",
                "report_id": str(r["report_id"]),
                "region": str(r["region"]),
                "publication_date": str(r["publication_date"]),
                "source": str(r["source"]),
            }
            ids.append(doc_id)
            docs.append(content)
            metas.append(meta)

        if ids:
            self.vectorstore.add_documents(ids, docs, metas)
        return len(ids)

    def ingest_macro_indicators(self, filepath: Path) -> int:
        if not filepath.exists():
            return 0
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)

        macro = data.get("macro_indicators", {})
        as_of = data.get("as_of_date", "2026-Q1")
        ids, docs, metas = [], [], []

        ids.append("doc_macro_national")
        docs.append(
            f"Egypt Macro Indicators ({as_of}): EGP/USD spot ~{macro.get('egp_per_usd')} EGP, "
            f"expected EGP depreciation {macro.get('expected_annual_egp_depreciation_vs_usd', 0)*100:.1f}%/yr, "
            f"CBE deposit rate {macro.get('cbe_overnight_deposit_rate', 0)*100:.2f}%, "
            f"Bank CD benchmark yield {macro.get('bank_cd_benchmark_annual_yield', 0)*100:.1f}%, "
            f"Headline CPI inflation {macro.get('headline_cpi_inflation_annual', 0)*100:.1f}%, "
            f"Construction cost inflation {macro.get('construction_cost_inflation_annual', 0)*100:.1f}%, "
            f"Resale cash discount {macro.get('resale_cash_discount_typical_pct', 0)*100:.0f}%."
        )
        metas.append({
            "doc_type": "macro_benchmark",
            "region": "Egypt National",
            "as_of_date": as_of,
        })

        sa_macro = data.get("saudi_macro_indicators", {})
        if sa_macro:
            ids.append("doc_macro_ksa_national")
            docs.append(
                f"Saudi Arabia Macro Indicators ({as_of}): SAR/USD pegged at {sa_macro.get('sar_per_usd', 3.75)} SAR, "
                f"SAMA repo {sa_macro.get('sama_repo_rate', 0)*100:.2f}%, Bank deposit benchmark {sa_macro.get('bank_deposit_benchmark_annual_yield', 0)*100:.1f}%, "
                f"Headline CPI inflation {sa_macro.get('headline_cpi_inflation_annual', 0)*100:.1f}%."
            )
            metas.append({
                "doc_type": "macro_benchmark",
                "region": "Saudi Arabia National",
                "as_of_date": as_of,
            })

        for district, info in data.get("district_benchmarks", {}).items():
            doc_id = f"doc_macro_{district.lower().replace(' ', '_').replace('/', '_')}"
            drivers = "; ".join(info.get("macro_drivers", []))
            cur = info.get("currency", "EGP")
            med = info.get("median_price_per_sqm", info.get("median_price_per_sqm_egp", 0))
            docs.append(
                f"District Macro Benchmark - {district} ({as_of}): "
                f"Median price/sqm {med:,.0f} {cur}, "
                f"Nominal appreciation {info.get('annual_nominal_appreciation', 0)*100:.1f}%/yr, "
                f"Default gross rental yield {info.get('default_gross_rental_yield', 0)*100:.1f}%, "
                f"Liquidity score {info.get('liquidity_score', 0):.2f}. Drivers: {drivers}."
            )
            ids.append(doc_id)
            metas.append({
                "doc_type": "macro_benchmark",
                "country": info.get("country", "EG"),
                "region": district,
                "as_of_date": as_of,
            })

        if ids:
            self.vectorstore.add_documents(ids, docs, metas)
        return len(ids)
