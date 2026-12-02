"""Tender Review Copilot: rule-based checks plus LLM-drafted clarifications for a Schedule of Prices."""

from .audit import AuditLog
from .checks import run_all_checks
from .compare import compare_bids, load_bids, render_comparison
from .ingest import load_benchmark, load_schedule
from .llm import add_clarifications
from .models import Finding, Severity
from .report import render_markdown, summarise

__all__ = [
    "AuditLog",
    "Finding",
    "Severity",
    "add_clarifications",
    "compare_bids",
    "load_benchmark",
    "load_bids",
    "load_schedule",
    "render_comparison",
    "render_markdown",
    "run_all_checks",
    "summarise",
]

__version__ = "0.1.0"
