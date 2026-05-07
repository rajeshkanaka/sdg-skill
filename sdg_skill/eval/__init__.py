"""Eval-runner package: drives the demo flow across the schema fleet and produces a per-(provider, schema) row.

The history file (evals/history.jsonl) is the append-only regression
signal. The markdown report (docs/eval-report.md) is regenerated on
every invocation.
"""

from sdg_skill.eval.runner import (
    EvalResult,
    EvalRow,
    UnknownProviderError,
    run_eval,
)

__all__ = ["EvalResult", "EvalRow", "UnknownProviderError", "run_eval"]
