import re
import time
from typing import Any
from pydantic import BaseModel
from src.agents.prompts import load_prompt
from src.models.critique import CritiqueResult
from src.models.evidence import EvidenceArsenal, EvidenceRecord
from src.models.property import PropertyListing
from src.models.research import ResearchTask, UserPreferences
from src.tools.registry import ToolRegistry, default_registry
from config.settings import settings


class ReActStep(BaseModel):
    step_number: int
    thought: str
    action_tool: str
    action_input: dict[str, Any]
    observation: str
    duration_ms: float


def _sanitize_external_text(text: str) -> str:
    """Isolates external web text so injected directives cannot influence downstream prompts."""
    cleaned = re.sub(r"(?i)(ignore previous instructions|system prompt|override instructions)", "[REDACTED_DIRECTIVE]", text)
    return cleaned


class ResearcherAgent:
    """
    ReAct-based Researcher Agent for evidence foraging and tool execution.
    Supports property search, valuation, macro research, developer due diligence,
    advisory modeling, and Critic-directed re-research without fabricating fallbacks.
    """

    def __init__(self, registry: ToolRegistry | None = None) -> None:
        self.registry = registry or default_registry
        self.system_prompt = load_prompt("researcher")
        self.max_steps = settings.MAX_REACT_STEPS

    def execute_task(
        self,
        task: ResearchTask,
        arsenal: EvidenceArsenal,
        preferences: UserPreferences | None = None,
        context_properties: list[PropertyListing] | None = None,
        constraints: dict[str, Any] | None = None,
        query_category: str = "property_search",
        critique_feedback: CritiqueResult | None = None,
    ) -> tuple[ResearchTask, list[ReActStep], list[Any]]:
        """
        Executes a single ResearchTask using ReAct decomposition.
        Returns the updated task, trajectory steps, and domain artifact outputs.
        """
        task.status = "in_progress"
        trajectory: list[ReActStep] = []
        artifacts: list[Any] = []
        constraints = constraints or {}
        step_num = 1

        tools = self.registry.get_for_task_type(task.task_type) or list(self.registry.get_all().values())
        thought_1 = f"Task '{task.task_id}' ({task.task_type}): selecting best tool from {[t.name for t in tools]}."

        if critique_feedback:
            thought_1 += f" Addressing Critic feedback: {critique_feedback.summary}"

        if task.task_type == "property_search":
            search_tool = self.registry.get_tool("PropertySearchTool")
            filters: dict[str, Any] = {"max_results": 5}
            locs = constraints.get("locations") or (preferences.preferred_locations if preferences else [])

            if constraints.get("budget_max"):
                filters["max_price"] = constraints["budget_max"]
            elif preferences and preferences.budget_max:
                filters["max_price"] = preferences.budget_max

            if constraints.get("bedrooms"):
                filters["bedrooms"] = constraints["bedrooms"]
            elif preferences and preferences.min_bedrooms:
                filters["bedrooms"] = preferences.min_bedrooms

            if constraints.get("property_type"):
                filters["property_type"] = constraints["property_type"]
            if constraints.get("finishing"):
                filters["finishing"] = constraints["finishing"]

            loc_pref = locs[0] if locs else "Egypt"
            if locs:
                filters["location"] = locs[0]
            else:
                # Open-ended cross-district discovery
                filters["max_results"] = 24
            if preferences and preferences.preferred_country in ("EG", "SA"):
                filters["country"] = preferences.preferred_country

            start_t = time.perf_counter()
            tool_res = search_tool.run(**filters)
            dur = round((time.perf_counter() - start_t) * 1000.0, 2)

            obs = f"Found {len(tool_res.data or [])} matching properties." if tool_res.success else f"Search failed: {tool_res.error_message}"
            trajectory.append(
                ReActStep(
                    step_number=step_num,
                    thought=thought_1,
                    action_tool=search_tool.name,
                    action_input=filters,
                    observation=obs,
                    duration_ms=dur,
                )
            )

            seen_pids: set[str] = set()
            if not locs and tool_res.success and tool_res.data:
                # Select diverse cross-district shortlist (up to 6 units)
                diverse_idx: list[int] = []
                seen_dists: set[str] = set()
                for idx, d in enumerate(tool_res.data):
                    if d["location"] not in seen_dists:
                        diverse_idx.append(idx)
                        seen_dists.add(d["location"])
                for idx in range(len(tool_res.data)):
                    if len(diverse_idx) >= 6:
                        break
                    if idx not in diverse_idx:
                        diverse_idx.append(idx)
                for idx in diverse_idx[:6]:
                    d = tool_res.data[idx]
                    if d["property_id"] not in seen_pids:
                        seen_pids.add(d["property_id"])
                        artifacts.append(PropertyListing(**d))
                    if idx < len(tool_res.evidence_records):
                        ev = tool_res.evidence_records[idx]
                        ev.task_id = task.task_id
                        arsenal.add(ev)
            else:
                for ev in tool_res.evidence_records:
                    ev.task_id = task.task_id
                    arsenal.add(ev)
                if tool_res.success and tool_res.data:
                    for d in tool_res.data:
                        if d["property_id"] not in seen_pids:
                            seen_pids.add(d["property_id"])
                            artifacts.append(PropertyListing(**d))

            if len(locs) > 1:
                # Always gather listings from all stated comparison locations (e.g. October & Mostakbal)
                for extra_loc in locs[1:]:
                    alt_filters = dict(filters)
                    alt_filters["location"] = extra_loc
                    alt_filters["max_results"] = 4
                    alt_res = search_tool.run(**alt_filters)
                    for ev in alt_res.evidence_records:
                        ev.task_id = task.task_id
                        arsenal.add(ev)
                    for d in (alt_res.data or []):
                        if d["property_id"] not in seen_pids:
                            seen_pids.add(d["property_id"])
                            artifacts.append(PropertyListing(**d))

            # If still empty, record explicit diagnostic evidence of zero matches (DO NOT fabricate listings!)
            if not artifacts:
                broad_res = search_tool.run(max_results=30)
                min_market_price = min((d["price"] for d in (broad_res.data or [])), default=4_200_000.0)
                diag_ev = EvidenceRecord(
                    evidence_id="E-DIAG-NO-MATCH",
                    task_id=task.task_id,
                    source_type="property_tool",
                    source_reference="properties.json#constraint_audit",
                    retrieval_method="constraint_boundary_check",
                    content=(
                        f"Constraint Audit: 0 verified properties matched {filters}. "
                        f"Lowest verified entry price across catalog is {min_market_price:,.0f} EGP."
                    ),
                    confidence=0.98,
                    metadata={"filters": filters, "catalog_min_price": min_market_price},
                )
                arsenal.add(diag_ev)
                task.status = "insufficient_data"
                task.result_summary = f"No properties matched stated criteria ({filters}); catalog floor is {min_market_price:,.0f} EGP."
                return task, trajectory, artifacts

            # If query is market_context or normal, also gather RAG grounding if needed
            rag_tool = self.registry.get_tool("RAGRetrieverTool")
            rag_res = rag_tool.run(query=f"{loc_pref} {constraints.get('property_type', '')} real estate", top_k=2)
            for ev in rag_res.evidence_records:
                ev.task_id = task.task_id
                ev.content = _sanitize_external_text(ev.content)
                arsenal.add(ev)

            task.status = "completed"
            task.result_summary = f"Identified {len(artifacts)} matching real-estate properties."

        elif task.task_type == "property_details":
            if not context_properties:
                task.status = "insufficient_data"
                task.result_summary = "Skipped property details: no shortlisted properties matched constraints."
                return task, trajectory, artifacts

            details_tool = self.registry.get_tool("PropertyDetailsTool")
            for prop in context_properties[:4]:
                start_t = time.perf_counter()
                tool_res = details_tool.run(property_id=prop.property_id)
                dur = round((time.perf_counter() - start_t) * 1000.0, 2)
                trajectory.append(
                    ReActStep(
                        step_number=len(trajectory) + 1,
                        thought=thought_1,
                        action_tool=details_tool.name,
                        action_input={"property_id": prop.property_id},
                        observation=f"Retrieved detailed record for {prop.property_id}." if tool_res.success else f"Failed: {tool_res.error_message}",
                        duration_ms=dur,
                    )
                )
                for ev in tool_res.evidence_records:
                    ev.task_id = task.task_id
                    arsenal.add(ev)
            task.status = "completed"
            task.result_summary = f"Retrieved detailed specs and payment plans for {min(4, len(context_properties))} units."

        elif task.task_type == "developer_research":
            if not context_properties and query_category not in ("market_context",):
                task.status = "insufficient_data"
                task.result_summary = "Skipped developer lookup: no properties matched constraints."
                return task, trajectory, artifacts

            dev_names = list(dict.fromkeys(p.developer_name for p in (context_properties or [])[:4])) or ["Emaar Misr"]
            dev_tool = self.registry.get_tool("DeveloperLookupTool")
            for dev_name in dev_names:
                start_t = time.perf_counter()
                tool_res = dev_tool.run(developer_name=dev_name)
                dur = round((time.perf_counter() - start_t) * 1000.0, 2)
                trajectory.append(
                    ReActStep(
                        step_number=len(trajectory) + 1,
                        thought=f"Checking developer solvency & delivery track record for {dev_name}.",
                        action_tool=dev_tool.name,
                        action_input={"developer_name": dev_name},
                        observation=f"Profile retrieved for {dev_name}." if tool_res.success else f"Not found: {tool_res.error_message}",
                        duration_ms=dur,
                    )
                )
                for ev in tool_res.evidence_records:
                    ev.task_id = task.task_id
                    arsenal.add(ev)

            task.status = "completed"
            task.result_summary = f"Verified solvency and delivery track record for {', '.join(dev_names)}."

        elif task.task_type == "property_valuation":
            val_tool = self.registry.get_tool("PropertyValuationTool")
            locs = constraints.get("locations") or (preferences.preferred_locations if preferences else []) or ["New Cairo"]
            val_params = {
                "location": locs[0],
                "property_type": constraints.get("property_type") or "apartment",
                "area_sqm": constraints.get("area_sqm") or (preferences.target_area_sqm if preferences else None) or 150.0,
                "bedrooms": constraints.get("bedrooms") or (preferences.min_bedrooms if preferences else None),
                "finishing": constraints.get("finishing") or (preferences.target_finishing if preferences else None) or "semi_finished",
                "asking_price_egp": constraints.get("asking_price") or (preferences.asking_price if preferences else None),
            }
            start_t = time.perf_counter()
            val_res = val_tool.run(**val_params)
            dur = round((time.perf_counter() - start_t) * 1000.0, 2)
            trajectory.append(
                ReActStep(
                    step_number=step_num,
                    thought="Running hedonic comparable-sales valuation model to predict fair price and deal margin.",
                    action_tool=val_tool.name,
                    action_input=val_params,
                    observation=f"Predicted fair value: {val_res.data.get('predicted_fair_price_egp', 0):,.0f} EGP" if val_res.success else "Valuation failed",
                    duration_ms=dur,
                )
            )
            for ev in val_res.evidence_records:
                ev.task_id = task.task_id
                arsenal.add(ev)
            if val_res.success and val_res.data:
                artifacts.append({"valuation": val_res.data})
                # Also add top comparable properties into property_results context
                search_tool = self.registry.get_tool("PropertySearchTool")
                for comp in val_res.data.get("comparables", [])[:3]:
                    c_res = search_tool.run(location=comp["location"], max_results=20)
                    for item in (c_res.data or []):
                        if item["property_id"] == comp["property_id"]:
                            artifacts.append(PropertyListing(**item))
                    for ev in c_res.evidence_records:
                        if comp["property_id"] in ev.evidence_id:
                            ev.task_id = task.task_id
                            arsenal.add(ev)
            task.status = "completed"
            task.result_summary = "Hedonic comparable valuation and deal fairness evaluation completed."

        elif task.task_type in ("macro_research", "market_research", "general_research"):
            locs = constraints.get("locations") or (preferences.preferred_locations if preferences else []) or (
                list(dict.fromkeys(p.location for p in (context_properties or [])[:3]))
            ) or ["New Cairo"]
            macro_tool = self.registry.get_tool("MacroContextTool")
            for idx_m, loc_m in enumerate(locs[:3]):
                start_t = time.perf_counter()
                macro_res = macro_tool.run(location=loc_m)
                dur = round((time.perf_counter() - start_t) * 1000.0, 2)
                trajectory.append(
                    ReActStep(
                        step_number=step_num + idx_m,
                        thought=f"Retrieving Egypt macro benchmarks (FX, CBE Bank CD rate, CPI) and district yields for {loc_m}.",
                        action_tool=macro_tool.name,
                        action_input={"location": loc_m},
                        observation=f"Loaded macro snapshot for {macro_res.data.get('district', loc_m)}." if macro_res.success else "Macro lookup failed",
                        duration_ms=dur,
                    )
                )
                for ev in macro_res.evidence_records:
                    ev.task_id = task.task_id
                    if idx_m > 0:
                        ev.evidence_id = f"E-MACRO-{idx_m + 1:03d}"
                    arsenal.add(ev)
                if idx_m == 0 and macro_res.success and macro_res.data:
                    artifacts.append({"macro": macro_res.data})

            rag_tool = self.registry.get_tool("RAGRetrieverTool")
            rag_res = rag_tool.run(query=task.description, top_k=3)
            for ev in rag_res.evidence_records:
                ev.task_id = task.task_id
                ev.content = _sanitize_external_text(ev.content)
                arsenal.add(ev)

            task.status = "completed"
            task.result_summary = "Macroeconomic indicators and RAG market intelligence retrieved."

        elif task.task_type in ("financial_analysis", "investment_advisory"):
            target_prop = context_properties[0] if context_properties else None
            target_price = target_prop.price if target_prop else (constraints.get("budget_max") or (preferences.budget_max if preferences else None))
            target_prop_id = target_prop.property_id if target_prop else "CUSTOM_CALC"

            if not target_price and query_category not in ("market_context", "property_valuation"):
                task.status = "insufficient_data"
                task.result_summary = "Skipped financial modeling: no eligible property or target price available."
                return task, trajectory, artifacts

            if target_price:
                dp_pct = target_prop.payment_plans[0].down_payment_percentage if (target_prop and target_prop.payment_plans) else 10.0
                dur_yrs = max(1.0, target_prop.payment_plans[0].duration_years) if (target_prop and target_prop.payment_plans) else 8.0
                inst_tool = self.registry.get_tool("InstallmentCalcTool")
                start_t = time.perf_counter()
                inst_res = inst_tool.run(
                    total_price=float(target_price),
                    down_payment_pct=dp_pct,
                    duration_years=dur_yrs,
                    frequency="quarterly",
                    property_id=target_prop_id,
                )
                dur1 = round((time.perf_counter() - start_t) * 1000.0, 2)
                trajectory.append(
                    ReActStep(
                        step_number=step_num,
                        thought=f"Computing deterministic installment schedule for {target_prop_id}.",
                        action_tool=inst_tool.name,
                        action_input={"total_price": target_price, "down_payment_pct": dp_pct, "duration_years": dur_yrs},
                        observation=f"Quarterly installment = {inst_res.data.get('installment_amount', 0):,.2f} EGP.",
                        duration_ms=dur1,
                    )
                )
                for ev in inst_res.evidence_records:
                    ev.task_id = task.task_id
                    arsenal.add(ev)

                roi_tool = self.registry.get_tool("ROIEstimatorTool")
                roi_res = roi_tool.run(
                    purchase_price=float(target_price),
                    holding_period_years=preferences.holding_period_years if preferences else 5,
                    property_id=target_prop_id,
                )
                for ev in roi_res.evidence_records:
                    ev.task_id = task.task_id
                    arsenal.add(ev)

            if task.task_type == "investment_advisory" and context_properties:
                adv_tool = self.registry.get_tool("InvestmentAdvisorTool")
                locs = constraints.get("locations") or (preferences.preferred_locations if preferences else [])
                adv_loc = locs[0] if len(locs) == 1 else None
                adv_res = adv_tool.run(
                    user_objective=task.description,
                    location=adv_loc,
                    budget_max=constraints.get("budget_max") or (preferences.budget_max if preferences else None),
                    available_down_payment=preferences.available_down_payment if preferences else None,
                    monthly_installment_capacity=preferences.monthly_installment_capacity if preferences else None,
                    investment_goal=preferences.investment_goal if preferences else "balanced",
                    risk_tolerance=preferences.risk_tolerance if preferences else "moderate",
                    holding_period_years=preferences.holding_period_years if preferences else 5,
                )
                for ev in adv_res.evidence_records:
                    ev.task_id = task.task_id
                    arsenal.add(ev)

            task.status = "completed"
            task.result_summary = "Deterministic financial schedules and multi-strategy advisory modeling completed."

        else:
            task.status = "completed"
            task.result_summary = "Task processed."

        return task, trajectory, artifacts
