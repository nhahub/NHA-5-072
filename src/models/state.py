from enum import Enum
from typing import Any
from pydantic import BaseModel, Field
from src.models.evidence import EvidenceArsenal
from src.models.research import ResearchPlan, UserPreferences
from src.models.property import PropertyListing
from src.models.financial import (
    FinancialAnalysis,
    PropertyValuationResult,
    MacroContextSnapshot,
    FinancialAdvisorResult,
)
from src.models.report import DraftReport, FinalReport
from src.models.critique import CritiqueResult


class WorkflowPhase(str, Enum):
    PLANNING = "planning"
    RESEARCHING = "researching"
    ANALYZING = "analyzing"
    ADVISING = "advising"
    WRITING = "writing"
    CRITIQUING = "critiquing"
    COMPLETE = "complete"
    FAILED = "failed"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"


class GraphState(BaseModel):
    """Central typed state schema for the LangGraph multi-agent workflow."""

    # --- User Request & Session ---
    user_query: str
    session_id: str = "default_session"
    user_preferences: UserPreferences = Field(default_factory=UserPreferences)
    query_intent: str = "property_investment"

    # --- Bounded Autonomy & Control ---
    phase: WorkflowPhase = WorkflowPhase.PLANNING
    iteration_count: int = 0
    max_iterations: int = 10
    retry_count: int = 0
    max_retries: int = 3
    total_tokens_used: int = 0
    token_budget: int = 100_000
    error_log: list[str] = Field(default_factory=list)
    agent_trajectory: list[dict[str, Any]] = Field(default_factory=list)

    # --- Planner Artifacts ---
    research_plan: ResearchPlan | None = None

    # --- Researcher Artifacts ---
    evidence_arsenal: EvidenceArsenal = Field(default_factory=EvidenceArsenal)
    completed_task_ids: list[str] = Field(default_factory=list)
    pending_task_ids: list[str] = Field(default_factory=list)
    re_research_requested_tasks: list[str] = Field(default_factory=list)

    # --- Domain Results ---
    property_results: list[PropertyListing] = Field(default_factory=list)
    financial_results: list[FinancialAnalysis] = Field(default_factory=list)
    valuation_results: list[PropertyValuationResult] = Field(default_factory=list)
    macro_context: MacroContextSnapshot | None = None
    advisory_result: FinancialAdvisorResult | None = None
    comparison_matrix: dict[str, Any] = Field(default_factory=dict)

    # --- Writer & HITL Artifacts ---
    draft_report: DraftReport | None = None
    human_edits: dict[str, str] = Field(default_factory=dict)
    user_feedback: list[dict[str, Any]] = Field(default_factory=list)

    # --- Critic Artifacts ---
    critique: CritiqueResult | None = None
    critique_history: list[CritiqueResult] = Field(default_factory=list)

    # --- Final Output ---
    final_report: FinalReport | None = None
