import json
import sys
from pathlib import Path
from typing import Any, cast

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.agents.critic import CriticAgent
from src.agents.writer import WriterAgent
from src.engine.installments import calculate_installment_schedule
from src.engine.macro import get_macro_context, load_macro_data
from src.engine.roi import estimate_roi
from src.engine.scenarios import run_scenario_analysis
from src.engine.valuation import estimate_property_fair_value
from src.graph.workflow import build_workflow
from src.models.property import PropertyListing
from src.models.report import FinalReport
from src.models.research import InvestmentGoal, RiskTolerance, UserPreferences
from src.models.state import GraphState
from src.tools.property_search import PropertySearchParams, PropertySearchTool
from src.tools.web_scraper import WebScraperParams, WebScraperTool
from src.tools.web_search import WebSearchParams, WebSearchTool

st.set_page_config(
    page_title="Atlas AQAR | Real Estate Investment Intelligence",
    page_icon=":material/account_balance:",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_resource
def get_workflow() -> Any:
    return build_workflow()


@st.cache_resource
def get_writer_and_critic() -> tuple[WriterAgent, CriticAgent]:
    return WriterAgent(), CriticAgent()


@st.cache_data(ttl=300)
def load_catalog_dataframe() -> pd.DataFrame:
    res = PropertySearchTool().execute(PropertySearchParams(max_results=100))
    if res.success and res.data:
        return pd.DataFrame(res.data)
    return pd.DataFrame()


@st.cache_data(ttl=300)
def load_macro_benchmarks() -> dict[str, Any]:
    return load_macro_data()


@st.cache_data(ttl=120)
def load_eval_artifacts() -> tuple[dict[str, Any] | None, list[dict[str, Any]] | None]:
    eval_path = ROOT_DIR / "docs" / "evaluation_report.json"
    abl_path = ROOT_DIR / "docs" / "ablation_report.json"
    eval_data = json.loads(eval_path.read_text(encoding="utf-8")) if eval_path.exists() else None
    abl_data = json.loads(abl_path.read_text(encoding="utf-8")) if abl_path.exists() else None
    return eval_data, abl_data


def _render_report_markdown(report: FinalReport) -> str:
    lines = [
        f"# Atlas AQAR Investment Intelligence Report ({report.report_id})",
        f"**Query:** {report.query}",
        f"**Generated:** {report.generated_at.strftime('%Y-%m-%d %H:%M UTC')} | **Human Edited:** {report.human_edited}",
        "",
    ]
    for sec in report.sections:
        lines.append(f"## {sec.title}")
        lines.append(sec.content)
        lines.append("")
    return "\n".join(lines)


# Initialize session state cleanly
if "last_state" not in st.session_state:
    st.session_state.last_state = None
if "query_text" not in st.session_state:
    st.session_state.query_text = (
        "Where should I invest up to 15M EGP in New Cairo? Compare front-loaded cash vs balanced vs back-loaded leveraged strategies."
    )
if "hitl_edit_mode" not in st.session_state:
    st.session_state.hitl_edit_mode = False

# Sidebar: Navigation & Global Investor Profile Only
with st.sidebar:
    st.markdown("## :material/account_balance: Atlas AQAR")
    st.caption("Bounded multi-agent real estate intelligence")

    page = st.radio(
        "Workspace",
        [
            ":material/search_insights: Research & advisor",
            ":material/home_work: Valuation & property lab",
            ":material/monitoring: Strategy & financial studio",
            ":material/public: Macro & web intelligence",
            ":material/fact_check: Evidence & critic audit",
            ":material/analytics: Benchmarks & RAGAS",
        ],
    )

    st.subheader("Investor profile", anchor=False)
    budget_max = st.number_input(
        "Budget ceiling (EGP)",
        min_value=500_000,
        max_value=100_000_000,
        value=15_000_000,
        step=500_000,
    )
    avail_dp = st.number_input(
        "Available down payment (EGP)",
        min_value=100_000,
        max_value=50_000_000,
        value=2_000_000,
        step=100_000,
    )
    monthly_cap = st.number_input(
        "Monthly installment capacity (EGP)",
        min_value=10_000,
        max_value=2_000_000,
        value=130_000,
        step=10_000,
    )
    pref_location = st.selectbox(
        "Target location",
        [
            "Any location",
            "New Cairo",
            "Sheikh Zayed",
            "6th of October",
            "New Administrative Capital",
            "Mostakbal City",
            "North Coast",
        ],
    )
    investment_goal = cast(
        InvestmentGoal,
        st.selectbox("Objective", ["balanced", "capital_growth", "rental_yield", "personal_use"]),
    )
    risk_tolerance = cast(
        RiskTolerance,
        st.selectbox("Risk tolerance", ["moderate", "conservative", "aggressive"]),
    )
    holding_years = st.slider("Holding horizon (years)", 2, 15, 5)


# ==============================================================================
# VIEW 1: RESEARCH & INVESTMENT ADVISOR CONSOLE
# ==============================================================================
if page.startswith(":material/search_insights:"):
    st.title("Research & investment advisor console", anchor=False)
    st.caption(
        "Bounded LangGraph execution with hedonic valuation, macro FX/CBE benchmarking, "
        "multi-strategy payment ranking, 7-point Critic verification, and Human-in-the-Loop report editing."
    )

    presets = {
        "Multi-strategy advisor (New Cairo)": "Where should I invest up to 15M EGP in New Cairo? Compare front-loaded cash vs balanced vs back-loaded leveraged strategies.",
        "Unit valuation check (Overpriced trap)": "I found a 160 sqm 3-bedroom semi-finished apartment in New Cairo asking 19 million EGP — is this a fair price or overpriced?",
        "Coastal Ras El Hekma yields": "Look for a 2-bedroom chalet in North Coast under 13M EGP and assess Ras El Hekma rental yields vs bank CDs.",
        "Impossible constraint guardrail": "Find me a beachfront palace in downtown Cairo overlooking the Mediterranean for under 50,000 EGP.",
    }
    st.caption("Quick-load benchmark scenarios:")
    with st.container(horizontal=True):
        for idx, (label, prompt_val) in enumerate(presets.items()):
            if st.button(label, key=f"preset_btn_{idx}", type="secondary"):
                st.session_state.query_text = prompt_val

    with st.form("research_form", border=True):
        query = st.text_area(
            "Research, valuation, or investment advisory prompt",
            value=st.session_state.query_text,
            height=90,
        )
        with st.container(horizontal=True, vertical_alignment="center"):
            submitted = st.form_submit_button("Launch autonomous pipeline", type="primary", icon=":material/play_arrow:")
            st.caption("Pipeline: Planner -> Researcher -> Valuation & Financial Advisor -> Writer -> 7-Point Critic")

    if submitted and query.strip():
        st.session_state.query_text = query
        with st.status("Running bounded multi-agent LangGraph pipeline...", expanded=True) as status:
            st.write("1. Planner decomposing constraints & query intent...")
            prefs = UserPreferences(
                budget_max=float(budget_max),
                available_down_payment=float(avail_dp),
                monthly_installment_capacity=float(monthly_cap),
                preferred_locations=[pref_location] if pref_location != "Any location" else [],
                investment_goal=investment_goal,
                risk_tolerance=risk_tolerance,
                holding_period_years=holding_years,
            )
            init_state = GraphState(user_query=query, user_preferences=prefs)
            st.write("2. Researcher gathering catalog, developer solvency, RAG, and macro benchmarks...")
            st.write("3. Analyzer running hedonic valuation, leveraged IRR, and 3-strategy comparisons...")
            result = get_workflow().invoke(init_state)
            state = GraphState(**result) if isinstance(result, dict) else result
            st.session_state.last_state = state
            st.write("4. Writer synthesizing 9-section brief & Critic executing 7-point audit...")
            status.update(
                label=f"Pipeline finished ({state.phase.value.upper()}) with {len(state.evidence_arsenal.records)} evidence records.",
                state="complete" if state.phase.value == "complete" else "error",
            )

    if st.session_state.last_state:
        state: GraphState = st.session_state.last_state

        with st.container(horizontal=True):
            st.metric("Workflow phase", state.phase.value.replace("_", " ").title(), border=True, icon=":material/route:")
            st.metric("Query intent", state.query_intent.replace("_", " ").title(), border=True, icon=":material/target:")
            st.metric("Evidence records", len(state.evidence_arsenal.records), border=True, icon=":material/inventory_2:")
            st.metric("Properties matched", len(state.property_results), border=True, icon=":material/apartment:")
            critic_pct = f"{state.critique.overall_score * 100:.0f}%" if state.critique else "N/A"
            st.metric("Critic score", critic_pct, border=True, icon=":material/verified:")

        tab_rep, tab_adv, tab_plan, tab_crit = st.tabs([
            ":material/description: Verified 9-section report (HITL)",
            ":material/trending_up: Advisory & wealth projections",
            ":material/account_tree: Plan & trajectory",
            ":material/gavel: 7-point critic audit",
        ])

        with tab_rep:
            if state.final_report:
                with st.container(horizontal=True, vertical_alignment="center"):
                    st.subheader(f"Report {state.final_report.report_id}", anchor=False)
                    if state.final_report.human_edited:
                        st.badge("Human edited", icon=":material/edit:", color="orange")
                    if state.critique and state.critique.verdict == "accept":
                        st.badge("Critic verified", icon=":material/check_circle:", color="green")
                    elif state.critique:
                        st.badge(state.critique.verdict.replace("_", " ").title(), icon=":material/info:", color="blue")

                    edit_mode_val = st.toggle(
                        "Enable HITL section editing",
                        value=st.session_state.hitl_edit_mode,
                    )
                    st.session_state.hitl_edit_mode = edit_mode_val

                with st.container(horizontal=True):
                    md_export = _render_report_markdown(state.final_report)
                    st.download_button(
                        "Download Markdown",
                        data=md_export,
                        file_name=f"{state.final_report.report_id}.md",
                        mime="text/markdown",
                        icon=":material/download:",
                    )
                    st.download_button(
                        "Download JSON audit",
                        data=state.final_report.model_dump_json(indent=2),
                        file_name=f"{state.final_report.report_id}.json",
                        mime="application/json",
                        icon=":material/data_object:",
                    )

                if st.session_state.hitl_edit_mode:
                    st.caption("Edit any section below and re-run the 7-point Critic verification on your revised report.")
                    edited_map: dict[str, str] = {}
                    with st.form("hitl_editor_form", border=True):
                        for sec in state.final_report.sections:
                            if sec.section_type == "evidence_citations":
                                continue
                            edited_map[sec.section_type] = st.text_area(
                                sec.title,
                                value=sec.content,
                                height=130,
                                key=f"edit_{sec.section_type}",
                            )
                        apply_hitl = st.form_submit_button("Save edits & re-verify with Critic", type="primary", icon=":material/verified_user:")

                    if apply_hitl:
                        writer_ag, critic_ag = get_writer_and_critic()
                        state.human_edits.update(edited_map)
                        new_draft = writer_ag.write_draft(
                            query=state.user_query,
                            plan=state.research_plan,
                            arsenal=state.evidence_arsenal,
                            properties=state.property_results,
                            financials=state.financial_results,
                            preferences=state.user_preferences,
                            draft_number=(state.draft_report.draft_number + 1) if state.draft_report else 2,
                            valuations=state.valuation_results,
                            macro_context=state.macro_context,
                            advisory_result=state.advisory_result,
                            human_edits=state.human_edits,
                        )
                        state.draft_report = new_draft
                        if state.research_plan:
                            state.critique = critic_ag.critique(
                                draft=new_draft,
                                arsenal=state.evidence_arsenal,
                                plan=state.research_plan,
                                preferences=state.user_preferences,
                                properties=state.property_results,
                                financial_results=state.financial_results,
                                valuation_results=state.valuation_results,
                                advisory_result=state.advisory_result,
                            )
                            state.critique_history.append(state.critique)
                        state.final_report = FinalReport(
                            report_id=state.final_report.report_id,
                            query=state.final_report.query,
                            sections=new_draft.sections,
                            evidence_arsenal=state.evidence_arsenal,
                            human_edited=True,
                            metadata={
                                **state.final_report.metadata,
                                "human_edited": True,
                                "critic_score": state.critique.overall_score if state.critique else 1.0,
                            },
                        )
                        st.session_state.last_state = state
                        st.toast("Edits saved and re-verified by Critic!", icon=":material/check_circle:")
                        st.rerun()
                else:
                    for sec in state.final_report.sections:
                        expanded_default = sec.section_type in ("executive_summary", "property_findings", "financial_analysis", "final_synthesis")
                        with st.expander(sec.title, expanded=expanded_default):
                            if sec.human_edited:
                                st.badge("Edited by reviewer", icon=":material/edit:", color="orange")
                            st.markdown(sec.content)
                            if sec.cited_claims:
                                for c in sec.cited_claims:
                                    badges = " ".join([f":green-badge[{eid}]" for eid in c.evidence_ids])
                                    st.markdown(f"- *{c.claim_text}* — {badges}")

        with tab_adv:
            if state.valuation_results:
                val = state.valuation_results[0]
                with st.container(border=True):
                    st.subheader("Target unit valuation assessment", anchor=False)
                    with st.container(horizontal=True):
                        st.metric("Predicted fair value", f"{val.predicted_fair_price_egp:,.0f} EGP", border=True)
                        st.metric("Fair price / sqm", f"{val.predicted_price_per_sqm:,.0f} EGP", border=True)
                        st.metric("Cash NPV equivalent", f"{val.npv_cash_equivalent_egp:,.0f} EGP", border=True)
                        if val.over_under_pct is not None:
                            st.metric("Asking vs fair", f"{val.over_under_pct:+.1f}%", delta=val.deal_verdict.replace("_", " ").title(), delta_color="inverse", border=True)
                    st.write(val.explanation)

            if state.advisory_result and state.advisory_result.recommended_options:
                adv = state.advisory_result
                st.success(adv.primary_recommendation_summary, icon=":material/recommend:")
                st.caption(adv.macro_guidance)

                opt_rows = [
                    {
                        "Rank": opt.rank,
                        "Project": opt.project_name,
                        "Developer": opt.developer_name,
                        "Rating": opt.developer_rating,
                        "Location": opt.location,
                        "Price (EGP)": opt.price_egp,
                        "Fair Value Gap %": opt.fair_value_gap_pct,
                        "Best Strategy": opt.recommended_strategy.strategy_name,
                        "Leveraged IRR %": opt.recommended_strategy.leveraged_irr_pct,
                        "Affordability": opt.recommended_strategy.affordability_status,
                        "Score": opt.composite_score,
                    }
                    for opt in adv.recommended_options
                ]
                st.dataframe(
                    pd.DataFrame(opt_rows),
                    hide_index=True,
                    column_config={
                        "Price (EGP)": st.column_config.NumberColumn(format="%,.0f"),
                        "Fair Value Gap %": st.column_config.NumberColumn(format="%+.1f%%"),
                        "Leveraged IRR %": st.column_config.NumberColumn(format="%.1f%%"),
                        "Score": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.1f"),
                    },
                    alt="Ranked property and payment strategy recommendations",
                )

                top_opt = adv.recommended_options[0]
                if top_opt.yearly_projection:
                    proj_df = pd.DataFrame(top_opt.yearly_projection)
                    fig_w = go.Figure()
                    fig_w.add_trace(go.Scatter(x=proj_df["year"], y=proj_df["total_nominal_wealth_egp"], mode="lines+markers", name="Real estate total nominal wealth"))
                    fig_w.add_trace(go.Scatter(x=proj_df["year"], y=proj_df["real_inflation_adjusted_wealth_egp"], mode="lines+markers", name="Real (CPI-adjusted) wealth"))
                    fig_w.add_trace(go.Scatter(x=proj_df["year"], y=proj_df["bank_cd_alternative_egp"], mode="lines", line=dict(dash="dash"), name="Bank CD benchmark"))
                    fig_w.update_layout(title=f"Multi-year wealth projection: {top_opt.project_name}", xaxis_title="Year", yaxis_title="EGP")
                    st.plotly_chart(fig_w, width="stretch", alt=f"Multi-year wealth projection comparing {top_opt.project_name} against CPI and Bank CDs")
            else:
                st.caption("Run a property search, valuation, or advisory query to view strategy rankings and wealth curves.")

        with tab_plan:
            if state.research_plan:
                st.markdown(f"**Interpreted intent:** {state.research_plan.interpreted_intent}")
                st.json(state.research_plan.constraints_extracted)
                task_rows = [
                    {
                        "Task": t.task_id,
                        "Type": t.task_type,
                        "Priority": t.priority,
                        "Status": t.status,
                        "Summary": t.result_summary or t.description,
                    }
                    for t in state.research_plan.tasks
                ]
                st.dataframe(pd.DataFrame(task_rows), hide_index=True, alt="Decomposed research tasks and status")
            st.subheader("Agent execution trajectory", anchor=False)
            st.dataframe(pd.DataFrame(state.agent_trajectory), hide_index=True, alt="Chronological agent node execution log")

        with tab_crit:
            if state.critique:
                c = state.critique
                with st.container(horizontal=True):
                    st.metric("Verdict", c.verdict.replace("_", " ").upper(), border=True)
                    st.metric("Citation precision", f"{c.citation_precision_pct:.1f}%", border=True)
                    st.metric("Financial accuracy", f"{c.financial_accuracy_pct:.1f}%", border=True)
                    st.metric("Unsupported claims", f"{c.unsupported_claim_rate_pct:.1f}%", border=True)
                    st.metric("Evidence coverage", f"{c.evidence_coverage_pct:.1f}%", border=True)

                st.write(c.summary)
                if c.checks_passed:
                    check_rows = [
                        {"Audit check": k.replace("_", " ").title(), "Result": "PASS" if v else "FLAGGED"}
                        for k, v in c.checks_passed.items()
                    ]
                    st.dataframe(pd.DataFrame(check_rows), hide_index=True, alt="7-point Critic verification checklist results")

                if c.issues:
                    for iss in c.issues:
                        st.warning(f"[{iss.severity.upper()}] {iss.category}: {iss.description} -> {iss.suggested_action}", icon=":material/warning:")


# ==============================================================================
# VIEW 2: PROPERTY VALUATION & DISCOVERY LAB
# ==============================================================================
elif page.startswith(":material/home_work:"):
    st.title("Property valuation & discovery lab", anchor=False)
    st.caption("Hedonic comparable-sales price predictor, deal fairness evaluator, and 32-property verified Egyptian real estate catalog.")

    with st.container(border=True):
        st.subheader("Unit fair value predictor & deal evaluator", anchor=False)
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            v_loc = st.selectbox("District", ["New Cairo", "Sheikh Zayed", "6th of October", "New Administrative Capital", "Mostakbal City", "North Coast", "Capital Gardens / East Cairo"])
            v_type = st.selectbox("Property type", ["apartment", "townhouse", "villa", "duplex", "chalet", "studio"])
        with c2:
            v_area = st.number_input("Built-up area (sqm)", min_value=50.0, max_value=1000.0, value=160.0, step=5.0)
            v_beds = st.number_input("Bedrooms", min_value=1, max_value=8, value=3)
        with c3:
            v_fin = st.selectbox("Finishing tier", ["semi_finished", "finished", "core_and_shell"])
            v_deliv = st.selectbox("Delivery status", ["Ready to Move", "2025", "2026", "2027", "2028"])
        with c4:
            v_dev = st.selectbox("Developer (optional)", ["Any / Market Avg", "Emaar Misr", "SODIC", "Talaat Moustafa Group", "Ora Developers", "Palm Hills Developments", "Hyde Park Developments", "Marakez", "La Vista Developments", "Misr Italia"])
            v_ask = st.number_input("Asking price to test (EGP, 0 = estimate only)", min_value=0.0, max_value=100_000_000.0, value=14_500_000.0, step=250_000.0)

        val_result = estimate_property_fair_value(
            location=v_loc,
            property_type=v_type,
            area_sqm=float(v_area),
            bedrooms=int(v_beds),
            finishing=v_fin,
            delivery_status=v_deliv,
            developer_name=None if v_dev == "Any / Market Avg" else v_dev,
            asking_price_egp=float(v_ask) if v_ask > 0 else None,
        )

        with st.container(horizontal=True):
            st.metric("Predicted fair price", f"{val_result.predicted_fair_price_egp:,.0f} EGP", border=True, icon=":material/sell:")
            st.metric("Fair price / sqm", f"{val_result.predicted_price_per_sqm:,.0f} EGP", border=True, icon=":material/square_foot:")
            st.metric("Confidence band", f"{val_result.valuation_low_egp/1e6:.2f}M - {val_result.valuation_high_egp/1e6:.2f}M", border=True, icon=":material/tune:")
            st.metric("Cash NPV equivalent", f"{val_result.npv_cash_equivalent_egp:,.0f} EGP", border=True, icon=":material/payments:")
            if val_result.over_under_pct is not None:
                st.metric("Deal assessment", val_result.deal_verdict.replace("_", " ").upper(), delta=f"{val_result.over_under_pct:+.1f}% vs fair", delta_color="inverse", border=True)

        st.caption(val_result.explanation)

        if val_result.comparables:
            comp_df = pd.DataFrame([c.model_dump() for c in val_result.comparables])
            st.dataframe(
                comp_df[["project_name", "developer_name", "location", "property_type", "area_sqm", "finishing", "price", "adjusted_price_per_sqm", "similarity_score"]],
                hide_index=True,
                column_config={
                    "price": st.column_config.NumberColumn("Listed price (EGP)", format="%,.0f"),
                    "adjusted_price_per_sqm": st.column_config.NumberColumn("Normalized EGP/sqm", format="%,.0f"),
                    "similarity_score": st.column_config.ProgressColumn("Similarity weight", min_value=0, max_value=1, format="%.2f"),
                },
                alt="Top weighted comparable properties used in hedonic valuation",
            )

    st.subheader("Verified property catalog explorer", anchor=False)
    df_cat = load_catalog_dataframe()
    if not df_cat.empty:
        col_f1, col_f2 = st.columns(2)
        with col_f1:
            loc_filter = st.multiselect("Filter locations", sorted(df_cat["location"].unique().tolist()), default=[])
        with col_f2:
            type_filter = st.multiselect("Filter unit types", sorted(df_cat["property_type"].unique().tolist()), default=[])

        df_view = df_cat.copy()
        if loc_filter:
            df_view = df_view[df_view["location"].isin(loc_filter)]
        if type_filter:
            df_view = df_view[df_view["property_type"].isin(type_filter)]

        st.dataframe(
            df_view[["project_name", "developer_name", "location", "property_type", "area_sqm", "bedrooms", "finishing", "price", "price_per_sqm", "delivery_date"]],
            hide_index=True,
            column_config={
                "price": st.column_config.NumberColumn("Price (EGP)", format="%,.0f"),
                "price_per_sqm": st.column_config.NumberColumn("EGP/sqm", format="%,.0f"),
            },
            alt="Filtered verified Egyptian real estate catalog",
        )

        fig_scatter = px.scatter(
            df_view,
            x="area_sqm",
            y="price",
            color="location",
            size="price_per_sqm",
            hover_name="project_name",
            hover_data=["developer_name", "finishing", "delivery_date"],
            title="Price vs built-up area across verified developments",
        )
        st.plotly_chart(fig_scatter, width="stretch", alt="Scatter plot comparing property price against area across Cairo and North Coast")


# ==============================================================================
# VIEW 3: STRATEGY & FINANCIAL STUDIO
# ==============================================================================
elif page.startswith(":material/monitoring:"):
    st.title("Multi-strategy financial & ROI studio", anchor=False)
    st.caption("Compare Front-Loaded Cash, Balanced Core, and Back-Loaded Leveraged structures with NPV, IRR, and real CPI-adjusted ROI.")

    c_left, c_right = st.columns([1, 2])
    with c_left:
        with st.container(border=True):
            st.subheader("Deal & macro parameters", anchor=False)
            s_district = st.selectbox("District macro profile", ["New Cairo", "Sheikh Zayed", "6th of October", "New Administrative Capital", "Mostakbal City", "North Coast"])
            macro_d = get_macro_context(s_district)
            s_price = st.number_input("Unit contract price (EGP)", min_value=1_000_000.0, max_value=80_000_000.0, value=12_000_000.0, step=500_000.0)
            s_dp = st.slider("Down payment (%)", 5, 50, 10)
            s_years = st.slider("Installment duration (years)", 2, 12, 8)
            s_freq = st.radio("Frequency", ["quarterly", "monthly", "semi_annual", "annual"], horizontal=True)
            s_apprec = st.slider("Expected annual appreciation (%)", 5.0, 28.0, float(macro_d.district_nominal_appreciation_pct), 0.5) / 100.0
            s_yield = st.slider("Gross rental yield (%)", 3.0, 16.0, float(macro_d.district_rental_yield_pct), 0.5) / 100.0

    with c_right:
        sched = calculate_installment_schedule(
            total_price=float(s_price),
            down_payment_pct=float(s_dp),
            duration_years=float(s_years),
            installment_frequency=s_freq,  # type: ignore[arg-type]
        )
        roi = estimate_roi(
            purchase_price=float(s_price),
            holding_period_years=holding_years,
            annual_appreciation_rate=s_apprec,
            annual_rental_yield_rate=s_yield,
            cpi_inflation_rate=macro_d.cpi_inflation_pct / 100.0,
            egp_depreciation_rate=macro_d.expected_egp_depreciation_pct / 100.0,
            bank_cd_annual_rate=macro_d.bank_cd_benchmark_pct / 100.0,
            installment_schedule=sched,
        )
        scenarios = run_scenario_analysis(purchase_price=float(s_price), baseline_roi=roi)

        with st.container(horizontal=True):
            st.metric("Down payment", f"{sched.down_payment:,.0f} EGP", border=True)
            st.metric("Periodic payment", f"{sched.installment_amount:,.0f} EGP", border=True)
            st.metric("Economic NPV cost", f"{sched.npv_present_value_egp or sched.total_paid:,.0f} EGP", border=True)
            st.metric("Leveraged IRR", f"{roi.leveraged_irr_annual_pct or 0:.1f}%/yr", delta=f"{roi.excess_return_vs_cd_pct or 0:+.1f} pp vs CD", border=True)
            st.metric("Real ROI (CPI-adj.)", f"{roi.inflation_adjusted_real_roi_pct or 0:.1f}%", delta=f"Nominal {roi.total_roi_percentage:.1f}%", border=True)

        # 3-Archetype Payment Comparison on a synthetic PropertyListing
        from src.engine.advisor import compare_payment_strategies
        dummy_prop = PropertyListing(
            property_id="STUDIO_UNIT",
            project_name="Custom Unit",
            developer_name="Benchmark Developer",
            property_type="apartment",
            location=s_district,
            area_sqm=160.0,
            price=float(s_price),
            price_per_sqm=float(s_price) / 160.0,
        )
        prefs_studio = UserPreferences(
            budget_max=float(budget_max),
            available_down_payment=float(avail_dp),
            monthly_installment_capacity=float(monthly_cap),
            investment_goal=investment_goal,
            risk_tolerance=risk_tolerance,
            holding_period_years=holding_years,
        )
        strat_list = compare_payment_strategies(dummy_prop, prefs_studio, macro_d)
        st.subheader("3 payment strategy archetypes", anchor=False)
        st.dataframe(
            pd.DataFrame([s.model_dump() for s in strat_list])[[
                "strategy_name", "down_payment_egp", "monthly_equivalent_egp", "npv_cost_egp",
                "leveraged_irr_pct", "real_inflation_adjusted_roi_pct", "excess_vs_bank_cd_pct",
                "affordability_status", "suitability_score",
            ]],
            hide_index=True,
            column_config={
                "down_payment_egp": st.column_config.NumberColumn("Down payment", format="%,.0f"),
                "monthly_equivalent_egp": st.column_config.NumberColumn("Monthly eq.", format="%,.0f"),
                "npv_cost_egp": st.column_config.NumberColumn("NPV cost (EGP)", format="%,.0f"),
                "leveraged_irr_pct": st.column_config.NumberColumn("IRR %/yr", format="%.1f%%"),
                "real_inflation_adjusted_roi_pct": st.column_config.NumberColumn("Real ROI %", format="%.1f%%"),
                "excess_vs_bank_cd_pct": st.column_config.NumberColumn("Spread vs CD", format="%+.1f pp"),
                "suitability_score": st.column_config.ProgressColumn("Fit score", min_value=0, max_value=100, format="%.1f"),
            },
            alt="Comparison of Front-Loaded Cash, Balanced Core, and Back-Loaded Leveraged payment strategies",
        )

        sched_df = pd.DataFrame([item.model_dump() for item in sched.schedule])
        if not sched_df.empty:
            fig_am = go.Figure()
            fig_am.add_trace(go.Scatter(x=sched_df["due_month"], y=sched_df["cumulative_paid"], mode="lines+markers", name="Cumulative paid"))
            fig_am.add_trace(go.Scatter(x=sched_df["due_month"], y=sched_df["remaining_balance"], mode="lines", name="Remaining balance"))
            fig_am.update_layout(title="Amortization timeline (months)", xaxis_title="Month", yaxis_title="EGP")
            st.plotly_chart(fig_am, width="stretch", alt="Installment amortization timeline showing cumulative payments versus remaining balance")

        sc_df = pd.DataFrame([
            {
                "Scenario": sc.scenario_name,
                "Exit value (EGP)": sc.financial_outcome.projected_exit_value,
                "Nominal ROI %": sc.financial_outcome.total_roi_percentage,
                "Real ROI %": sc.financial_outcome.inflation_adjusted_real_roi_pct,
                "Leveraged IRR %": sc.financial_outcome.leveraged_irr_annual_pct,
                "Delta vs Base (pp)": sc.comparison_to_base_delta_pct,
            }
            for sc in scenarios
        ])
        st.subheader("Market sensitivity scenarios", anchor=False)
        st.dataframe(
            sc_df,
            hide_index=True,
            column_config={
                "Exit value (EGP)": st.column_config.NumberColumn(format="%,.0f"),
                "Nominal ROI %": st.column_config.NumberColumn(format="%.1f%%"),
                "Real ROI %": st.column_config.NumberColumn(format="%.1f%%"),
                "Leveraged IRR %": st.column_config.NumberColumn(format="%.1f%%"),
            },
            alt="Conservative, Base, and High-Growth market sensitivity matrix",
        )


# ==============================================================================
# VIEW 4: MACRO & WEB INTELLIGENCE
# ==============================================================================
elif page.startswith(":material/public:"):
    st.title("Macroeconomic & live web intelligence", anchor=False)
    st.caption("Egypt FX, CBE interest rate, Bank CD opportunity cost, CPI inflation, district benchmarks, and live developer web tools.")

    macro_raw = load_macro_benchmarks()
    nat = macro_raw.get("macro_indicators", {})
    with st.container(horizontal=True):
        st.metric("Spot EGP / USD", f"{nat.get('egp_per_usd', 50.5):.1f} EGP", delta=f"-{nat.get('expected_annual_egp_depreciation_vs_usd', 0.09)*100:.1f}%/yr est.", border=True)
        st.metric("CBE deposit rate", f"{nat.get('cbe_overnight_deposit_rate', 0.2525)*100:.2f}%", border=True)
        st.metric("Bank CD benchmark", f"{nat.get('bank_cd_benchmark_annual_yield', 0.235)*100:.1f}%", border=True)
        st.metric("Headline CPI inflation", f"{nat.get('headline_cpi_inflation_annual', 0.165)*100:.1f}%", border=True)
        st.metric("Construction inflation", f"{nat.get('construction_cost_inflation_annual', 0.185)*100:.1f}%", border=True)

    districts_rows = []
    for dist_name, d_info in macro_raw.get("district_benchmarks", {}).items():
        districts_rows.append({
            "District": dist_name,
            "Median EGP/sqm": d_info.get("median_price_per_sqm_egp", 0),
            "Nominal Appreciation %": d_info.get("annual_nominal_appreciation", 0) * 100.0,
            "Rental Yield %": d_info.get("default_gross_rental_yield", 0) * 100.0,
            "Liquidity Score": d_info.get("liquidity_score", 0),
        })
    if districts_rows:
        d_df = pd.DataFrame(districts_rows)
        fig_dist = px.scatter(
            d_df,
            x="Median EGP/sqm",
            y="Nominal Appreciation %",
            size="Rental Yield %",
            color="District",
            text="District",
            title="District price/sqm vs appreciation & rental yield",
        )
        st.plotly_chart(fig_dist, width="stretch", alt="District comparison of median price per sqm, appreciation, and rental yields")
        st.dataframe(d_df, hide_index=True, alt="Macroeconomic district benchmark summary table")

    tab_ws, tab_sc = st.tabs([":material/travel_explore: Live internet search", ":material/code: Developer web scraper"])
    with tab_ws:
        q_web = st.text_input("Market search query", value="Emaar Misr Mivida New Cairo prices 2026")
        if st.button("Execute live search", type="primary", icon=":material/search:"):
            s_res = WebSearchTool().execute(WebSearchParams(query=q_web, max_results=3))
            for item in (s_res.data or []):
                with st.expander(item.get("title", "Result"), expanded=True):
                    st.write(item.get("url", ""))
                    st.write(item.get("content", ""))

    with tab_sc:
        target_url = st.text_input("Developer URL to scrape", value="https://www.sodic.com")
        if st.button("Scrape developer portal", type="primary", icon=":material/bug_report:"):
            sc_res = WebScraperTool().execute(WebScraperParams(url=target_url, extract_financials=True))
            if sc_res.success and sc_res.data:
                st.success(sc_res.data.get("title", "Scraped"))
                st.json(sc_res.data.get("extracted_figures", {}))
            else:
                st.warning(sc_res.error_message or "Could not reach external URL in current environment.")


# ==============================================================================
# VIEW 5: EVIDENCE ARSENAL & CRITIC AUDIT
# ==============================================================================
elif page.startswith(":material/fact_check:"):
    st.title("Evidence arsenal & provenance audit", anchor=False)
    st.caption("Every claim in the 9-section report maps to an immutable, source-attributed EvidenceRecord.")

    if st.session_state.last_state and st.session_state.last_state.evidence_arsenal.records:
        records = st.session_state.last_state.evidence_arsenal.records
        src_types = sorted({r.source_type for r in records})
        selected_types = st.multiselect("Filter source types", src_types, default=src_types)
        filtered = [r for r in records if r.source_type in (selected_types or src_types)]

        ev_df = pd.DataFrame([
            {
                "Evidence ID": r.evidence_id,
                "Task": r.task_id,
                "Source Type": r.source_type,
                "Reference": r.source_reference,
                "Method": r.retrieval_method,
                "Confidence": r.confidence,
                "Content": r.content,
            }
            for r in filtered
        ])
        st.dataframe(
            ev_df,
            hide_index=True,
            column_config={"Confidence": st.column_config.ProgressColumn(min_value=0, max_value=1, format="%.2f")},
            alt="Evidence Arsenal provenance table",
        )
    else:
        st.caption("Run a research session in Research & advisor to inspect gathered EvidenceRecords.")


# ==============================================================================
# VIEW 6: OBSERVABILITY & BENCHMARKS / RAGAS
# ==============================================================================
elif page.startswith(":material/analytics:"):
    st.title("System observability, RAGAS & ablation hub", anchor=False)
    st.caption("Measured 30-case benchmark suite, RAGAS metrics, 4-configuration ablation study, and live session telemetry.")

    eval_data, abl_data = load_eval_artifacts()
    if eval_data:
        st.subheader("Measured 30-case benchmark & RAGAS gates", anchor=False)
        with st.container(horizontal=True):
            st.metric("Benchmark pass rate", f"{eval_data['task_completion_rate_pct']:.1f}%", delta=f"{eval_data['passed_cases']}/{eval_data['total_cases']} cases", border=True)
            st.metric("RAGAS faithfulness", f"{eval_data['avg_faithfulness']:.3f}", border=True)
            st.metric("RAGAS context precision", f"{eval_data['avg_context_precision']:.3f}", border=True)
            st.metric("RAGAS answer relevance", f"{eval_data['avg_answer_relevance']:.3f}", border=True)
            st.metric("Verified financial accuracy", f"{eval_data['avg_financial_accuracy_pct']:.1f}%", border=True)
            st.metric("Critic flaw detection", f"{eval_data['critic_adversarial_efficacy']['detection_rate_pct']:.0f}%", border=True)

        cases_df = pd.DataFrame(eval_data.get("cases", []))
        if not cases_df.empty:
            cat_summary = cases_df.groupby("category", as_index=False).agg(
                cases=("benchmark_id", "count"),
                pass_rate=("passed", lambda s: round(s.mean() * 100.0, 1)),
                avg_faithfulness=("faithfulness", "mean"),
                avg_relevance=("answer_relevance", "mean"),
                avg_evidence=("evidence_count", "mean"),
            )
            st.dataframe(
                cat_summary,
                hide_index=True,
                column_config={
                    "pass_rate": st.column_config.ProgressColumn("Pass rate %", min_value=0, max_value=100, format="%.1f%%"),
                    "avg_faithfulness": st.column_config.NumberColumn("Faithfulness", format="%.3f"),
                    "avg_relevance": st.column_config.NumberColumn("Relevance", format="%.3f"),
                    "avg_evidence": st.column_config.NumberColumn("Avg evidence", format="%.1f"),
                },
                alt="Benchmark results broken down by query category",
            )

    if abl_data:
        st.subheader("4-configuration ablation study", anchor=False)
        abl_df = pd.DataFrame(abl_data)
        fig_abl = px.bar(
            abl_df,
            x="configuration",
            y=["pass_rate_pct"],
            title="Ablation pass rate (%) across progressive system layers",
            text_auto=True,
        )
        st.plotly_chart(fig_abl, width="stretch", alt="Bar chart showing pass rate progression across the 4 ablation configurations")
        st.dataframe(abl_df, hide_index=True, alt="4-configuration ablation comparison table")

    if st.session_state.last_state:
        st.subheader("Current session telemetry", anchor=False)
        state: GraphState = st.session_state.last_state
        with st.container(horizontal=True):
            st.metric("Graph iterations", f"{state.iteration_count}/{state.max_iterations}", border=True)
            st.metric("Critic retries", f"{state.retry_count}/{state.max_retries}", border=True)
            st.metric("Token budget used", f"{state.total_tokens_used:,}/{state.token_budget:,}", border=True)
            st.metric("Errors logged", len(state.error_log), border=True)
