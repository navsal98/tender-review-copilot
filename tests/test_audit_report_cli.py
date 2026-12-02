import json
from pathlib import Path

import pytest

from tender_copilot import AuditLog, add_clarifications, load_schedule, render_markdown, run_all_checks
from tender_copilot.cli import main
from tender_copilot.llm import _parse_json_list

DATA = Path(__file__).resolve().parents[1] / "data"


def test_audit_log_chain_and_tamper_detection(tmp_path):
    log = AuditLog(tmp_path / "log.jsonl")
    log.record("ARI-001", "accept", "Reviewer A", "confirmed with QS")
    log.record("DUP-001", "reject", "Reviewer A")
    assert log.verify() == (True, "Audit log intact")

    lines = log.path.read_text().splitlines()
    entry = json.loads(lines[0])
    entry["decision"] = "reject"
    lines[0] = json.dumps(entry)
    log.path.write_text("\n".join(lines) + "\n")
    ok, message = log.verify()
    assert not ok and "Entry 1" in message


def test_audit_log_rejects_bad_input(tmp_path):
    log = AuditLog(tmp_path / "log.jsonl")
    with pytest.raises(ValueError):
        log.record("ARI-001", "maybe", "Reviewer A")
    with pytest.raises(ValueError):
        log.record("ARI-001", "accept", "  ")


def test_latest_decision_wins(tmp_path):
    log = AuditLog(tmp_path / "log.jsonl")
    log.record("ARI-001", "accept", "A")
    log.record("ARI-001", "reject", "B")
    assert log.latest_decisions()["ARI-001"]["decision"] == "reject"


def test_template_clarifications_without_api_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    findings = run_all_checks(load_schedule(DATA / "sample_schedule.csv"))
    assert add_clarifications(findings) == "template"
    assert all(f.clarification for f in findings)


def test_parse_json_list_tolerates_extra_text():
    text = 'Here you go:\n[{"finding_id": "ARI-001", "clarification": "Please confirm."}]\nThanks'
    assert _parse_json_list(text) == [{"finding_id": "ARI-001", "clarification": "Please confirm."}]
    assert _parse_json_list("no json here") == []


def test_report_hides_rejected_findings_from_questions():
    df = load_schedule(DATA / "sample_schedule.csv")
    findings = run_all_checks(df)
    add_clarifications(findings, use_llm=False)
    rejected = findings[0].finding_id
    report = render_markdown(df, findings, decisions={rejected: {"decision": "reject"}})
    questions = report.split("## Clarification questions")[1]
    assert f"**{rejected}**" not in questions
    assert "| reject |" in report


def test_cli_end_to_end(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    out = tmp_path / "out"
    code = main(
        ["review", str(DATA / "sample_schedule.csv"), "--benchmark", str(DATA / "benchmark_rates.csv"), "--out", str(out)]
    )
    assert code == 0
    assert (out / "report.md").exists()
    findings = json.loads((out / "findings.json").read_text())
    first = findings[0]["finding_id"]

    log = tmp_path / "audit.jsonl"
    assert main(["decide", str(out / "findings.json"), first, "accept", "--reviewer", "Tester", "--log", str(log)]) == 0
    assert main(["verify-log", str(log)]) == 0
    assert main(["decide", str(out / "findings.json"), "NOPE-999", "accept", "--reviewer", "Tester", "--log", str(log)]) == 2


def test_cli_fail_on_high(tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    code = main(["review", str(DATA / "sample_schedule.csv"), "--out", str(tmp_path), "--fail-on-high"])
    assert code == 1
