import json
from typing import Any
from fastapi import APIRouter
from config.settings import settings
from src.engine.macro import load_macro_data
from src.engine.valuation import compute_valuation_loocv

router = APIRouter(prefix="/benchmarks", tags=["Benchmarks"])


@router.get("/summary")
def get_benchmarks_summary() -> dict[str, Any]:
    """Return measured RAGAS evaluation results, ablation telemetry, LOOCV valuation, and district macro curves."""
    docs_dir = settings.BASE_DIR / "docs"
    eval_path = docs_dir / "evaluation_report.json"
    ablation_path = docs_dir / "ablation_report.json"

    evaluation = json.loads(eval_path.read_text(encoding="utf-8")) if eval_path.exists() else {}
    ablation = json.loads(ablation_path.read_text(encoding="utf-8")) if ablation_path.exists() else []
    macro = load_macro_data()
    loocv = evaluation.get("valuation_loocv") or compute_valuation_loocv()

    return {
        "evaluation": evaluation,
        "ablation": ablation,
        "macro": macro,
        "valuation_loocv": loocv,
    }
