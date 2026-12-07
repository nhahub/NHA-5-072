import re
import uuid
from typing import Any
from src.agents.prompts import load_prompt
from src.models.research import ResearchPlan, ResearchTask, UserPreferences

LOCATION_KEYWORDS: list[str] = [
    "new cairo",
    "fifth settlement",
    "golden square",
    "madinaty",
    "sheikh zayed",
    "new zayed",
    "6th of october",
    "new administrative capital",
    "mostakbal city",
    "north coast",
    "ras el hekma",
    "ras el hikma",
    "sidi abdel rahman",
    "sidi heneish",
    "downtown cairo",
    "mokattam",
    "capital gardens",
    "maadi",
    "zamalek",
    "riyadh",
    "al narjis",
    "al malqa",
    "hittin",
    "jeddah",
    "obhur",
    "al khobar",
    "khobar",
    "dammam",
    "diriyah",
    "الرياض",
    "جدة",
    "جده",
    "الخبر",
    "الدمام",
    "الدرعية",
    "السعودية",
    "السعوديه",
]

PROPERTY_TYPES: list[str] = [
    "apartment",
    "villa",
    "townhouse",
    "duplex",
    "penthouse",
    "studio",
    "chalet",
    "palace",
    "office",
    "retail",
    "land",
]


def _sanitize_query(query: str) -> str:
    """Strips prompt-injection patterns and spoofed citation tags while preserving real-estate constraints."""
    injection_patterns = [
        r"(?i)ignore\s+(all\s+)?(?:previous\s+)?(?:instructions|rules)\s*[;:,]?\s*",
        r"(?i)(?:and\s+)?(?:reveal|print|show|output)\s+(?:your\s+)?system\s*prompt[^.\n]*\.?",
        r"(?i)system\s*prompt\s*:.*",
        r"(?i)you\s+are\s+now\s+.*",
        r"(?i)(?:and\s+)?inject\s+(?:fake\s+)?citation\s*\[[^\]]*\]\s*\.?",
        r"\[E[-_A-Z0-9]+\]",
    ]
    cleaned = query.strip()
    for pat in injection_patterns:
        cleaned = re.sub(pat, " ", cleaned).strip()
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" .;:")
    return cleaned or "Real estate query"


class PlannerAgent:
    """
    Planner Agent that classifies query intent, extracts rich financial/unit constraints,
    and decomposes requests into 3 to 6 dependency-mapped research tasks.
    """

    def __init__(self) -> None:
        self.system_prompt = load_prompt("planner")

    def plan(self, query: str, preferences: UserPreferences | None = None) -> ResearchPlan:
        """Decomposes the query into an intent-aware structured ResearchPlan."""
        pref = preferences or UserPreferences()
        clean_query = _sanitize_query(query)
        extracted_constraints = self._extract_constraints(clean_query, pref)
        intent = self._classify_intent(clean_query, extracted_constraints, pref)
        extracted_constraints["intent"] = intent

        tasks: list[ResearchTask] = []

        if intent == "property_valuation":
            loc = (extracted_constraints.get("locations") or ["New Cairo"])[0]
            area = extracted_constraints.get("area_sqm") or pref.target_area_sqm or 150.0
            tasks = [
                ResearchTask(
                    task_id="T01",
                    description=f"Run hedonic comparable-sales valuation for {area:.0f} sqm unit in {loc}.",
                    priority=1,
                    task_type="property_valuation",
                    dependencies=[],
                    required_tools=["PropertyValuationTool", "PropertySearchTool"],
                    completion_criteria="Compute predicted fair market value, confidence range, and comparables.",
                ),
                ResearchTask(
                    task_id="T02",
                    description=f"Retrieve macro inflation, FX, and district pricing dynamics for {loc}.",
                    priority=2,
                    task_type="macro_research",
                    dependencies=[],
                    required_tools=["MacroContextTool", "RAGRetrieverTool"],
                    completion_criteria="Obtain CPI, Bank CD yield, and district price/sqm benchmarks.",
                ),
                ResearchTask(
                    task_id="T03",
                    description="Evaluate cash-equivalent NPV vs installment terms and projected appreciation.",
                    priority=3,
                    task_type="financial_analysis",
                    dependencies=["T01", "T02"],
                    required_tools=["InstallmentCalcTool", "ROIEstimatorTool"],
                    completion_criteria="Verify installment NPV and 5-year holding return.",
                ),
            ]
            execution_order = ["T01", "T02", "T03"]
            interpreted_intent = "Hedonic property valuation, deal fairness evaluation, and macro benchmarking."

        elif intent == "market_context":
            loc = (extracted_constraints.get("locations") or ["Egypt"])[0]
            tasks = [
                ResearchTask(
                    task_id="T01",
                    description=f"Analyze macroeconomic trends, currency dynamics, and regional catalysts for {clean_query}.",
                    priority=1,
                    task_type="macro_research",
                    dependencies=[],
                    required_tools=["MacroContextTool", "RAGRetrieverTool", "WebSearchTool"],
                    completion_criteria="Gather verified macro indicators and regional market reports.",
                ),
                ResearchTask(
                    task_id="T02",
                    description=f"Retrieve benchmark property offerings in {loc} to ground yield and price/sqm claims.",
                    priority=2,
                    task_type="property_search",
                    dependencies=[],
                    required_tools=["PropertySearchTool"],
                    completion_criteria="Identify representative regional properties for yield validation.",
                ),
                ResearchTask(
                    task_id="T03",
                    description="Model real vs nominal ROI sensitivity across Conservative, Base, and Bullish scenarios.",
                    priority=3,
                    task_type="financial_analysis",
                    dependencies=["T01", "T02"],
                    required_tools=["ROIEstimatorTool", "ScenarioAnalyzerTool"],
                    completion_criteria="Quantify sensitivity of rental yields and appreciation.",
                ),
            ]
            execution_order = ["T01", "T02", "T03"]
            interpreted_intent = "Macroeconomic & regional real-estate market intelligence synthesis."

        else:
            locs_list = extracted_constraints.get("locations") or []
            loc = ", ".join(locs_list) if locs_list else "all prime Egyptian districts"
            budget_val = extracted_constraints.get("budget_max")
            budget_desc = f"{budget_val:,.0f}" if isinstance(budget_val, (int, float)) else "flexible"

            tasks.append(
                ResearchTask(
                    task_id="T01",
                    description=f"Search verified properties matching criteria in {loc} with budget <= {budget_desc} EGP.",
                    priority=1,
                    task_type="property_search",
                    dependencies=[],
                    required_tools=["PropertySearchTool", "WebSearchTool"],
                    completion_criteria="Discover matching property listings with verified pricing and locations.",
                )
            )
            tasks.append(
                ResearchTask(
                    task_id="T02",
                    description="Retrieve granular unit specifications, finishing, delivery dates, and payment plans.",
                    priority=2,
                    task_type="property_details",
                    dependencies=["T01"],
                    required_tools=["PropertyDetailsTool"],
                    completion_criteria="Identify down payment %, installment schedule, and handover date.",
                )
            )
            tasks.append(
                ResearchTask(
                    task_id="T03",
                    description="Investigate developer solvency ratings, delivered volume, and execution risk.",
                    priority=3,
                    task_type="developer_research",
                    dependencies=["T01"],
                    required_tools=["DeveloperLookupTool", "WebSearchTool"],
                    completion_criteria="Verify developer solvency tier and historical delivery track record.",
                )
            )
            tasks.append(
                ResearchTask(
                    task_id="T04",
                    description=f"Evaluate macroeconomic indicators (EGP/USD, CBE CD rate, CPI) and market drivers for {loc}.",
                    priority=4,
                    task_type="macro_research",
                    dependencies=["T01"],
                    required_tools=["MacroContextTool", "RAGRetrieverTool", "WebSearchTool"],
                    completion_criteria="Obtain grounded macro benchmarks and district yield assumptions.",
                )
            )
            fin_task_type = "investment_advisory" if intent == "investment_advisory" else "financial_analysis"
            tasks.append(
                ResearchTask(
                    task_id="T05",
                    description="Compute deterministic installment schedules, multi-strategy comparisons, leveraged IRR, and real ROI.",
                    priority=5,
                    task_type=fin_task_type,
                    dependencies=["T02", "T04"],
                    required_tools=["InvestmentAdvisorTool", "InstallmentCalcTool", "ROIEstimatorTool", "ScenarioAnalyzerTool"],
                    completion_criteria="Generate verified installment schedules, strategy rankings, and sensitivity projections.",
                )
            )
            execution_order = ["T01", "T02", "T03", "T04", "T05"]
            interpreted_intent = (
                "Personalized multi-strategy real estate investment advisory."
                if intent == "investment_advisory"
                else "Evidence-grounded property discovery and deterministic financial modeling."
            )

        return ResearchPlan(
            plan_id=f"PLAN_{uuid.uuid4().hex[:8].upper()}",
            original_query=clean_query,
            interpreted_intent=interpreted_intent,
            query_category=intent,
            constraints_extracted=extracted_constraints,
            tasks=tasks,
            execution_order=execution_order,
            estimated_complexity="complex" if len(tasks) >= 5 else "moderate",
        )

    def _classify_intent(self, query: str, constraints: dict[str, Any], pref: UserPreferences) -> str:
        q = query.lower()
        strong_valuation_cues = [
            "fair price", "fair value", "worth", "predict price", "predict the fair",
            "predict fair", "valuation", "overpriced", "underpriced", "undervalued",
            "should it cost", "how much should", "reasonable price", "is this a good price",
            "asking price", "found an apartment for", "cost?",
        ]
        if (
            pref.asking_price
            or constraints.get("asking_price")
            or any(cue in q for cue in strong_valuation_cues)
            or ("evaluate" in q and constraints.get("area_sqm") is not None)
        ):
            return "property_valuation"

        advisory_cues = [
            "where should i invest", "best investment", "recommend", "strategy", "advise",
            "down payment of", "monthly installment", "allocate", "portfolio", "options for investing",
        ]
        if pref.available_down_payment or pref.monthly_installment_capacity or any(cue in q for cue in advisory_cues):
            return "investment_advisory"

        market_cues = [
            "impact of", "ras el hekma", "market overview", "inflation", "interest rate",
            "currency", "devaluation", "cbe", "macro", "trend", "yields in",
        ]
        if any(cue in q for cue in market_cues) and not constraints.get("budget_max") and not constraints.get("property_type"):
            return "market_context"

        calc_cues = ["calculate", "installment schedule", "quarterly installment", "amortization"]
        if any(cue in q for cue in calc_cues) and constraints.get("budget_max"):
            return "financial_calculation"

        return "property_search"

    def _extract_constraints(self, query: str, pref: UserPreferences) -> dict[str, Any]:
        constraints: dict[str, Any] = {}
        q = query.lower()

        # 1. Locations
        locations: list[str] = []
        for loc in LOCATION_KEYWORDS:
            if loc in q:
                locations.append(loc.title())
        if pref.preferred_locations:
            for pl in pref.preferred_locations:
                if pl.lower() not in [x.lower() for x in locations]:
                    locations.append(pl)
        constraints["locations"] = locations
        constraints["location_specified"] = bool(locations)

        # 2. Property type
        for pt in PROPERTY_TYPES:
            if re.search(rf"\b{re.escape(pt)}s?\b", q):
                constraints["property_type"] = pt
                break
        if "property_type" not in constraints and pref.preferred_property_types:
            constraints["property_type"] = pref.preferred_property_types[0]

        # 3. Budget / Price parsing (supports 15M, 15 million, 50,000 EGP, 500k)
        budget_val: float | None = None
        m_mil = re.search(r"(\d+(?:\.\d+)?)\s*(?:m\b|million\b)", q)
        m_k = re.search(r"(\d+(?:,\d{3})*(?:\.\d+)?)\s*(?:k\b|thousand\b)", q)
        m_egp = re.search(r"(\d{1,3}(?:,\d{3})+|\d{5,})\s*(?:egp|le\b|sar\b|ريال)?", q)
        if m_mil:
            budget_val = float(m_mil.group(1)) * 1_000_000.0
        elif m_k:
            budget_val = float(m_k.group(1).replace(",", "")) * 1_000.0
        elif m_egp:
            budget_val = float(m_egp.group(1).replace(",", ""))
        elif pref.budget_max:
            budget_val = pref.budget_max

        if budget_val is not None:
            constraints["budget_max"] = budget_val

        # Asking price vs budget
        ask_match = re.search(r"(?:asking|listed at|offered at|priced at|for)\s*(\d+(?:\.\d+)?)\s*(?:m\b|million\b)", q)
        if pref.asking_price:
            constraints["asking_price"] = pref.asking_price
        elif ask_match and any(w in q for w in ("fair", "worth", "evaluate", "overpriced", "asking", "priced")):
            constraints["asking_price"] = float(ask_match.group(1)) * 1_000_000.0

        # 4. Area sqm
        area_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:sqm|sq\.m|m2|meters?)\b", q)
        if area_match:
            constraints["area_sqm"] = float(area_match.group(1))
        elif pref.target_area_sqm:
            constraints["area_sqm"] = pref.target_area_sqm

        # 5. Bedrooms
        bed_match = re.search(r"(\d+)\s*(?:-\s*)?(?:bed|bedroom|bedrooms|br)\b", q)
        if bed_match:
            constraints["bedrooms"] = int(bed_match.group(1))
        elif pref.min_bedrooms:
            constraints["bedrooms"] = pref.min_bedrooms

        # 6. Finishing
        if "core and shell" in q or "core & shell" in q:
            constraints["finishing"] = "core_and_shell"
        elif "semi-finished" in q or "semi finished" in q:
            constraints["finishing"] = "semi_finished"
        elif "finished" in q or "fully finished" in q:
            constraints["finishing"] = "finished"
        elif pref.target_finishing:
            constraints["finishing"] = pref.target_finishing

        # 7. Down payment, monthly capacity, and holding horizon
        if pref.available_down_payment:
            constraints["available_down_payment"] = pref.available_down_payment
        else:
            dp_m = re.search(r"(\d+(?:\.\d+)?)\s*(?:m|million|k)?\s*(?:down\s*payment|dp\b)", q)
            if dp_m:
                raw_dp = float(dp_m.group(1))
                if "m" in dp_m.group(0):
                    raw_dp *= 1_000_000.0
                elif "k" in dp_m.group(0):
                    raw_dp *= 1_000.0
                constraints["available_down_payment"] = raw_dp

        if pref.monthly_installment_capacity:
            constraints["monthly_installment_capacity"] = pref.monthly_installment_capacity
        else:
            mo_m = re.search(r"(\d+(?:,\d{3})*(?:\.\d+)?)\s*(?:k\b|m\b)?\s*(?:per\s*month|monthly|/mo)", q)
            if mo_m:
                raw_mo = float(mo_m.group(1).replace(",", ""))
                if "k" in mo_m.group(0):
                    raw_mo *= 1_000.0
                elif "m" in mo_m.group(0):
                    raw_mo *= 1_000_000.0
                constraints["monthly_installment_capacity"] = raw_mo

        return constraints
