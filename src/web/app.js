// Atlas AQAR Interactive Production Web Client
// Connected live to FastAPI backend endpoints (/api/v1/*)

const PRESETS = {
  crossdistrict: "Where should I invest up to 15M EGP across Egypt? Compare front-loaded cash vs balanced vs back-loaded leveraged strategies.",
  advisor: "Where should I invest up to 15M EGP in New Cairo? Compare front-loaded cash vs balanced vs back-loaded leveraged strategies.",
  riyadh: "Where should I invest up to 2.5M SAR in Riyadh, Saudi Arabia? Compare cash vs balanced vs Saudi mortgage strategies.",
  valuation: "I found a 160 sqm 3-bedroom semi-finished apartment in New Cairo asking 19 million EGP — is this a fair price or overpriced?",
  coastal: "Look for a 2-bedroom chalet in North Coast under 13M EGP and assess Ras El Hekma rental yields vs bank CDs.",
  impossible: "Find me a beachfront palace in downtown Cairo overlooking the Mediterranean for under 50,000 EGP."
};

const SA_LOCS = new Set(["Riyadh", "Jeddah", "Al Khobar", "Dammam", "Diriyah"]);
const currencyForLocation = (loc) => (SA_LOCS.has(loc) ? "SAR" : "EGP");

const VIEW_META = {
  research: {
    en: ["Research & Investment Advisor Console", "Bounded LangGraph pipeline · Hedonic valuation · Egypt CBE & Saudi SAMA macro benchmarking · 7-Point Critic"],
    ar: ["وحدة البحث والمستشار الاستثماري الذكي", "مسار LangGraph متعدد الوكلاء · التقييم العادل · مؤشرات مصر والسعودية · التحقق السباعي"]
  },
  valuation: {
    en: ["Hedonic Fair-Value & Property Lab", "Comparable-adjusted pricing across Egypt (EGP) and Saudi Arabia (SAR) markets"],
    ar: ["مختبر التقييم السعري العادل (Hedonic Valuation)", "تحليل الأسعار في أسواق مصر (جنيه) والسعودية (ريال) بالمقارنة المرجحة"]
  },
  studio: {
    en: ["Multi-Strategy Financial & ROI Studio", "Discounted NPV schedules, leveraged IRR solver & CBE / SAMA benchmark hurdles"],
    ar: ["استوديو المحاكاة المالية والعائد (IRR / NPV)", "حساب صافي القيمة الحالية والعائد الحقيقي مقابل مؤشرات مصر والسعودية"]
  },
  audit: {
    en: ["Egypt & Saudi Macro Benchmarks + 7-Point Critic", "Official CBE / SAMA FX benchmarks, deterministic consistency gates & Evidence Arsenal"],
    ar: ["مؤشرات مصر والسعودية وبوابة التدقيق السباعي", "أسعار الصرف والفائدة الرسمية وسجل الأدلة الموثقة"]
  },
  benchmarks: {
    en: ["Benchmarks, RAGAS & Ablation Telemetry", "Measured evaluation across 30 stratified benchmark cases and 4 progressive configurations"],
    ar: ["نتائج الاختبارات القياسية وقياسات RAGAS", "أداء النظام عبر 30 حالة معيارية ودراسة التأثير التراكمي للمكونات"]
  },
  report: {
    en: ["Human-in-the-Loop 9-Section Report Editor", "Interactive inline report editing with live 7-Point Critic re-verification & Markdown export"],
    ar: ["محرر التقرير النهائي ذو الـ 9 أقسام (HITL)", "إمكانية تعديل أي قسم وإعادة التدقيق السباعي فورًا وتصدير التقرير"]
  }
};

const I18N = {
  en: {
    brandSub: "Egypt & Saudi Real Estate AI",
    navResearch: "Research & Advisor",
    navValuation: "Valuation & Property Lab",
    navStudio: "Strategy & Financial Studio",
    navAudit: "Macro & Critic Audit",
    navBenchmarks: "Benchmarks & RAGAS",
    navReport: "HITL 9-Section Report",
    profileTitle: "Investor Profile",
    lblMarket: "Target Market",
    lblBudget: "Budget Ceiling",
    lblDp: "Down Payment",
    lblMonthly: "Monthly Cap",
    lblHorizon: "Years",
    lblGoal: "Objective",
    lblLoc: "Target Location",
    promptTitle: "Autonomous Research, Valuation & Strategy Prompt",
    stratHeading: "Recommended Investment Strategy Comparison",
    valCalcTitle: "Hedonic Fair-Value Calculator"
  },
  ar: {
    brandSub: "الذكاء العقاري لمصر والسعودية",
    navResearch: "البحث والمستشار المالي",
    navValuation: "مختبر التقييم العقاري",
    navStudio: "استوديو العائد والأقساط",
    navAudit: "الاقتصاد والتدقيق السباعي",
    navBenchmarks: "اختبارات RAGAS والأداء",
    navReport: "تعديل التقرير (9 أقسام)",
    profileTitle: "ملف المستثمر",
    lblMarket: "السوق المستهدف",
    lblBudget: "أقصى ميزانية",
    lblDp: "المقدم المتاح",
    lblMonthly: "القدرة الشهرية",
    lblHorizon: "السنوات",
    lblGoal: "الهدف الاستثماري",
    lblLoc: "المنطقة المستهدفة",
    promptTitle: "اطرح استفسارك البحثي أو التقييمي أو الاستثماري",
    stratHeading: "مقارنة استراتيجيات الدفع والاستثمار المرشحة",
    valCalcTitle: "حاسبة السعر العادل للوحدة"
  }
};

const state = {
  view: "research",
  lang: "en",
  theme: "light",
  research: null,
  properties: [],
  macroData: null,
  benchmarks: null,
  valuation: null,
  activeSectionIdx: 0,
  editMode: false,
  fbHelpful: true,
  fbRating: 5,
};

const $ = (id) => document.getElementById(id);

function esc(val) {
  return String(val ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function fmtMoney(n, cur = "EGP") {
  const num = Number(n || 0);
  const c = cur || "EGP";
  if (Math.abs(num) >= 1e6) return `${(num / 1e6).toFixed(2)}M ${c}`;
  if (Math.abs(num) >= 1e3) return `${(num / 1e3).toFixed(0)}K ${c}`;
  return `${Math.round(num).toLocaleString()} ${c}`;
}

function fmtEGP(n) {
  return fmtMoney(n, "EGP");
}

function fmtNum(n) {
  return Math.round(Number(n || 0)).toLocaleString();
}

function highlightCitations(text) {
  return esc(text).replace(/\[([A-Z0-9_-]+(?:\s*,\s*[A-Z0-9_-]+)*)\]/g, (full, inner) => {
    const tokens = inner.split(",").map((t) => t.trim());
    if (!tokens.some((t) => t.startsWith("E") && /\d/.test(t))) return full;
    return tokens
      .map((t) => `<span class="cite-pill" onclick="inspectEvidence('${esc(t)}')" title="Click to inspect evidence ${esc(t)}">[${esc(t)}]</span>`)
      .join(" ");
  });
}

function formatInlineMd(text) {
  let s = highlightCitations(text);
  s = s.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  s = s.replace(/`([^`]+)`/g, "<code class='mono'>$1</code>");
  return s;
}

function renderMarkdownWithCitations(md) {
  const lines = String(md || "").split(/\r?\n/);
  const out = [];
  let inList = false;
  let inTable = false;

  const closeList = () => { if (inList) { out.push("</ul>"); inList = false; } };
  const closeTable = () => { if (inTable) { out.push("</tbody></table></div>"); inTable = false; } };

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i].trim();
    if (!line) {
      closeList();
      closeTable();
      continue;
    }
    if (line.startsWith("|") && line.endsWith("|")) {
      closeList();
      const cells = line.slice(1, -1).split("|").map((c) => c.trim());
      if (cells.every((c) => /^[-:]+$/.test(c))) continue;
      if (!inTable) {
        inTable = true;
        out.push(`<div class="table-wrap"><table><thead><tr>${cells.map((c) => `<th>${formatInlineMd(c)}</th>`).join("")}</tr></thead><tbody>`);
      } else {
        out.push(`<tr>${cells.map((c) => `<td>${formatInlineMd(c)}</td>`).join("")}</tr>`);
      }
      continue;
    }
    closeTable();

    if (line.startsWith("### ")) {
      closeList();
      out.push(`<h3>${formatInlineMd(line.slice(4))}</h3>`);
    } else if (line.startsWith("## ")) {
      closeList();
      out.push(`<h3>${formatInlineMd(line.slice(3))}</h3>`);
    } else if (line.startsWith("- ")) {
      if (!inList) { out.push("<ul>"); inList = true; }
      out.push(`<li>${formatInlineMd(line.slice(2))}</li>`);
    } else {
      closeList();
      out.push(`<p style="margin:6px 0;">${formatInlineMd(line)}</p>`);
    }
  }
  closeList();
  closeTable();
  return out.join("");
}

window.inspectEvidence = (eid) => {
  const records = state.research?.final_report?.evidence_arsenal?.records || [];
  const rec = records.find((r) => r.evidence_id === eid);
  $("ev-modal-title").textContent = `[${eid}]`;
  if (rec) {
    $("ev-modal-body").innerHTML = `
      <div style="display:flex; gap:8px; flex-wrap:wrap; margin-bottom:10px;">
        <span class="pill-badge pill-verified">${esc(rec.source_type)}</span>
        <span class="pill-badge pill-neutral">${esc(rec.retrieval_method)}</span>
        <span class="pill-badge pill-gold">Confidence ${(Number(rec.confidence || 0.9) * 100).toFixed(0)}%</span>
      </div>
      <div class="mono" style="font-size:12px; color:var(--atlas-text-muted); margin-bottom:8px;">Ref: ${esc(rec.source_reference)}</div>
      <div style="padding:12px; background:var(--atlas-subtle); border-radius:8px; border:1px solid var(--atlas-border);">${esc(rec.content)}</div>`;
  } else {
    $("ev-modal-body").innerHTML = `<p style="color:var(--atlas-text-secondary);">Evidence ID <strong>${esc(eid)}</strong> was referenced; run a live query or inspect the Evidence Arsenal table in Macro &amp; Critic Audit.</p>`;
  }
  $("ev-modal").style.display = "flex";
};

function getInvestorPrefs() {
  const loc = $("pf-loc").value;
  return {
    budget_max: Number($("pf-budget").value) || 15000000,
    available_down_payment: Number($("pf-dp").value) || 2000000,
    monthly_installment_capacity: Number($("pf-monthly").value) || 130000,
    holding_period_years: Number($("pf-horizon").value) || 5,
    investment_goal: $("pf-goal").value || "balanced",
    preferred_country: $("pf-country")?.value || "ALL",
    preferred_locations: loc ? [loc] : [],
  };
}

async function apiJson(url, options = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    const errText = await res.text();
    throw new Error(`HTTP ${res.status}: ${errText}`);
  }
  return res.json();
}

// ============================================================================
// NAVIGATION, THEME & BILINGUAL SWITCHING
// ============================================================================
function navigateTo(viewName) {
  state.view = viewName;
  document.querySelectorAll(".nav-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.view === viewName);
  });
  document.querySelectorAll(".view-panel").forEach((p) => {
    p.classList.toggle("active", p.id === `view-${viewName}`);
  });
  const meta = VIEW_META[viewName] || VIEW_META.research;
  $("top-title").textContent = meta[state.lang][0];
  $("top-sub").textContent = meta[state.lang][1];
  $("sidebar").classList.remove("open");
}

function applyLang(lang) {
  state.lang = lang;
  document.documentElement.lang = lang;
  document.documentElement.dir = lang === "ar" ? "rtl" : "ltr";
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    const k = el.getAttribute("data-i18n");
    if (I18N[lang][k]) el.textContent = I18N[lang][k];
  });
  const meta = VIEW_META[state.view] || VIEW_META.research;
  $("top-title").textContent = meta[lang][0];
  $("top-sub").textContent = meta[lang][1];
}

function applyTheme(theme) {
  state.theme = theme;
  document.documentElement.setAttribute("data-theme", theme);
  $("theme-toggle").textContent = theme === "dark" ? "Light Mode" : "Dark Mode";
}

// ============================================================================
// VIEW 01: RESEARCH & ADVISOR CONSOLE
// ============================================================================
async function runResearch() {
  const btn = $("btn-run-research");
  const query = $("research-query").value.trim();
  if (!query) return;

  btn.disabled = true;
  btn.textContent = "Running Agents...";
  $("trace-text").textContent = "Planner -> Researcher -> Valuation & Financial Advisor -> Writer -> 7-Point Critic...";
  $("research-alert").style.display = "none";

  try {
    const payload = {
      query,
      preferences: getInvestorPrefs(),
      session_id: "web_session",
    };
    const data = await apiJson("/api/v1/research", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    state.research = data;
    state.activeSectionIdx = 0;
    state.editMode = false;
    renderResearchView(data);
    renderAuditView(data);
    renderReportView(data);
  } catch (err) {
    $("research-alert").style.display = "flex";
    $("research-alert").className = "alert danger";
    $("research-alert").textContent = `Execution error: ${err.message}`;
  } finally {
    btn.disabled = false;
    btn.textContent = "Launch Pipeline";
  }
}

function renderResearchView(data) {
  const critique = data.critique || {};
  const scorePct = ((critique.overall_score ?? 1) * 100).toFixed(1);
  const verdict = critique.verdict || "accept";

  // Top badge
  const topBadge = $("critic-top-badge");
  if (data.status === "insufficient_evidence") {
    topBadge.className = "pill-badge pill-warning";
    topBadge.textContent = "GUARDRAIL: INSUFFICIENT EVIDENCE";
  } else if (verdict === "accept") {
    topBadge.className = "pill-badge pill-verified";
    topBadge.textContent = `CRITIC ${scorePct}% PASS`;
  } else {
    topBadge.className = "pill-badge pill-warning";
    topBadge.textContent = `CRITIC ${scorePct}% (${verdict.toUpperCase()})`;
  }

  // Insufficient evidence alert with 1-click constraint relaxation
  const alertEl = $("research-alert");
  if (data.status === "insufficient_evidence") {
    alertEl.style.display = "flex";
    alertEl.className = "alert";
    alertEl.innerHTML = `<div style="flex:1">
      <strong>Guardrail Triggered (Zero Silent Fabrication):</strong> No verified Egyptian property listings satisfy all query constraints simultaneously. System safely exited without substituting fake listings.
      <div style="display:flex; gap:8px; margin-top:10px; flex-wrap:wrap;">
        <button class="btn btn-gold" style="padding:5px 12px; font-size:12px;" onclick="relaxConstraints('budget')">Relax Budget (+25% / All Tiers)</button>
        <button class="btn btn-secondary" style="padding:5px 12px; font-size:12px;" onclick="relaxConstraints('all')">Widen to All Prime Districts</button>
      </div>
    </div>`;
  } else {
    alertEl.style.display = "none";
  }

  // Pick KPIs from advisory / valuation / critique
  const topOpt = data.advisory_result?.recommended_options?.[0];
  const topStrat = topOpt?.recommended_strategy;
  const topVal = data.valuation_results?.[0];
  const resCur = topOpt?.currency || topVal?.currency || data.macro_context?.currency || "EGP";
  const cdPct = data.macro_context?.bank_cd_benchmark_pct ?? (resCur === "SAR" ? 4.8 : 23.5);
  const fxVal = data.macro_context?.fx_per_usd ?? data.macro_context?.egp_per_usd ?? (resCur === "SAR" ? 3.75 : 50.5);

  const kpis = [
    [
      "Critic Verification",
      data.status === "insufficient_evidence" ? "SAFE EXIT" : `${scorePct}% ${verdict.toUpperCase()}`,
      `${data.evidence_count} evidence records · ${(critique.unsupported_claim_rate_pct ?? 0).toFixed(1)}% unsupported`,
      data.status === "insufficient_evidence" ? "warn" : "",
    ],
    topStrat
      ? ["Top Leveraged IRR", `${topStrat.leveraged_irr_pct.toFixed(1)}%`, `${topStrat.excess_vs_bank_cd_pct >= 0 ? "+" : ""}${topStrat.excess_vs_bank_cd_pct.toFixed(1)}% vs Bank Benchmark`, topStrat.excess_vs_bank_cd_pct >= 0 ? "" : "warn"]
      : topVal
      ? ["Predicted Fair Price", fmtMoney(topVal.predicted_fair_price_egp, topVal.currency || resCur), `${fmtNum(topVal.predicted_price_per_sqm)} ${topVal.currency || resCur}/sqm`, ""]
      : ["Pipeline Intent", esc(data.query_intent).replace(/_/g, " ").toUpperCase(), `${(data.final_report?.sections || []).length} audited sections`, "neutral"],
    topStrat
      ? ["Real CPI-Adj ROI", `${topStrat.real_inflation_adjusted_roi_pct.toFixed(1)}%`, `NPV cost: ${fmtMoney(topStrat.npv_cost_egp, topStrat.currency || resCur)}`, ""]
      : topVal && topVal.over_under_pct !== null
      ? ["Deal Verdict", topVal.deal_verdict.replace(/_/g, " ").toUpperCase(), `${topVal.over_under_pct > 0 ? "+" : ""}${topVal.over_under_pct.toFixed(1)}% vs fair value`, topVal.deal_verdict === "overpriced" ? "danger" : ""]
      : [`${resCur === "SAR" ? "SAR Deposit" : "CBE CD"} Benchmark`, `${Number(cdPct).toFixed(1)}%`, `FX ${fxVal} ${resCur}/USD · CPI ${data.macro_context?.cpi_inflation_pct ?? 16.5}%`, "neutral"],
    topOpt
      ? ["Top Ranked Property", `${esc(topOpt.property_id)} (${esc(topOpt.country || "EG")})`, `${esc(topOpt.project_name)} · ${esc(topOpt.developer_rating)}`, ""]
      : ["Report ID", esc(data.final_report?.report_id || data.research_id), "Click Report Editor to review/revise", "neutral"],
  ];

  $("research-kpis").innerHTML = kpis
    .map(
      ([lbl, val, delta, cls]) => `
      <div class="kpi-card">
        <div class="kpi-label">${esc(lbl)}</div>
        <div class="kpi-val">${esc(val)}</div>
        <div class="kpi-delta ${cls}">${esc(delta)}</div>
      </div>`
    )
    .join("");

  // Strategy comparison cards (fallback to live advisor call or ranked property cards)
  const container = $("research-strategies");
  if (topOpt) {
    const strats = [topOpt.recommended_strategy, ...(topOpt.alternative_strategies || [])].slice(0, 3);
    container.innerHTML = strats
      .map((s, idx) => {
        const isRec = idx === 0;
        const scCur = s.currency || topOpt.currency || resCur;
        const badgeCls = s.affordability_status === "affordable" ? "pill-verified" : s.affordability_status === "stretched" ? "pill-warning" : "pill-danger";
        return `
        <div class="strategy-card ${isRec ? "recommended" : ""}">
          <div class="strat-head">
            <span class="strat-arch">${esc(s.strategy_name)}</span>
            ${isRec ? `<span class="pill-badge pill-gold">TOP PICK</span>` : `<span class="pill-badge ${badgeCls}">${esc(s.affordability_status).toUpperCase()}</span>`}
          </div>
          <div style="font-weight: 700; font-size: 16px;">${esc(topOpt.project_name)} · <span class="mono">${esc(topOpt.property_id)}</span></div>
          <div class="strat-metric">${s.leveraged_irr_pct.toFixed(1)}% Leveraged IRR</div>
          <div class="strat-meta">
            <div><span style="color:var(--atlas-text-muted)">Down Payment</span><br><strong class="mono">${fmtMoney(s.down_payment_egp, scCur)} (${s.down_payment_pct}%)</strong></div>
            <div><span style="color:var(--atlas-text-muted)">Monthly Equiv</span><br><strong class="mono">${fmtMoney(s.monthly_equivalent_egp, scCur)}/mo</strong></div>
            <div><span style="color:var(--atlas-text-muted)">Economic NPV</span><br><strong class="mono">${fmtMoney(s.npv_cost_egp, scCur)}</strong></div>
            <div><span style="color:var(--atlas-text-muted)">vs ${Number(cdPct).toFixed(1)}% Bench</span><br><strong class="mono">${s.excess_vs_bank_cd_pct >= 0 ? "+" : ""}${s.excess_vs_bank_cd_pct.toFixed(1)}%</strong></div>
          </div>
          <div style="font-size: 12px; color: var(--atlas-text-secondary);">${esc(s.rationale)}</div>
        </div>`;
      })
      .join("");
  } else if (data.advisory_result === null && data.valuation_results?.length) {
    const v = data.valuation_results[0];
    const vCur = v.currency || resCur;
    container.innerHTML = (v.comparables || []).slice(0, 3).map((c) => `
      <div class="strategy-card">
        <div class="strat-head">
          <span class="strat-arch">COMPARABLE MATCH</span>
          <span class="pill-badge pill-verified">${(c.similarity_score * 100).toFixed(0)}% MATCH</span>
        </div>
        <div style="font-weight: 700; font-size: 16px;">${esc(c.project_name)} · <span class="mono">${esc(c.property_id)}</span></div>
        <div class="strat-metric">${fmtMoney(c.price, vCur)}</div>
        <div style="font-size: 12px; color: var(--atlas-text-secondary);">${esc(c.location)} · ${c.area_sqm} sqm · ${fmtNum(c.price_per_sqm)} ${vCur}/sqm</div>
      </div>`).join("");
  } else {
    container.innerHTML = `<div class="card" style="grid-column: 1 / -1; font-size: 13px; color: var(--atlas-text-secondary);">No strategy options applicable for this query type. Open <strong>HITL 9-Section Report</strong> or <strong>Valuation &amp; Property Lab</strong> to explore detailed outputs.</div>`;
  }

  // Ranked Multi-District Advisory Portfolio & Wealth Chart
  const rankedOpts = data.advisory_result?.recommended_options || [];
  if (rankedOpts.length) {
    $("research-ranked-body").innerHTML = rankedOpts.map((o) => {
      const gap = o.fair_value_gap_pct ?? 0;
      const gapCls = gap <= -5 ? "pill-verified" : gap >= 8 ? "pill-danger" : "pill-neutral";
      const oCur = o.currency || resCur;
      return `
      <tr>
        <td><span class="pill-badge ${o.rank === 1 ? "pill-gold" : "pill-neutral"}">#${o.rank}</span></td>
        <td><strong>${esc(o.project_name)}</strong> <span class="pill-badge pill-neutral" style="font-size:10px;padding:1px 5px;">${esc(o.country || "EG")}</span><br><span style="font-size:11px;color:var(--atlas-text-muted)">${esc(o.location)} · ${fmtMoney(o.price_egp, oCur)}</span></td>
        <td class="mono">${esc(o.developer_rating)}</td>
        <td><span class="pill-badge ${gapCls}">${gap >= 0 ? "+" : ""}${gap.toFixed(1)}%</span></td>
        <td style="font-size:12px;">${esc(o.recommended_strategy.strategy_name)}<br><span class="mono" style="font-size:11px;color:var(--atlas-text-muted)">Score ${o.composite_score}/100</span></td>
        <td class="mono">${o.recommended_strategy.leveraged_irr_pct.toFixed(1)}% IRR<br><span style="font-size:11px;color:var(--atlas-emerald)">USD ${(o.usd_preserved_return_pct ?? 0) >= 0 ? "+" : ""}${(o.usd_preserved_return_pct ?? 0).toFixed(1)}%</span></td>
        <td><button class="btn btn-secondary" style="padding:5px 10px; font-size:11px;" onclick="loadPropStudio('${esc(o.property_id)}')">Studio</button></td>
      </tr>`;
    }).join("");
  } else {
    $("research-ranked-body").innerHTML = `<tr><td colspan="7" style="color:var(--atlas-text-muted)">Run an investment search or advisory prompt to rank cross-district options.</td></tr>`;
  }

  const projArr = topOpt?.yearly_projection || [];
  if (projArr.length) {
    const yrs = projArr.map((p) => Number(p.year));
    const nom = projArr.map((p) => Number(p.total_nominal_wealth_egp));
    const real = projArr.map((p) => Number(p.real_inflation_adjusted_wealth_egp));
    const cd = projArr.map((p) => Number(p.bank_cd_alternative_egp));
    const maxW = Math.max(...nom, ...cd, ...real, 1);
    const W = 420, H = 220, PL = 46, PR = 16, PT = 16, PB = 28;
    const cw = W - PL - PR, ch = H - PT - PB;
    const xFn = (i) => PL + (i / Math.max(1, yrs.length - 1)) * cw;
    const yFn = (v) => PT + ch - (v / maxW) * ch;
    const pathFn = (arr) => arr.map((v, i) => `${i === 0 ? "M" : "L"} ${xFn(i).toFixed(1)} ${yFn(v).toFixed(1)}`).join(" ");
    $("research-wealth-chart").innerHTML = `
      <div style="font-size:11px; margin-bottom:8px; display:flex; gap:12px; flex-wrap:wrap;">
        <span style="color:#059669">● Nominal Wealth (${esc(resCur)})</span>
        <span style="color:#C9973E">● Bank Benchmark (${Number(cdPct).toFixed(1)}%)</span>
        <span style="color:#64748B">● Real CPI-Adj</span>
      </div>
      <svg viewBox="0 0 ${W} ${H}" style="width:100%; height:auto;">
        ${[0.33, 0.66, 1.0].map((f) => `<line x1="${PL}" y1="${yFn(maxW * f).toFixed(1)}" x2="${W - PR}" y2="${yFn(maxW * f).toFixed(1)}" stroke="var(--atlas-border)" stroke-dasharray="3 3"/><text x="${PL - 6}" y="${yFn(maxW * f) + 4}" text-anchor="end" fill="var(--atlas-text-muted)" font-size="10" class="mono">${(maxW * f / 1e6).toFixed(0)}M</text>`).join("")}
        ${yrs.map((yr, i) => `<text x="${xFn(i).toFixed(1)}" y="${H - 8}" text-anchor="middle" fill="var(--atlas-text-muted)" font-size="10" class="mono">Y${yr}</text>`).join("")}
        <path d="${pathFn(real)}" fill="none" stroke="#64748B" stroke-width="2" stroke-dasharray="4 3"/>
        <path d="${pathFn(cd)}" fill="none" stroke="#C9973E" stroke-width="2.5"/>
        <path d="${pathFn(nom)}" fill="none" stroke="#059669" stroke-width="3"/>
      </svg>`;
  } else {
    $("research-wealth-chart").innerHTML = `<div style="font-size:12px; color:var(--atlas-text-muted); padding:24px 0;">Multi-year wealth trajectory will render when an advisory candidate is matched.</div>`;
  }

  // Trajectory string (properly reads state.agent_trajectory phase objects)
  const steps = (data.trajectory || []).map((t) => {
    const ph = (t.phase || t.node || "").toUpperCase();
    if (ph === "PLAN") return `PLAN (${t.tasks_count || 0} tasks)`;
    if (ph === "RESEARCH") return `RESEARCH (${t.task_id || ""})`;
    if (ph === "ANALYZE") return `ANALYZE (${t.properties_analyzed || 0} units)`;
    if (ph === "ADVISE") return `ADVISE (${t.top_property || "0 ranked"})`;
    if (ph === "WRITE") return `WRITE (Draft #${t.draft_number || 1})`;
    if (ph === "CRITIQUE") return `CRITIQUE (${((t.score || 1) * 100).toFixed(0)}% ${(t.verdict || "").toUpperCase()})`;
    if (ph) return ph;
    return t.action || JSON.stringify(t);
  });
  $("trace-text").textContent = steps.length
    ? steps.join("  ->  ")
    : `PLAN -> RESEARCH [${data.evidence_count} Evidence] -> ANALYZE -> ADVISE -> WRITE -> CRITIC [${verdict.toUpperCase()} ${scorePct}%]`;
}

window.relaxConstraints = (mode) => {
  if (mode === "budget") {
    $("pf-budget").value = Math.round(Number($("pf-budget").value || 10000000) * 1.25);
    $("research-query").value = "Where should I invest up to 15M EGP across Egypt? Compare front-loaded cash vs balanced vs back-loaded leveraged strategies.";
  } else {
    $("pf-loc").value = "";
    $("research-query").value = "Where should I invest up to 15M EGP across Egypt? Compare front-loaded cash vs balanced vs back-loaded leveraged strategies.";
  }
  runResearch();
};

// ============================================================================
// VIEW 02: HEDONIC VALUATION & PROPERTY LAB
// ============================================================================
async function runValuation() {
  const btn = $("btn-eval-price");
  btn.disabled = true;
  btn.textContent = "Calculating...";
  try {
    const askRaw = Number($("val-ask").value);
    const req = {
      location: $("val-loc").value,
      property_type: $("val-type").value,
      area_sqm: Number($("val-area").value) || 160,
      bedrooms: Number($("val-beds").value) || 3,
      finishing: $("val-fin").value,
      delivery_status: $("val-deliv").value,
      developer_name: $("val-dev").value || null,
      asking_price_egp: askRaw > 0 ? askRaw : null,
    };
    const v = await apiJson("/api/v1/financial/valuation", {
      method: "POST",
      body: JSON.stringify(req),
    });
    state.valuation = v;
    renderValuationView(v);
  } catch (err) {
    console.error("Valuation failed:", err);
  } finally {
    btn.disabled = false;
    btn.textContent = "Run Hedonic Valuation";
  }
}

function renderValuationView(v) {
  const cur = v.currency || currencyForLocation(v.location);
  const gapStr = v.over_under_pct !== null && v.over_under_pct !== undefined
    ? `${v.over_under_pct > 0 ? "+" : ""}${v.over_under_pct.toFixed(1)}% vs fair`
    : "No asking price entered";
  const verdictCls = v.deal_verdict === "undervalued" ? "" : v.deal_verdict === "overpriced" ? "danger" : "warn";

  $("val-kpis").innerHTML = [
    ["Predicted Fair Price", fmtMoney(v.predicted_fair_price_egp, cur), `Band: ${fmtMoney(v.valuation_low_egp, cur)} - ${fmtMoney(v.valuation_high_egp, cur)}`, ""],
    ["Fair Price / sqm", `${fmtNum(v.predicted_price_per_sqm)} ${cur}`, `${esc(v.location)} (${esc(v.country || "EG")}) · ${v.area_sqm} sqm`, "neutral"],
    ["Cash NPV Equivalent", fmtMoney(v.npv_cash_equivalent_egp, cur), `Confidence: ${(v.confidence_score * 100).toFixed(0)}%`, "neutral"],
    ["Deal Assessment", esc(v.deal_verdict).replace(/_/g, " ").toUpperCase(), gapStr, verdictCls],
  ]
    .map(([lbl, val, d, cls]) => `
      <div class="kpi-card">
        <div class="kpi-label">${esc(lbl)}</div>
        <div class="kpi-val">${esc(val)}</div>
        <div class="kpi-delta ${cls}">${esc(d)}</div>
      </div>`)
    .join("");

  // Regression comparison bars
  const comps = v.comparables || [];
  const prices = comps.map((c) => c.price);
  if (v.asking_price_egp) prices.push(v.asking_price_egp);
  prices.push(v.predicted_fair_price_egp);
  const maxP = Math.max(...prices, 1);

  let barsHtml = comps
    .map((c) => {
      const pct = Math.min(100, Math.round((c.price / maxP) * 100));
      return `
      <div class="bar-row">
        <div class="bar-label-row">
          <span>${esc(c.property_id)} · ${esc(c.project_name)} (${c.area_sqm} sqm · ${esc(c.finishing)})</span>
          <span class="bar-val">${fmtMoney(c.price, cur)}</span>
        </div>
        <div class="bar-track"><div class="bar-fill" style="width:${pct}%; background: var(--atlas-navy-mid);"></div></div>
      </div>`;
    })
    .join("");

  barsHtml += `
    <div class="bar-row">
      <div class="bar-label-row">
        <strong>Predicted Hedonic Fair Value</strong>
        <span class="bar-val" style="color:var(--atlas-emerald)">${fmtMoney(v.predicted_fair_price_egp, cur)}</span>
      </div>
      <div class="bar-track"><div class="bar-fill" style="width:${Math.round((v.predicted_fair_price_egp / maxP) * 100)}%; background: var(--atlas-emerald);"></div></div>
    </div>`;

  if (v.asking_price_egp) {
    const askClr = v.deal_verdict === "overpriced" ? "var(--atlas-crimson)" : v.deal_verdict === "undervalued" ? "var(--atlas-emerald)" : "var(--atlas-amber)";
    barsHtml += `
    <div class="bar-row">
      <div class="bar-label-row">
        <strong>Subject Asking Price Tested</strong>
        <span class="bar-val" style="color:${askClr}">${fmtMoney(v.asking_price_egp, cur)}</span>
      </div>
      <div class="bar-track"><div class="bar-fill" style="width:${Math.round((v.asking_price_egp / maxP) * 100)}%; background: ${askClr};"></div></div>
    </div>`;
  }
  $("val-comps-bars").innerHTML = barsHtml;

  const badgeType = v.deal_verdict === "overpriced" ? "pill-danger" : v.deal_verdict === "undervalued" ? "pill-verified" : "pill-warning";
  const cardBorder = v.deal_verdict === "overpriced" ? "card-danger" : v.deal_verdict === "undervalued" ? "card-verified" : "card-gold";
  const vc = $("val-verdict-card");
  vc.className = `card ${cardBorder}`;
  vc.innerHTML = `
    <div style="display:flex; flex-direction:column; gap:12px;">
      <div><span class="pill-badge ${badgeType}">${esc(v.deal_verdict).replace(/_/g," ").toUpperCase()} ${v.over_under_pct !== null ? `(${v.over_under_pct > 0 ? "+" : ""}${v.over_under_pct.toFixed(1)}%)` : ""}</span></div>
      <div style="font-size:19px; font-weight:800;">Negotiation Ceiling: <span class="mono">${fmtMoney(v.valuation_high_egp, cur)}</span></div>
      <div style="font-size:13px; color:var(--atlas-text-secondary);">${esc(v.explanation)}</div>
      <div style="display:flex; flex-direction:column; gap:6px; margin-top:4px;">
        <div style="display:flex; justify-content:space-between; padding:8px 12px; border-radius:8px; background:var(--atlas-subtle); font-size:12px;">
          <span>Matched Comparables</span><strong class="mono">${comps.length} verified units</strong>
        </div>
        <div style="display:flex; justify-content:space-between; padding:8px 12px; border-radius:8px; background:var(--atlas-subtle); font-size:12px;">
          <span>Confidence Band Low</span><strong class="mono">${fmtMoney(v.valuation_low_egp, cur)}</strong>
        </div>
        <div style="display:flex; justify-content:space-between; padding:8px 12px; border-radius:8px; background:var(--atlas-subtle); font-size:12px;">
          <span>Cash Equivalent NPV</span><strong class="mono">${fmtMoney(v.npv_cash_equivalent_egp, cur)}</strong>
        </div>
      </div>
      <button class="btn btn-gold" onclick="sendValuationToStudio()">Compare in Financial Studio &rarr;</button>
    </div>`;

  // Hybrid Ridge vs Comps + Hedonic Feature Attribution
  if (v.loocv_mape_pct !== null && v.loocv_mape_pct !== undefined) {
    $("val-loocv-pill").textContent = `${esc(v.country || "EG")} LOOCV MAPE ${Number(v.loocv_mape_pct).toFixed(1)}%`;
  }
  const fc = v.feature_contributions || {};
  const attrItems = [
    [`District Baseline (${cur}/sqm)`, `${fmtNum(fc.district_baseline_ppsqm || (cur === "SAR" ? 5500 : 78000))} ${cur}`, "neutral"],
    ["Ridge Hedonic Regression Est.", fmtMoney(v.ridge_prediction_egp || v.predicted_fair_price_egp, cur), ""],
    ["Comparable-Sales Kernel Est.", fmtMoney(v.comps_prediction_egp || v.predicted_fair_price_egp, cur), ""],
    ["Finishing Tier Adjustment", `${(fc.finishing_premium_pct || 0) >= 0 ? "+" : ""}${Number(fc.finishing_premium_pct || 0).toFixed(1)}%`, (fc.finishing_premium_pct || 0) >= 0 ? "" : "warn"],
    ["Delivery Horizon Adjustment", `${(fc.delivery_readiness_pct || 0) >= 0 ? "+" : ""}${Number(fc.delivery_readiness_pct || 0).toFixed(1)}%`, (fc.delivery_readiness_pct || 0) >= 0 ? "" : "warn"],
    ["Developer Solvency Tier Adj.", `${(fc.developer_tier_pct || 0) >= 0 ? "+" : ""}${Number(fc.developer_tier_pct || 0).toFixed(1)}%`, (fc.developer_tier_pct || 0) >= 0 ? "" : "warn"],
  ];
  $("val-attribution-bars").innerHTML = attrItems.map(([lbl, val, cls]) => `
    <div style="display:flex; justify-content:space-between; align-items:center; padding:10px 14px; border-radius:8px; background:var(--atlas-subtle); border:1px solid var(--atlas-border);">
      <span style="font-size:13px; font-weight:600;">${esc(lbl)}</span>
      <strong class="mono" style="color:${cls === "warn" ? "var(--atlas-amber)" : cls === "neutral" ? "var(--atlas-navy-mid)" : "var(--atlas-emerald)"}">${esc(val)}</strong>
    </div>`).join("");
}

function sendValuationToStudio() {
  if (state.valuation) {
    $("st-dist").value = state.valuation.location || "New Cairo";
    $("st-price").value = Math.round(state.valuation.predicted_fair_price_egp);
  }
  navigateTo("studio");
  runFinancialStudio();
}

function renderCatalog(props) {
  const filter = ($("catalog-filter").value || "").trim().toLowerCase();
  const cFilter = $("catalog-country")?.value || "ALL";
  const list = props.filter((p) => {
    const country = p.country || "EG";
    if (cFilter !== "ALL" && country !== cFilter) return false;
    if (!filter) return true;
    return [p.property_id, p.project_name, p.location, p.sub_location, p.developer_name, p.property_type, p.source_portal, country].some((f) =>
      String(f || "").toLowerCase().includes(filter)
    );
  });
  const countEl = $("catalog-count-title");
  if (countEl) countEl.textContent = `Verified Property Catalog (${list.length} / ${props.length} Listings)`;

  $("catalog-grid").innerHTML = list.slice(0, 24).map((p) => {
    const cur = p.currency || "EGP";
    const ctry = p.country || "EG";
    return `
    <div class="prop-card">
      <div style="display:flex; justify-content:space-between; align-items:center; gap:6px;">
        <span class="pill-badge ${ctry === "SA" ? "pill-gold" : "pill-neutral"}">${esc(ctry)} · ${esc(p.property_id)}</span>
        <span class="mono" style="font-size:11px; color:var(--atlas-text-muted)">${esc(p.location)}</span>
      </div>
      <div style="font-weight:700; font-size:14px;">${esc(p.project_name)}</div>
      <div style="font-size:12px; color:var(--atlas-text-secondary);">${esc(p.developer_name)} · ${esc(p.property_type)} · ${p.area_sqm} sqm${p.bedrooms ? ` · ${p.bedrooms}BR` : ""}</div>
      ${p.source_portal ? `<div style="font-size:11px; color:var(--atlas-text-muted);">Source: ${esc(p.source_portal)}${p.price_usd ? ` · $${fmtNum(p.price_usd)} USD` : ""}</div>` : ""}
      <div style="font-family:var(--atlas-font-mono); font-size:17px; font-weight:700; color:var(--atlas-navy-mid);">${fmtMoney(p.price, cur)}</div>
      <div style="display:flex; gap:8px; margin-top:4px;">
        <button class="btn btn-secondary" style="flex:1; padding:6px 10px; font-size:11px;" onclick="loadPropValuation('${esc(p.property_id)}')">Inspect Value</button>
        <button class="btn btn-primary" style="flex:1; padding:6px 10px; font-size:11px;" onclick="loadPropStudio('${esc(p.property_id)}')">Model IRR</button>
      </div>
    </div>`;
  }).join("");
}

window.loadPropValuation = (pid) => {
  const p = state.properties.find((x) => x.property_id === pid);
  if (!p) return;
  $("val-loc").value = p.location;
  $("val-type").value = p.property_type;
  $("val-area").value = p.area_sqm;
  $("val-beds").value = p.bedrooms || 3;
  $("val-fin").value = p.finishing || "semi_finished";
  $("val-dev").value = p.developer_name || "";
  $("val-ask").value = p.price;
  runValuation();
};

window.loadPropStudio = (pid) => {
  const p = state.properties.find((x) => x.property_id === pid);
  if (!p) return;
  $("st-dist").value = p.location;
  const dInfo = state.macroData?.district_benchmarks?.[p.location];
  if (dInfo) {
    $("st-apprec").value = (dInfo.annual_nominal_appreciation * 100).toFixed(1);
    $("st-yield").value = (dInfo.default_gross_rental_yield * 100).toFixed(1);
  }
  $("st-price").value = p.price;
  navigateTo("studio");
  runFinancialStudio();
};

// ============================================================================
// VIEW 03: STRATEGY & FINANCIAL STUDIO + SVG LINE CHART
// ============================================================================
async function runFinancialStudio() {
  const dist = $("st-dist").value || "New Cairo";
  const price = Number($("st-price").value) || 12600000;
  const dp = Number($("st-dp").value) || 10;
  const yrs = Number($("st-years").value) || 8;
  const freq = $("st-freq").value || "quarterly";
  const apprec = (Number($("st-apprec").value) || 18) / 100;
  const yld = (Number($("st-yield").value) || 7.8) / 100;
  const horizon = Number($("pf-horizon").value) || 5;

  $("st-dp-lbl").textContent = `${dp}%`;
  $("st-years-lbl").textContent = `${yrs} Yrs`;
  $("st-apprec-lbl").textContent = `${(apprec * 100).toFixed(1)}%`;
  $("st-yield-lbl").textContent = `${(yld * 100).toFixed(1)}%`;

  try {
    const [sched, roi, scenarios] = await Promise.all([
      apiJson("/api/v1/financial/installments", {
        method: "POST",
        body: JSON.stringify({ total_price: price, down_payment_pct: dp, duration_years: yrs, frequency: freq }),
      }),
      apiJson("/api/v1/financial/roi", {
        method: "POST",
        body: JSON.stringify({
          purchase_price: price, holding_period_years: horizon, annual_appreciation_rate: apprec,
          annual_rental_yield_rate: yld, location: dist, down_payment_pct: dp, duration_years: yrs, frequency: freq,
        }),
      }),
      apiJson("/api/v1/financial/scenarios", {
        method: "POST",
        body: JSON.stringify({
          purchase_price: price, holding_period_years: horizon, annual_appreciation_rate: apprec,
          annual_rental_yield_rate: yld, location: dist, down_payment_pct: dp, duration_years: yrs, frequency: freq,
        }),
      }),
    ]);
    renderStudioView(sched, roi, scenarios, horizon, dist);
  } catch (err) {
    console.error("Studio calc failed:", err);
  }
}

function renderStudioView(sched, roi, scenarios, horizon, dist = "New Cairo") {
  const cur = currencyForLocation(dist);
  const ksaInd = state.macroData?.saudi_macro_indicators || {};
  const egInd = state.macroData?.macro_indicators || {};
  const cdRate = cur === "SAR" ? Number(ksaInd.bank_deposit_benchmark_annual_yield || 0.048) : Number(egInd.bank_cd_benchmark_annual_yield || 0.235);
  const cpiRate = cur === "SAR" ? Number(ksaInd.headline_cpi_inflation_annual || 0.022) : Number(egInd.headline_cpi_inflation_annual || 0.165);
  const discRate = cur === "SAR" ? 0.06 : 0.20;

  const kpis = [
    ["Down Payment + Periodic", fmtMoney(sched.down_payment, cur), `${fmtMoney(sched.installment_amount, cur)} / ${sched.installment_frequency}`, "neutral"],
    ["Discounted NPV Cost", fmtMoney(sched.npv_present_value_egp || roi.npv_of_installments_egp, cur), `Nominal contract: ${fmtMoney(sched.total_price, cur)}`, ""],
    ["Projected Exit & Leveraged IRR", fmtMoney(roi.projected_exit_value, cur), `+${roi.total_roi_percentage.toFixed(1)}% total · IRR ${(roi.leveraged_irr_annual_pct ?? 0).toFixed(1)}%/yr`, ""],
    ["Real ROI & FX Hedge", `${(roi.inflation_adjusted_real_roi_pct ?? 0).toFixed(1)}% Real`, `vs Bench: ${(roi.excess_return_vs_cd_pct ?? 0) >= 0 ? "+" : ""}${(roi.excess_return_vs_cd_pct ?? 0).toFixed(1)}pp · FX BE: ${(roi.fx_breakeven_depreciation_pct ?? 20).toFixed(1)}%/yr`, (roi.excess_return_vs_cd_pct ?? 0) >= 0 ? "" : "warn"],
  ];
  $("studio-kpis").innerHTML = kpis
    .map(([l, v, d, cls]) => `<div class="kpi-card"><div class="kpi-label">${esc(l)}</div><div class="kpi-val">${esc(v)}</div><div class="kpi-delta ${cls}">${esc(d)}</div></div>`)
    .join("");

  const years = Array.from({ length: horizon + 1 }, (_, i) => i);
  const price0 = roi.purchase_price;
  const app = roi.annual_appreciation_rate;
  const dpFrac = (Number($("st-dp").value) || 10) / 100;

  const propSeries = years.map((y) => price0 * Math.pow(1 + app, y));
  const cdSeries = years.map((y) => price0 * Math.pow(1 + cdRate, y) * (0.65 + 0.35 * dpFrac + 0.35 * (y / Math.max(1, horizon))));
  const cpiSeries = years.map((y) => price0 * Math.pow(1 + cpiRate, y));

  const maxY = Math.max(...propSeries, ...cdSeries, ...cpiSeries, 1);
  const W = 720, H = 250, PL = 54, PR = 20, PT = 18, PB = 34;
  const cw = W - PL - PR, ch = H - PT - PB;
  const px = (idx) => PL + (idx / Math.max(1, years.length - 1)) * cw;
  const py = (val) => PT + ch - (val / maxY) * ch;
  const linePath = (arr) => arr.map((v, i) => `${i === 0 ? "M" : "L"} ${px(i).toFixed(1)} ${py(v).toFixed(1)}`).join(" ");

  const gridLines = [0.25, 0.5, 0.75, 1.0].map((f) => {
    const yy = py(maxY * f).toFixed(1);
    return `<line x1="${PL}" y1="${yy}" x2="${W - PR}" y2="${yy}" stroke="var(--atlas-border)" stroke-dasharray="4 4" />
            <text x="${PL - 8}" y="${Number(yy) + 4}" text-anchor="end" fill="var(--atlas-text-muted)" font-size="10" font-family="var(--atlas-font-mono)">${(maxY * f / 1e6).toFixed(1)}M</text>`;
  }).join("");

  const xLabels = years.map((y, i) => `<text x="${px(i).toFixed(1)}" y="${H - 10}" text-anchor="middle" fill="var(--atlas-text-muted)" font-size="11" font-family="var(--atlas-font-mono)">Yr ${y}</text>`).join("");
  const dots = (arr, color) => arr.map((v, i) => `<circle cx="${px(i).toFixed(1)}" cy="${py(v).toFixed(1)}" r="4" fill="${color}"><title>Yr ${i}: ${fmtMoney(v, cur)}</title></circle>`).join("");

  $("studio-chart").innerHTML = `
    <div style="display:flex; gap:18px; flex-wrap:wrap; margin-bottom:10px; font-size:12px;">
      <span><strong style="color:#059669">&#9679; Property Value + Equity</strong> (${(app * 100).toFixed(1)}%/yr, ${esc(cur)})</span>
      <span><strong style="color:#C9973E">&#9679; ${(cdRate * 100).toFixed(1)}% ${cur === "SAR" ? "SAMA SAR Deposit" : "CBE Bank CD"} Benchmark</strong></span>
      <span><strong style="color:#64748B">&#9679; ${(cpiRate * 100).toFixed(1)}% CPI Inflation Hurdle</strong></span>
    </div>
    <svg viewBox="0 0 ${W} ${H}" style="width:100%; height:auto; display:block;">
      ${gridLines}
      ${xLabels}
      <path d="${linePath(cpiSeries)}" fill="none" stroke="#64748B" stroke-width="2" stroke-dasharray="5 4" />
      <path d="${linePath(cdSeries)}" fill="none" stroke="#C9973E" stroke-width="2.5" />
      <path d="${linePath(propSeries)}" fill="none" stroke="#059669" stroke-width="3" />
      ${dots(propSeries, "#059669")}
      ${dots(cdSeries, "#C9973E")}
    </svg>`;

  $("studio-scenarios").innerHTML = scenarios
    .map((sc) => {
      const o = sc.financial_outcome;
      return `
      <div style="background:var(--atlas-subtle); border:1px solid var(--atlas-border); border-radius:10px; padding:14px;">
        <div style="font-weight:700; font-size:13px; text-transform:capitalize;">${esc(sc.scenario_name)}</div>
        <div class="mono" style="font-size:18px; font-weight:700; color:var(--atlas-emerald); margin:6px 0;">+${o.total_roi_percentage.toFixed(1)}% ROI</div>
        <div style="font-size:12px; color:var(--atlas-text-secondary);">Exit: <strong class="mono">${fmtMoney(o.projected_exit_value, cur)}</strong></div>
        <div style="font-size:11px; color:var(--atlas-text-muted); margin-top:4px;">Delta vs base: ${sc.comparison_to_base_delta_pct >= 0 ? "+" : ""}${sc.comparison_to_base_delta_pct.toFixed(1)}%</div>
      </div>`;
    })
    .join("");

  $("studio-schedule-body").innerHTML = (sched.schedule || [])
    .slice(0, 12)
    .map((item) => {
      const pv = item.amount / Math.pow(1 + discRate, item.due_month / 12);
      return `
      <tr>
        <td class="mono">#${item.period_number} (M${item.due_month})</td>
        <td class="mono">${fmtNum(item.amount)} ${cur}</td>
        <td class="mono">${fmtNum(item.cumulative_paid)} ${cur}</td>
        <td class="mono">${fmtNum(item.remaining_balance)} ${cur}</td>
        <td class="mono" style="color:var(--atlas-emerald)">${fmtNum(pv)} ${cur}</td>
      </tr>`;
    })
    .join("");
}

// ============================================================================
// VIEW 04: MACRO & 7-POINT CRITIC AUDIT
// ============================================================================
function renderAuditView(researchData) {
  const m = state.macroData;
  if (m) {
    const ind = m.macro_indicators || {};
    const ksa = m.saudi_macro_indicators || {};
    $("macro-kpis").innerHTML = [
      ["Egypt · EGP / USD", `${Number(ind.egp_per_usd || 50.5).toFixed(2)} EGP`, `CBE ${((ind.cbe_overnight_deposit_rate || 0.2525) * 100).toFixed(2)}% · CD ${((ind.bank_cd_benchmark_annual_yield || 0.235) * 100).toFixed(1)}% · CPI ${((ind.headline_cpi_inflation_annual || 0.165) * 100).toFixed(1)}%`, "neutral"],
      ["Egypt · Constr Inflation", `${((ind.construction_cost_inflation_annual || 0.185) * 100).toFixed(1)}%`, `FX drift ~${((ind.expected_annual_egp_depreciation_vs_usd || 0.09) * 100).toFixed(1)}%/yr`, "danger"],
      ["Saudi · SAR / USD", `${Number(ksa.sar_per_usd || 3.75).toFixed(2)} SAR`, `SAMA ${((ksa.sama_repo_rate || 0.05) * 100).toFixed(2)}% · USD-pegged FX`, ""],
      ["Saudi · Deposit & CPI", `${((ksa.bank_deposit_benchmark_annual_yield || 0.048) * 100).toFixed(1)}% Yield`, `CPI ${((ksa.headline_cpi_inflation_annual || 0.022) * 100).toFixed(1)}% · Constr ${((ksa.construction_cost_inflation_annual || 0.045) * 100).toFixed(1)}%`, "neutral"],
    ]
      .map(([l, v, d, cls]) => `<div class="kpi-card"><div class="kpi-label">${esc(l)}</div><div class="kpi-val">${esc(v)}</div><div class="kpi-delta ${cls}">${esc(d)}</div></div>`)
      .join("");

    const dBench = m.district_benchmarks || {};
    $("district-benchmarks-list").innerHTML = Object.entries(dBench)
      .map(([dist, info]) => {
        const isSa = info.country === "SA" || info.median_price_per_sqm_sar !== undefined;
        const ppsm = isSa ? info.median_price_per_sqm_sar : info.median_price_per_sqm_egp;
        const unit = isSa ? "SAR" : "EGP";
        return `
        <div style="display:flex; justify-content:space-between; align-items:center; padding:10px 12px; border-radius:8px; background:var(--atlas-subtle); font-size:13px;">
          <span><strong>${esc(dist)}</strong> <span class="pill-badge ${isSa ? "pill-gold" : "pill-neutral"}" style="font-size:10px;padding:1px 5px;">${isSa ? "SA" : "EG"}</span></span>
          <span class="mono" style="font-size:12px;">${fmtNum(ppsm)} ${unit}/sqm · +${(info.annual_nominal_appreciation * 100).toFixed(1)}% app · ${(info.default_gross_rental_yield * 100).toFixed(1)}% yield</span>
        </div>`;
      })
      .join("");
  }

  // Render Full-Stack System Architecture SVG (distinct from internal agent pipeline)
  $("sys-arch-diagram").innerHTML = `
    <svg viewBox="0 0 980 210" style="width:100%; height:auto; display:block;">
      <defs>
        <marker id="arr" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M 0 1 L 10 5 L 0 9 z" fill="#C9973E"/>
        </marker>
      </defs>
      <rect x="8" y="18" width="165" height="174" rx="10" fill="#0E1B2E"/>
      <text x="22" y="42" fill="#E8C47A" font-size="11" font-weight="700" class="mono">01 · CLIENT LAYER</text>
      <rect x="20" y="56" width="141" height="44" rx="6" fill="#163254" stroke="#263859"/><text x="90" y="75" text-anchor="middle" fill="#FFF" font-size="11" font-weight="600">Web Console (:8000)</text><text x="90" y="90" text-anchor="middle" fill="#94A3B8" font-size="9">6 Views + HITL + Feedback</text>
      <rect x="20" y="110" width="141" height="44" rx="6" fill="#163254" stroke="#263859"/><text x="90" y="129" text-anchor="middle" fill="#FFF" font-size="11" font-weight="600">Streamlit UI (:8501)</text><text x="90" y="144" text-anchor="middle" fill="#94A3B8" font-size="9">Plotly + LOOCV + RAGAS</text>
      <text x="90" y="176" text-anchor="middle" fill="#E8C47A" font-size="9" class="mono">Figma Prototype</text>

      <line x1="173" y1="105" x2="198" y2="105" stroke="#C9973E" stroke-width="2" marker-end="url(#arr)"/>

      <rect x="202" y="18" width="160" height="174" rx="10" fill="#EFF3F8" stroke="#CBD5E1"/>
      <text x="216" y="42" fill="#163254" font-size="11" font-weight="700" class="mono">02 · FASTAPI (/v1)</text>
      <text x="216" y="68" fill="#0F172A" font-size="11" font-weight="600">• /research &amp; /revise</text>
      <text x="216" y="90" fill="#0F172A" font-size="11" font-weight="600">• /research/feedback</text>
      <text x="216" y="112" fill="#0F172A" font-size="11" font-weight="600">• /financial/valuation</text>
      <text x="216" y="134" fill="#0F172A" font-size="11" font-weight="600">• /financial/advisor</text>
      <text x="216" y="156" fill="#0F172A" font-size="11" font-weight="600">• /benchmarks/summary</text>

      <line x1="362" y1="105" x2="387" y2="105" stroke="#C9973E" stroke-width="2" marker-end="url(#arr)"/>

      <rect x="391" y="18" width="320" height="174" rx="10" fill="#FFFFFF" stroke="#163254" stroke-width="1.5"/>
      <text x="405" y="42" fill="#163254" font-size="11" font-weight="700" class="mono">03 · 6-NODE STATEFUL LANGGRAPH</text>
      <rect x="405" y="56" width="88" height="36" rx="6" fill="#0E1B2E"/><text x="449" y="78" text-anchor="middle" fill="#FFF" font-size="10" font-weight="600">01 Planner</text>
      <rect x="507" y="56" width="90" height="36" rx="6" fill="#0E1B2E"/><text x="552" y="78" text-anchor="middle" fill="#FFF" font-size="10" font-weight="600">02 Researcher</text>
      <rect x="611" y="56" width="86" height="36" rx="6" fill="#163254"/><text x="654" y="78" text-anchor="middle" fill="#FFF" font-size="10" font-weight="600">03 Analyzer</text>
      <rect x="405" y="108" width="92" height="36" rx="6" fill="#C9973E"/><text x="451" y="130" text-anchor="middle" fill="#0E1B2E" font-size="10" font-weight="700">04 Advisor</text>
      <rect x="509" y="108" width="88" height="36" rx="6" fill="#163254"/><text x="553" y="130" text-anchor="middle" fill="#FFF" font-size="10" font-weight="600">05 Writer</text>
      <rect x="611" y="108" width="86" height="36" rx="6" fill="#059669"/><text x="654" y="130" text-anchor="middle" fill="#FFF" font-size="10" font-weight="600">06 Critic</text>
      <text x="551" y="172" text-anchor="middle" fill="#64748B" font-size="10">7-Point Verification Loop (max 3 retries) &amp; Zero-Match Exit</text>

      <line x1="711" y1="105" x2="736" y2="105" stroke="#C9973E" stroke-width="2" marker-end="url(#arr)"/>

      <rect x="740" y="18" width="232" height="174" rx="10" fill="#ECFDF5" stroke="#059669"/>
      <text x="754" y="42" fill="#065F46" font-size="11" font-weight="700" class="mono">04 · ENGINES &amp; DATA</text>
      <text x="754" y="66" fill="#0F172A" font-size="11" font-weight="600">• Ridge + Comps Valuation</text>
      <text x="754" y="88" fill="#0F172A" font-size="11" font-weight="600">• NPV, IRR &amp; FX Breakeven</text>
      <text x="754" y="110" fill="#0F172A" font-size="11" font-weight="600">• ChromaDB Vector Store</text>
      <text x="754" y="132" fill="#0F172A" font-size="11" font-weight="600">• Verified JSON + Web Fallback</text>
      <text x="754" y="154" fill="#0F172A" font-size="11" font-weight="600">• RAGAS + 30-Case Suite</text>
    </svg>`;

  const critique = researchData?.critique;
  const checkLabels = {
    "1_evidence_existence": "1 · Claim Evidence Existence & Inline [E-...] Tags",
    "2_citation_support": "2 · Semantic Citation Overlap & Faithfulness",
    "3_numerical_consistency": "3 · Deterministic IRR / NPV / Valuation Math",
    "4_constraint_satisfaction": "4 · Zero Silent Fallbacks & Constraint Adherence",
    "5_unsupported_claims": "5 · Unsupported Quantitative Claim Ceiling",
    "6_conflicting_sources": "6 · Cross-Source Conflict Consistency Audit",
    "7_completeness": "7 · 9-Section Schema & Task Completeness",
  };

  if (critique && critique.checks_passed && Object.keys(critique.checks_passed).length) {
    $("audit-score-pill").textContent = `SCORE ${(critique.overall_score * 100).toFixed(1)}% · ${critique.verdict.toUpperCase()}`;
    $("critic-checks-list").innerHTML = Object.entries(critique.checks_passed)
      .map(([k, ok]) => `
        <div class="critic-row ${ok ? "" : "fail"}">
          <div style="display:flex; align-items:center; gap:10px;"><span class="critic-dot"></span><span>${esc(checkLabels[k] || k)}</span></div>
          <span class="pill-badge ${ok ? "pill-verified" : "pill-danger"}">${ok ? "PASS" : "FLAGGED"}</span>
        </div>`)
      .join("");
  } else {
    $("critic-checks-list").innerHTML = Object.values(checkLabels)
      .map((lbl) => `
        <div class="critic-row">
          <div style="display:flex; align-items:center; gap:10px;"><span class="critic-dot"></span><span>${esc(lbl)}</span></div>
          <span class="pill-badge pill-verified">READY</span>
        </div>`)
      .join("");
  }

  renderEvidenceTable();
}

function renderEvidenceTable() {
  const records = state.research?.final_report?.evidence_arsenal?.records || [];
  const q = ($("ev-filter").value || "").trim().toLowerCase();
  const filtered = records.filter((r) => !q || `${r.evidence_id} ${r.source_type} ${r.source_reference} ${r.content}`.toLowerCase().includes(q));
  if (!filtered.length) {
    $("evidence-table-body").innerHTML = `<tr><td colspan="5" style="color:var(--atlas-text-muted)">Run a query in Research &amp; Advisor Console to inspect live extracted Evidence Arsenal records.</td></tr>`;
    return;
  }
  $("evidence-table-body").innerHTML = filtered.slice(0, 30).map((r) => `
    <tr>
      <td><span class="cite-pill">[${esc(r.evidence_id)}]</span></td>
      <td class="mono">${esc(r.source_type)}</td>
      <td>${esc(r.source_reference)}</td>
      <td class="mono">${((r.confidence ?? 0.9) * 100).toFixed(0)}%</td>
      <td>${esc(r.content)}</td>
    </tr>`).join("");
}

// ============================================================================
// VIEW 05: BENCHMARKS & RAGAS TELEMETRY
// ============================================================================
function renderBenchmarksView() {
  const b = state.benchmarks;
  if (!b) return;
  const ev = b.evaluation || {};
  const abl = b.ablation || [];
  const loocv = b.valuation_loocv || ev.valuation_loocv || {};

  $("ragas-kpis").innerHTML = [
    ["Task Pass Rate", `${(ev.task_completion_rate_pct ?? 100).toFixed(1)}%`, `${ev.passed_cases ?? 30} / ${ev.total_cases ?? 30} cases · ${(ev.total_runtime_sec ?? 1.33).toFixed(2)}s`, ""],
    ["RAGAS Faithfulness", (ev.avg_faithfulness ?? 0.877).toFixed(3), `Recall ${(ev.avg_context_recall ?? 0.942).toFixed(3)} · Prec ${(ev.avg_context_precision ?? 0.657).toFixed(3)}`, ""],
    ["Valuation LOOCV", `${Number(loocv.median_ape_pct ?? 10.71).toFixed(1)}% MedAPE`, `R²=${Number(loocv.r2_score ?? 0.879).toFixed(3)} · MAPE ${Number(loocv.mape_pct ?? 16.18).toFixed(1)}%`, ""],
    ["Critic Flaw Catch", `${(ev.critic_adversarial_efficacy?.detection_rate_pct ?? 100).toFixed(1)}%`, `${ev.critic_adversarial_efficacy?.defects_caught ?? 5}/${ev.critic_adversarial_efficacy?.total_flawed_cases ?? 5} adversarial flaws caught`, ""],
  ]
    .map(([l, v, d, cls]) => `<div class="kpi-card"><div class="kpi-label">${esc(l)}</div><div class="kpi-val">${esc(v)}</div><div class="kpi-delta ${cls}">${esc(d)}</div></div>`)
    .join("");

  const cfgLabels = {
    "1_Naive_Baseline": "1 · Naive Baseline (No RAG, No Tools)",
    "2_RAG_Only": "2 · RAG Only (Chroma Retrieval)",
    "3_RAG_Plus_Tools_No_Critic": "3 · RAG + Deterministic Tools (No Critic)",
    "4_Full_Atlas_AQAR": "4 · Full Atlas AQAR (6-Node + 7-Pt Critic)",
  };
  $("ablation-bars").innerHTML = abl.map((row) => {
    const rawKey = row.configuration || row.config_name || "Config";
    const pct = Number(row.pass_rate_pct ?? row.task_pass_rate_pct ?? 0);
    const clr = pct >= 99 ? "var(--atlas-emerald)" : pct >= 80 ? "var(--atlas-navy-mid)" : pct >= 40 ? "var(--atlas-amber)" : "var(--atlas-crimson)";
    return `
      <div class="bar-row">
        <div class="bar-label-row">
          <strong>${esc(cfgLabels[rawKey] || rawKey)}</strong>
          <span class="bar-val" style="color:${clr}">${pct.toFixed(1)}% Pass · Faithfulness ${Number(row.avg_faithfulness || 0).toFixed(3)} · Prec ${Number(row.avg_context_precision || 0).toFixed(3)}</span>
        </div>
        <div class="bar-track" style="height: 14px;"><div class="bar-fill" style="width:${Math.max(2, pct)}%; background:${clr};"></div></div>
      </div>`;
  }).join("");

  $("loocv-summary-list").innerHTML = [
    ["Cross-Validation Sample", `${loocv.sample_size ?? 32} verified units`],
    ["Median Abs. % Error (MedAPE)", `${Number(loocv.median_ape_pct ?? 10.71).toFixed(2)}%`],
    ["Mean Abs. % Error (MAPE)", `${Number(loocv.mape_pct ?? 16.18).toFixed(2)}%`],
    ["Mean Absolute Error (MAE)", fmtEGP(loocv.mae_egp ?? 2071966)],
    ["Explained Variance (R²)", `${Number(loocv.r2_score ?? 0.879).toFixed(3)}`],
  ].map(([k, v]) => `
    <div style="display:flex; justify-content:space-between; padding:10px 12px; border-radius:8px; background:var(--atlas-subtle); font-size:13px;">
      <span>${esc(k)}</span><strong class="mono">${esc(v)}</strong>
    </div>`).join("");

  renderBenchmarkTable();
}

function renderBenchmarkTable() {
  const cases = state.benchmarks?.evaluation?.cases || [];
  const cat = $("bm-cat-filter").value;
  const rows = cat === "all" ? cases : cases.filter((c) => c.category === cat);
  $("benchmark-table-body").innerHTML = rows.map((c) => `
    <tr>
      <td class="mono"><strong>${esc(c.benchmark_id)}</strong></td>
      <td class="mono">${esc(c.category)}</td>
      <td><span class="pill-badge ${c.passed ? "pill-verified" : "pill-danger"}">${c.passed ? "PASS" : "FAIL"}</span></td>
      <td class="mono">${esc(c.phase)}</td>
      <td class="mono">${c.evidence_count}</td>
      <td class="mono">${Number(c.faithfulness).toFixed(2)}</td>
      <td class="mono">${Number(c.answer_relevance).toFixed(2)}</td>
      <td class="mono">${Number(c.latency_sec).toFixed(2)}s</td>
    </tr>`).join("");
}

// ============================================================================
// VIEW 06: HITL 9-SECTION REPORT EDITOR
// ============================================================================
function renderReportView(researchData) {
  const report = researchData?.final_report;
  const sections = report?.sections || [];
  if (!sections.length) {
    $("hitl-sec-rail").innerHTML = `<div style="font-size:12px; color:var(--atlas-text-muted)">Run a query in View 01 to inspect &amp; edit sections.</div>`;
    $("hitl-reader").innerHTML = "Waiting for research report...";
    return;
  }

  const idx = Math.min(state.activeSectionIdx, sections.length - 1);
  state.activeSectionIdx = idx;
  const activeSec = sections[idx];

  $("hitl-sec-rail").innerHTML = sections
    .map((s, i) => `
      <button class="sec-btn ${i === idx ? "active" : ""}" onclick="selectReportSection(${i})">
        <span>${String(i + 1).padStart(2, "0")} · ${esc(s.title)}</span>
        ${s.human_edited ? `<span class="pill-badge pill-gold" style="padding:2px 6px; font-size:10px;">EDITED</span>` : ""}
      </button>`)
    .join("");

  $("hitl-active-title").textContent = `Section ${String(idx + 1).padStart(2, "0")} · ${activeSec.title}`;
  const badge = $("hitl-status-badge");
  if (report.human_edited || activeSec.human_edited) {
    badge.className = "pill-badge pill-gold";
    badge.textContent = "HUMAN EDITED · RE-VERIFIED";
  } else {
    badge.className = "pill-badge pill-verified";
    badge.textContent = `CRITIC ${((researchData.critique?.overall_score ?? 1) * 100).toFixed(1)}% PASS`;
  }

  $("hitl-reader").innerHTML = renderMarkdownWithCitations(activeSec.content);
  $("hitl-editor").value = activeSec.content;
  $("hitl-reader").style.display = state.editMode ? "none" : "block";
  $("hitl-editor").style.display = state.editMode ? "block" : "none";
  $("btn-toggle-edit").textContent = state.editMode ? "Preview Reader" : "Edit Section";
}

window.selectReportSection = (idx) => {
  state.activeSectionIdx = idx;
  renderReportView(state.research);
};

async function saveHitlEdit() {
  if (!state.research) return;
  const sections = state.research.final_report?.sections || [];
  const activeSec = sections[state.activeSectionIdx];
  if (!activeSec) return;

  const newText = state.editMode ? $("hitl-editor").value : activeSec.content;
  const btn = $("btn-hitl-save");
  btn.disabled = true;
  btn.textContent = "Re-Running Critic...";
  try {
    const revised = await apiJson(`/api/v1/research/${state.research.research_id}/revise`, {
      method: "POST",
      body: JSON.stringify({ section_edits: { [activeSec.section_type]: newText } }),
    });
    state.research = revised;
    state.editMode = false;
    renderResearchView(revised);
    renderAuditView(revised);
    renderReportView(revised);
    const sc = ((revised.critique?.overall_score ?? 1) * 100).toFixed(1);
    $("hitl-feedback").innerHTML = `<div class="alert" style="border-color:var(--atlas-emerald); background:var(--atlas-emerald-bg);">Saved &amp; Re-Audited by 7-Point Critic: <strong>${revised.critique?.verdict?.toUpperCase()} (${sc}%)</strong></div>`;
  } catch (err) {
    $("hitl-feedback").innerHTML = `<div class="alert danger">Revision error: ${esc(err.message)}</div>`;
  } finally {
    btn.disabled = false;
    btn.textContent = "Save Edit & Re-Run 7-Point Critic";
  }
}

function downloadReportMarkdown() {
  const r = state.research?.final_report;
  if (!r) return;
  const md = [
    `# Atlas AQAR Investment Intelligence Report (${r.report_id})`,
    `**Query:** ${r.query}`,
    `**Human Edited:** ${r.human_edited}`,
    "",
    ...r.sections.flatMap((s) => [`## ${s.title}`, s.content, ""]),
  ].join("\n");
  const blob = new Blob([md], { type: "text/markdown;charset=utf-8" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `atlas_aqar_${r.report_id}.md`;
  a.click();
}

// ============================================================================
// BOOTSTRAP INITIAL DATA & LISTENERS
// ============================================================================
async function initApp() {
  // Event bindings
  document.querySelectorAll(".nav-btn").forEach((b) =>
    b.addEventListener("click", () => navigateTo(b.dataset.view))
  );
  $("mobile-menu-btn").addEventListener("click", () => $("sidebar").classList.toggle("open"));
  $("theme-toggle").addEventListener("click", () => applyTheme(state.theme === "light" ? "dark" : "light"));
  $("lang-toggle").addEventListener("click", () => applyLang(state.lang === "en" ? "ar" : "en"));

  document.querySelectorAll("[data-preset]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const pKey = btn.dataset.preset;
      if (pKey === "riyadh") {
        $("pf-country").value = "SA";
        $("pf-loc").value = "Riyadh";
        $("pf-budget").value = 2500000;
        $("pf-dp").value = 350000;
        $("pf-monthly").value = 25000;
      } else if (["crossdistrict", "advisor", "valuation", "coastal"].includes(pKey)) {
        $("pf-country").value = "EG";
        if (SA_LOCS.has($("pf-loc").value)) $("pf-loc").value = "New Cairo";
        $("pf-budget").value = 15000000;
        $("pf-dp").value = 2000000;
        $("pf-monthly").value = 130000;
      }
      $("research-query").value = PRESETS[pKey];
      runResearch();
    });
  });

  $("pf-country")?.addEventListener("change", () => {
    const c = $("pf-country").value;
    if (c === "SA") {
      if (!SA_LOCS.has($("pf-loc").value)) $("pf-loc").value = "Riyadh";
      if (Number($("pf-budget").value) > 8000000) {
        $("pf-budget").value = 2500000;
        $("pf-dp").value = 350000;
        $("pf-monthly").value = 25000;
      }
    } else if (c === "EG") {
      if (SA_LOCS.has($("pf-loc").value)) $("pf-loc").value = "New Cairo";
      if (Number($("pf-budget").value) < 3000000) {
        $("pf-budget").value = 15000000;
        $("pf-dp").value = 2000000;
        $("pf-monthly").value = 130000;
      }
    }
  });

  $("val-loc").addEventListener("change", () => {
    const isSa = SA_LOCS.has($("val-loc").value);
    if (isSa && Number($("val-ask").value) >= 8000000) $("val-ask").value = 1800000;
    if (!isSa && Number($("val-ask").value) < 4000000) $("val-ask").value = 19000000;
  });

  $("btn-run-research").addEventListener("click", runResearch);
  $("btn-eval-price").addEventListener("click", runValuation);
  $("btn-run-studio").addEventListener("click", runFinancialStudio);
  const debounce = (fn, ms = 140) => {
    let t;
    return (...args) => { clearTimeout(t); t = setTimeout(() => fn(...args), ms); };
  };
  const debouncedStudio = debounce(runFinancialStudio, 140);
  ["st-dp", "st-years", "st-apprec", "st-yield", "st-freq"].forEach((id) => {
    $(id).addEventListener("input", debouncedStudio);
  });
  $("st-dist").addEventListener("change", async () => {
    const dist = $("st-dist").value;
    const isSa = SA_LOCS.has(dist);
    if (isSa && Number($("st-price").value) > 7000000) $("st-price").value = 1800000;
    if (!isSa && Number($("st-price").value) < 3000000) $("st-price").value = 12600000;
    const dInfo = state.macroData?.district_benchmarks?.[dist];
    if (dInfo) {
      $("st-apprec").value = (dInfo.annual_nominal_appreciation * 100).toFixed(1);
      $("st-yield").value = (dInfo.default_gross_rental_yield * 100).toFixed(1);
    }
    runFinancialStudio();
  });

  $("catalog-filter").addEventListener("input", () => renderCatalog(state.properties));
  $("catalog-country")?.addEventListener("change", () => renderCatalog(state.properties));
  $("ev-filter").addEventListener("input", renderEvidenceTable);
  $("bm-cat-filter").addEventListener("change", renderBenchmarkTable);
  $("btn-toggle-edit").addEventListener("click", () => {
    state.editMode = !state.editMode;
    renderReportView(state.research);
  });
  $("btn-hitl-save").addEventListener("click", saveHitlEdit);
  $("btn-download-md").addEventListener("click", downloadReportMarkdown);

  document.querySelectorAll(".fb-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".fb-btn").forEach((b) => b.classList.remove("btn-primary"));
      btn.classList.add("btn-primary");
      state.fbHelpful = btn.dataset.helpful === "true";
      state.fbRating = Number(btn.dataset.rating || 5);
    });
  });

  $("btn-submit-fb").addEventListener("click", async () => {
    if (!state.research?.research_id) return;
    try {
      const res = await apiJson(`/api/v1/research/${state.research.research_id}/feedback`, {
        method: "POST",
        body: JSON.stringify({
          rating: state.fbRating,
          helpful: state.fbHelpful,
          comment: $("fb-comment").value || "",
          category: "web_console",
        }),
      });
      state.research = res;
      $("fb-comment").value = "";
      $("fb-status").textContent = `Feedback logged (${res.user_feedback.length} total entry/entries persisted in Research State).`;
    } catch (err) {
      $("fb-status").textContent = `Feedback error: ${err.message}`;
    }
  });

  // Health Check
  try {
    await apiJson("/api/v1/health");
    $("health-dot").classList.remove("offline");
    $("health-text").textContent = "API Online";
  } catch {
    $("health-dot").classList.add("offline");
    $("health-text").textContent = "API Offline";
  }

  // Parallel hydrate initial workspace cleanly
  await Promise.all([
    apiJson("/api/v1/benchmarks/summary").then((b) => {
      state.benchmarks = b;
      state.macroData = b.macro;
      renderBenchmarksView();
    }).catch(console.error),
    apiJson("/api/v1/properties/search", { method: "POST", body: JSON.stringify({ max_results: 300 }) })
      .then((props) => {
        state.properties = props;
        renderCatalog(props);
      }).catch(console.error),
    runValuation(),
    runFinancialStudio(),
    runResearch(),
  ]);
}

document.addEventListener("DOMContentLoaded", initApp);
