"""
app_streamlit.py  —  SAP Incident Router  (Streamlit)
------------------------------------------------------
Deploy free at: https://streamlit.io/cloud
Run locally:    streamlit run app_streamlit.py
"""

import sys
import time
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).parent / "sap_router"))
import router  # noqa: E402

# ── Page config ───────────────────────────────────────────────────────────────
st.set_page_config(
    page_title = "SAP Incident Router",
    page_icon  = "🔀",
    layout     = "wide",
    initial_sidebar_state = "collapsed",
)

# ── Custom CSS ────────────────────────────────────────────────────────────────
st.markdown("""
<style>
  /* Dark background */
  .stApp { background-color: #0f1117; color: #e8eaf0; }
  section[data-testid="stSidebar"] { display: none; }

  /* Header */
  .app-header {
    background: #1a1d27;
    border-radius: 12px;
    padding: 20px 28px;
    margin-bottom: 24px;
    border: 1px solid #2e3347;
  }
  .app-header h1 { color: #e8eaf0; font-size: 26px; margin: 0; }
  .app-header p  { color: #6b7280; margin: 4px 0 0; font-size: 14px; }

  /* Result card */
  .result-card {
    background: #1a1d27;
    border-radius: 12px;
    padding: 20px 24px;
    border: 2px solid #4f8ef7;
    margin-bottom: 16px;
  }
  .result-card h2 { color: #e8eaf0; margin: 0 0 4px; font-size: 20px; }
  .result-card .label { color: #4f8ef7; font-size: 11px; font-weight: 700; letter-spacing: 1px; margin-bottom: 6px; }

  /* Secondary card */
  .secondary-card {
    background: #1a1d27;
    border-radius: 10px;
    padding: 16px 20px;
    border: 1px solid #a78bfa;
    margin-bottom: 12px;
  }

  /* Warning box */
  .ambig-box {
    background: #2d2416;
    border: 1px solid #f59e0b;
    border-radius: 8px;
    padding: 12px 16px;
    color: #f59e0b;
    font-size: 13px;
    margin-bottom: 12px;
  }

  /* Co-owner box */
  .coowner-box {
    background: #1a2520;
    border: 1px solid #34d399;
    border-radius: 8px;
    padding: 12px 16px;
    color: #34d399;
    font-size: 13px;
    margin-bottom: 12px;
  }

  /* Pills */
  .pill {
    display: inline-block;
    border-radius: 20px;
    padding: 3px 12px;
    font-size: 12px;
    font-weight: 600;
    margin-right: 8px;
  }
  .pill-blue   { background: #4f8ef722; color: #4f8ef7; }
  .pill-green  { background: #34d39922; color: #34d399; }
  .pill-orange { background: #f59e0b22; color: #f59e0b; }
  .pill-muted  { background: #6b728022; color: #6b7280; }

  /* Score bars */
  .score-row { display: flex; align-items: center; gap: 10px; margin: 4px 0; font-size: 13px; }
  .score-label { width: 80px; color: #e8eaf0; }
  .score-bar-bg { flex: 1; background: #22263a; border-radius: 4px; height: 8px; }
  .score-bar-fill { height: 8px; border-radius: 4px; background: #4f8ef7; }
  .score-val { width: 40px; color: #6b7280; text-align: right; }

  /* Section headers */
  .section-hdr {
    color: #4f8ef7;
    font-size: 12px;
    font-weight: 700;
    letter-spacing: 0.5px;
    margin: 20px 0 8px;
    border-bottom: 1px solid #2e3347;
    padding-bottom: 4px;
  }

  /* KV rows */
  .kv { display: flex; gap: 12px; font-size: 13px; margin: 3px 0; }
  .kv-key { color: #6b7280; min-width: 140px; }
  .kv-val { color: #e8eaf0; }

  /* Text area */
  textarea { background: #1a1d27 !important; color: #e8eaf0 !important; }

  /* Button */
  div.stButton > button {
    background: #4f8ef7;
    color: white;
    border: none;
    border-radius: 8px;
    font-weight: 700;
    font-size: 15px;
    padding: 10px 32px;
    width: 100%;
  }
  div.stButton > button:hover { background: #3a7be0; }

  /* Footer */
  .footer {
    text-align: center;
    color: #6b7280;
    font-size: 12px;
    margin-top: 40px;
    padding-top: 16px;
    border-top: 1px solid #2e3347;
  }
</style>
""", unsafe_allow_html=True)


# ── Header ────────────────────────────────────────────────────────────────────
st.markdown("""
<div class="app-header">
  <h1>🔀 SAP Incident Router</h1>
  <p>Paste any SAP incident description · Get the correct APPS-SAP-SUPPORT-* group instantly · 84% accuracy · 13,967 training records</p>
</div>
""", unsafe_allow_html=True)


# ── Load model (cached) ───────────────────────────────────────────────────────
@st.cache_resource(show_spinner="Loading model (first run only)…")
def load_model():
    router._get_model()
    return True

load_model()


# ── Layout ────────────────────────────────────────────────────────────────────
left, right = st.columns([1, 1], gap="large")

with left:
    st.markdown('<div class="section-hdr">TICKET DESCRIPTION</div>', unsafe_allow_html=True)
    ticket = st.text_area(
        label       = "ticket",
        label_visibility = "collapsed",
        placeholder = "Paste the full incident text — T-codes, error messages and description all help.\n\nExample:\nUser cannot post GR in MIGO. Movement type 101. Error: no authorisation.",
        height      = 280,
        key         = "ticket_input",
    )

    analyse_clicked = st.button("Analyse →", type="primary", use_container_width=True)

    st.markdown('<div class="section-hdr">EXAMPLE TICKETS</div>', unsafe_allow_html=True)
    examples = [
        ("🔐 Auth",    "User cannot access MIGO. SU53 shows missing auth for M_MSEG_BWA movement type 101."),
        ("📦 WM",      "3PL replenishment not creating transfer order in VL31N. WM movement type 101 inbound delivery."),
        ("💰 FI",      "Invoice 1900123456 stuck in VIM workflow. Approver not notified. Document parked via FB60."),
        ("🔗 EDI",     "EDI 856 IDOC inbound failed. Partner profile not found. Message type DESADV port EDIPORT01."),
        ("🚚 SD",      "Delivery VL02N cannot be posted. Picking not confirmed. Customer order 0000123456."),
        ("⚙️ TECH",    "SM37 job ZSALES_EXTRACT failed. ST22 short dump DBIF_RSQL_INVALID_CURSOR line 245."),
    ]
    for label, ex in examples:
        if st.button(f"{label}", key=ex, use_container_width=True):
            st.session_state["ticket_input"] = ex
            st.rerun()

with right:
    st.markdown('<div class="section-hdr">ANALYSIS RESULT</div>', unsafe_allow_html=True)

    if analyse_clicked and ticket.strip():
        with st.spinner("Analysing…"):
            t0     = time.time()
            result = router.analyse(ticket)
            ms     = (time.time() - t0) * 1000

        s3 = result["step3"]
        s1 = result["step1"]
        s2 = result["step2"]

        primary   = s3.get("suggested_group", "")
        secondary = s3.get("secondary_group")
        ambiguous = s3.get("ambiguous", False)
        issue     = s3.get("issue_type", "")
        conf      = s3.get("clf_confidence", 0)
        fo        = s3.get("functional_owner")

        # ── Primary card ──────────────────────────────────────────────────────
        label_text = "SUGGESTED GROUP" if not ambiguous else "PRIMARY GROUP"
        st.markdown(f"""
<div class="result-card">
  <div class="label">{label_text}</div>
  <h2>{primary}</h2>
</div>""", unsafe_allow_html=True)

        # ── Secondary ─────────────────────────────────────────────────────────
        if ambiguous and secondary:
            st.markdown(f"""
<div class="secondary-card">
  <div style="color:#a78bfa;font-size:11px;font-weight:700;letter-spacing:1px;margin-bottom:4px">SECONDARY GROUP</div>
  <div style="color:#e8eaf0;font-size:16px;font-weight:700">{secondary}</div>
</div>""", unsafe_allow_html=True)
            st.markdown("""<div class="ambig-box">⚠️ Mixed signals — both groups may need to collaborate. Review and assign to whichever team owns the root issue.</div>""", unsafe_allow_html=True)

        # ── Functional co-owner ───────────────────────────────────────────────
        if fo:
            st.markdown(f"""<div class="coowner-box">↪ Also loop in &nbsp;<strong>{fo}</strong></div>""", unsafe_allow_html=True)

        # ── Pills ─────────────────────────────────────────────────────────────
        conf_cls = "pill-green" if conf > 0.6 else "pill-orange"
        st.markdown(f"""
<span class="pill pill-blue">📋 {issue}</span>
<span class="pill {conf_cls}">Classifier {conf:.0%}</span>
<span class="pill pill-muted">⏱ {ms:.0f} ms</span>
""", unsafe_allow_html=True)

        # ── Step 1 ────────────────────────────────────────────────────────────
        st.markdown('<div class="section-hdr">STEP 1 — SAP CONTEXT</div>', unsafe_allow_html=True)
        tcodes  = s1.get("transaction_codes", [])
        progs   = s1.get("program_names", [])
        cands   = s1.get("initial_candidates", [])
        st.markdown(f"""
<div class="kv"><span class="kv-key">T-codes found</span><span class="kv-val">{', '.join(tcodes) if tcodes else '—'}</span></div>
<div class="kv"><span class="kv-key">Programs found</span><span class="kv-val">{', '.join(progs) if progs else '—'}</span></div>
<div class="kv"><span class="kv-key">T-code candidates</span><span class="kv-val">{', '.join(c.replace('APPS-SAP-SUPPORT-','') for c in cands) if cands else '—'}</span></div>
""", unsafe_allow_html=True)

        # ── Step 2 ────────────────────────────────────────────────────────────
        st.markdown('<div class="section-hdr">STEP 2 — KEYWORD DETECTION</div>', unsafe_allow_html=True)
        func_kw = s2.get("functional_keywords", [])
        tech_kw = s2.get("technical_keywords", [])
        signals = s2.get("signals", [])
        st.markdown(f"""
<div class="kv"><span class="kv-key">Functional</span><span class="kv-val">{', '.join(func_kw) if func_kw else '—'}</span></div>
<div class="kv"><span class="kv-key">Technical</span><span class="kv-val">{', '.join(tech_kw) if tech_kw else '—'}</span></div>
""", unsafe_allow_html=True)
        if signals:
            for sig in signals[:5]:
                parts = sig.split("→")
                txt = f"<code>{parts[0].strip()}</code> → {parts[1].strip()}" if len(parts) == 2 else sig
                st.markdown(f'<div class="kv"><span class="kv-key"></span><span class="kv-val">• {txt}</span></div>', unsafe_allow_html=True)

        # ── Step 3 vote bars ──────────────────────────────────────────────────
        st.markdown('<div class="section-hdr">STEP 3 — BLENDED VOTE SCORES</div>', unsafe_allow_html=True)
        vote_scores = s3.get("vote_scores", {})
        max_score   = max(vote_scores.values(), default=1)
        for g, score in list(vote_scores.items())[:7]:
            short = g.replace("APPS-SAP-SUPPORT-", "")
            pct   = int((score / max_score) * 100)
            st.markdown(f"""
<div class="score-row">
  <span class="score-label">{short}</span>
  <div class="score-bar-bg"><div class="score-bar-fill" style="width:{pct}%"></div></div>
  <span class="score-val">{score:.2f}</span>
</div>""", unsafe_allow_html=True)

        # ── Semantic match ─────────────────────────────────────────────────────
        sem = s3.get("top_semantic_match", "")
        sim = s3.get("top_similarity", 0)
        if sem:
            st.markdown('<div class="section-hdr">CLOSEST SEMANTIC MATCH</div>', unsafe_allow_html=True)
            st.markdown(f"""
<div style="background:#1a1d27;border:1px solid #2e3347;border-radius:8px;padding:12px 16px;">
  <div style="color:#6b7280;font-family:Consolas,monospace;font-size:12px">"{sem[:220]}{'…' if len(sem)>220 else ''}"</div>
  <div style="color:#4f8ef7;font-size:12px;margin-top:6px">Similarity: {sim:.3f}</div>
</div>""", unsafe_allow_html=True)

    elif analyse_clicked:
        st.warning("Please enter a ticket description first.")
    else:
        st.markdown("""
<div style="background:#1a1d27;border:1px solid #2e3347;border-radius:10px;padding:40px;text-align:center;color:#6b7280;">
  Results will appear here after analysis.
</div>""", unsafe_allow_html=True)


# ── Footer ────────────────────────────────────────────────────────────────────
st.markdown("""
<div class="footer">
  SAP Incident Router &nbsp;·&nbsp; Built with IBM Bob &nbsp;·&nbsp;
  84% accuracy &nbsp;·&nbsp; 13,967 training records &nbsp;·&nbsp;
  TF-IDF + Logistic Regression + Sentence-Transformers
</div>
""", unsafe_allow_html=True)
