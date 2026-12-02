"""Streamlit front end: upload a Schedule of Prices, review findings, record decisions.

Run with:  streamlit run app/streamlit_app.py
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import pandas as pd
import streamlit as st

from tender_copilot import AuditLog, add_clarifications, load_benchmark, load_schedule, render_markdown, run_all_checks, summarise

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_SCHEDULE = ROOT / "data" / "sample_schedule.csv"
SAMPLE_BENCHMARK = ROOT / "data" / "benchmark_rates.csv"
LOG_PATH = ROOT / "output" / "audit_log.jsonl"

st.set_page_config(page_title="Tender Review Copilot", layout="wide")
st.title("Tender Review Copilot")
st.caption("Rule-based checks find the issues, Claude drafts the clarification questions, and the reviewer makes the call.")


def _save_upload(upload) -> Path:
    tmp = Path(tempfile.mkdtemp()) / upload.name
    tmp.write_bytes(upload.getvalue())
    return tmp


with st.sidebar:
    st.header("Inputs")
    schedule_file = st.file_uploader("Schedule of Prices (.csv or .xlsx)", type=["csv", "xlsx"])
    benchmark_file = st.file_uploader("Benchmark rates (.csv, optional)", type=["csv"])
    use_sample = st.checkbox("Use the synthetic sample tender", value=schedule_file is None)
    use_llm = st.checkbox("Draft clarifications with Claude (needs ANTHROPIC_API_KEY)", value=True)
    reviewer = st.text_input("Reviewer name", value="")

if use_sample or schedule_file is None:
    schedule_path, benchmark_path = SAMPLE_SCHEDULE, SAMPLE_BENCHMARK
else:
    schedule_path = _save_upload(schedule_file)
    benchmark_path = _save_upload(benchmark_file) if benchmark_file else None

df = load_schedule(schedule_path)
benchmark = load_benchmark(benchmark_path) if benchmark_path else None
findings = run_all_checks(df, benchmark)
engine = add_clarifications(findings, use_llm=use_llm)
log = AuditLog(LOG_PATH)
decisions = log.latest_decisions()
summary = summarise(df, findings)

c1, c2, c3, c4 = st.columns(4)
c1.metric("Line items", summary["line_items"])
c2.metric("Tender total", f"{summary['tender_total']:,.0f}")
c3.metric("High-severity findings", summary["high"])
c4.metric("Value on flagged lines", f"{summary['flagged_share']:.0%}")

st.subheader("Findings")
table = pd.DataFrame(
    [
        {
            "ID": f.finding_id,
            "Severity": f.severity.value,
            "Item": f.item_ref,
            "Check": f.check,
            "Finding": f.message,
            "Decision": decisions.get(f.finding_id, {}).get("decision", "pending"),
        }
        for f in findings
    ]
)
st.dataframe(table, use_container_width=True, hide_index=True)

st.subheader("Review each finding")
st.caption(f"Clarification questions drafted by: {engine}")
for f in findings:
    with st.expander(f"{f.finding_id} · {f.severity.value} · item {f.item_ref}"):
        st.write(f.message)
        st.info(f.clarification or "")
        comment = st.text_input("Comment", key=f"c-{f.finding_id}")
        a, r = st.columns(2)
        for col, decision in ((a, "accept"), (r, "reject")):
            if col.button(decision.capitalize(), key=f"{decision}-{f.finding_id}", disabled=not reviewer.strip()):
                log.record(f.finding_id, decision, reviewer, comment)
                st.rerun()
if not reviewer.strip():
    st.warning("Enter a reviewer name in the sidebar to record decisions.")

ok, message = log.verify()
(st.success if ok else st.error)(f"Audit log: {message}")

report = render_markdown(
    df, findings, source=Path(schedule_path).name, clarification_engine=engine, decisions=log.latest_decisions()
)
st.download_button("Download report (Markdown)", report, file_name="tender_review_report.md")

with st.expander("Schedule of Prices"):
    st.dataframe(df, use_container_width=True, hide_index=True)
