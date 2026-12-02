"""Command line interface.

tender-copilot review data/sample_schedule.csv --benchmark data/benchmark_rates.csv
tender-copilot decide findings.json ARI-001 accept --reviewer "N. Salam"
tender-copilot verify-log audit_log.jsonl
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .audit import AuditLog
from .checks import run_all_checks
from .compare import compare_bids, load_bids, render_comparison
from .ingest import ScheduleError, load_benchmark, load_schedule
from .llm import add_clarifications
from .models import Finding
from .report import render_markdown, summarise


def cmd_review(args: argparse.Namespace) -> int:
    try:
        df = load_schedule(args.schedule)
        benchmark = load_benchmark(args.benchmark) if args.benchmark else None
    except ScheduleError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    findings = run_all_checks(df, benchmark)
    engine = add_clarifications(findings, use_llm=not args.no_llm)
    decisions = AuditLog(args.log).latest_decisions() if args.log else {}

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "findings.json").write_text(json.dumps([f.to_dict() for f in findings], indent=2))
    report = render_markdown(df, findings, source=Path(args.schedule).name, clarification_engine=engine, decisions=decisions)
    (out_dir / "report.md").write_text(report)

    s = summarise(df, findings)
    print(f"Reviewed {s['line_items']} line items, tender total {s['tender_total']:,.2f}")
    print(f"Findings: {s['findings']} (high {s['high']}, medium {s['medium']}, low {s['low']})")
    print(f"Clarifications drafted by: {engine}")
    print(f"Wrote {out_dir / 'report.md'} and {out_dir / 'findings.json'}")
    return 1 if args.fail_on_high and s["high"] else 0


def cmd_decide(args: argparse.Namespace) -> int:
    findings = {f["finding_id"]: Finding.from_dict(f) for f in json.loads(Path(args.findings).read_text())}
    if args.finding_id not in findings:
        print(f"Unknown finding id: {args.finding_id}", file=sys.stderr)
        return 2
    entry = AuditLog(args.log).record(args.finding_id, args.decision, args.reviewer, args.comment)
    print(f"Recorded {entry['decision']} for {entry['finding_id']} by {entry['reviewer']}")
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    ok, message = AuditLog(args.log).verify()
    print(message)
    return 0 if ok else 1


def cmd_compare(args: argparse.Namespace) -> int:
    try:
        bids = load_bids(args.bids, args.names.split(",") if args.names else None)
        result = compare_bids(bids, outlier_ratio=args.outlier_ratio)
    except (ScheduleError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_comparison(result))
    for i, (bidder, total, levelled) in enumerate(result.ranking, start=1):
        print(f"{i}. {bidder:<12} submitted {total:>14,.2f}   levelled {levelled:>14,.2f}")
    print(f"{len(result.flags)} flags. Wrote {out}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="tender-copilot", description="Review a tender Schedule of Prices.")
    sub = parser.add_subparsers(dest="command", required=True)

    review = sub.add_parser("review", help="run all checks and write a report")
    review.add_argument("schedule", help="Schedule of Prices (.csv or .xlsx)")
    review.add_argument("--benchmark", help="CSV of benchmark rates (item, benchmark_rate)")
    review.add_argument("--out", default="output", help="output folder")
    review.add_argument("--log", help="audit log to read decisions from")
    review.add_argument("--no-llm", action="store_true", help="use templates instead of Claude")
    review.add_argument("--fail-on-high", action="store_true", help="exit 1 if any high-severity finding")
    review.set_defaults(func=cmd_review)

    decide = sub.add_parser("decide", help="accept or reject a finding")
    decide.add_argument("findings", help="findings.json from a review")
    decide.add_argument("finding_id")
    decide.add_argument("decision", choices=["accept", "reject"])
    decide.add_argument("--reviewer", required=True)
    decide.add_argument("--comment", default="")
    decide.add_argument("--log", default="audit_log.jsonl")
    decide.set_defaults(func=cmd_decide)

    compare = sub.add_parser("compare", help="compare several bids for the same tender")
    compare.add_argument("bids", nargs="+", help="two or more Schedule of Prices files")
    compare.add_argument("--names", help="comma-separated bidder names, in file order")
    compare.add_argument("--outlier-ratio", type=float, default=1.4)
    compare.add_argument("--out", default="output/bid_comparison.md")
    compare.set_defaults(func=cmd_compare)

    verify = sub.add_parser("verify-log", help="check the audit log has not been altered")
    verify.add_argument("log")
    verify.set_defaults(func=cmd_verify)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
