import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, HTTPException
from src.agents.critic import CriticAgent
from src.agents.writer import WriterAgent
from src.api.schemas import FeedbackRequest, ResearchRequest, ResearchResponse, ReviseReportRequest
from src.models.report import FinalReport
from src.models.research import UserPreferences
from src.models.state import GraphState
from src.graph.workflow import build_workflow

router = APIRouter(prefix="/research", tags=["Research"])

_research_store: dict[str, GraphState] = {}
_workflow = build_workflow()
_writer = WriterAgent()
_critic = CriticAgent()


def _to_response(research_id: str, state: GraphState) -> ResearchResponse:
    return ResearchResponse(
        research_id=research_id,
        status=state.phase.value,
        query_intent=state.query_intent,
        final_report=state.final_report,
        critique=state.critique,
        valuation_results=state.valuation_results,
        macro_context=state.macro_context,
        advisory_result=state.advisory_result,
        evidence_count=len(state.evidence_arsenal.records),
        trajectory=state.agent_trajectory,
        user_feedback=state.user_feedback,
    )


@router.post("", response_model=ResearchResponse)
def trigger_research(req: ResearchRequest) -> ResearchResponse:
    research_id = f"RES_{uuid.uuid4().hex[:8].upper()}"

    initial_state = GraphState(
        user_query=req.query,
        session_id=req.session_id or "default",
        user_preferences=req.preferences or UserPreferences(),
    )

    final_output = _workflow.invoke(initial_state)
    final_state = GraphState(**final_output) if isinstance(final_output, dict) else final_output
    _research_store[research_id] = final_state
    return _to_response(research_id, final_state)


@router.get("/{research_id}", response_model=ResearchResponse)
def get_research_status(research_id: str) -> ResearchResponse:
    state = _research_store.get(research_id)
    if not state:
        raise HTTPException(status_code=404, detail="Research session not found.")
    return _to_response(research_id, state)


@router.post("/{research_id}/revise", response_model=ResearchResponse)
def revise_report_with_critique(research_id: str, req: ReviseReportRequest) -> ResearchResponse:
    """Human-in-the-Loop endpoint: updates edited sections and re-runs 7-point Critic audit."""
    state = _research_store.get(research_id)
    if not state:
        raise HTTPException(status_code=404, detail="Research session not found.")

    state.human_edits.update(req.section_edits)
    draft_num = (state.draft_report.draft_number + 1) if state.draft_report else 2
    revised_draft = _writer.write_draft(
        query=state.user_query,
        plan=state.research_plan,
        arsenal=state.evidence_arsenal,
        properties=state.property_results,
        financials=state.financial_results,
        preferences=state.user_preferences,
        draft_number=draft_num,
        valuations=state.valuation_results,
        macro_context=state.macro_context,
        advisory_result=state.advisory_result,
        human_edits=state.human_edits,
    )
    state.draft_report = revised_draft

    if state.research_plan:
        critique_res = _critic.critique(
            draft=revised_draft,
            arsenal=state.evidence_arsenal,
            plan=state.research_plan,
            preferences=state.user_preferences,
            properties=state.property_results,
            financial_results=state.financial_results,
            valuation_results=state.valuation_results,
            advisory_result=state.advisory_result,
        )
        state.critique = critique_res
        state.critique_history.append(critique_res)

    if state.final_report:
        state.final_report = FinalReport(
            report_id=state.final_report.report_id,
            query=state.final_report.query,
            sections=revised_draft.sections,
            evidence_arsenal=state.evidence_arsenal,
            human_edited=True,
            metadata={
                **state.final_report.metadata,
                "critic_score": state.critique.overall_score if state.critique else 1.0,
                "human_edited": True,
            },
        )

    _research_store[research_id] = state
    return _to_response(research_id, state)


@router.post("/{research_id}/feedback", response_model=ResearchResponse)
def submit_research_feedback(research_id: str, req: FeedbackRequest) -> ResearchResponse:
    """Captures user feedback and rating on the advisory/report output."""
    state = _research_store.get(research_id)
    if not state:
        raise HTTPException(status_code=404, detail="Research session not found.")

    state.user_feedback.append({
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "rating": req.rating,
        "helpful": req.helpful,
        "comment": req.comment.strip(),
        "category": req.category,
    })
    _research_store[research_id] = state
    return _to_response(research_id, state)


@router.get("/{research_id}/evidence")
def get_research_evidence(research_id: str) -> dict:
    state = _research_store.get(research_id)
    if not state:
        raise HTTPException(status_code=404, detail="Research session not found.")
    return state.evidence_arsenal.model_dump()
