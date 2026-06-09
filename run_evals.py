#!/usr/bin/env python3
"""ClearVoice mini-eval system.

Loads a golden dataset of PM interview questions + sample answers, sends each
answer to Anthropic's Claude to get coaching feedback, scores that feedback
against the golden criteria with a simple keyword-coverage rubric, and prints a
readable pass/fail summary report.

Usage:
    export ANTHROPIC_API_KEY=sk-ant-...
    python run_evals.py
    python run_evals.py --dataset golden_dataset.json --model claude-sonnet-4-6
    python run_evals.py --mock        # run offline with fake feedback (no API key)
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import dataclass, field
from typing import Any

from dotenv import load_dotenv

load_dotenv()

DEFAULT_DATASET = "golden_dataset.json"
DEFAULT_MODEL = "claude-sonnet-4-6"
DEFAULT_MAX_TOKENS = 1024

SYSTEM_PROMPT = (
    "You are ClearVoice, an AI-powered product management (PM) interview coach. "
    "A user will give you a PM interview question and their answer. Give concise, "
    "structured coaching feedback. Explicitly comment on: (1) the structure of the "
    "answer (e.g. use of a framework like STAR), (2) how specific and concrete it is, "
    "(3) whether it includes metrics or measurable results, and (4) whether it "
    "communicates clear impact or outcome. Call out strengths and concrete "
    "improvements. Keep it under ~200 words."
)


@dataclass
class Criterion:
    id: str
    description: str
    keywords: list[str]


@dataclass
class Example:
    id: str
    answer_quality: str
    question: str
    sample_answer: str
    expected_criteria: list[Criterion]
    notes: str = ""


@dataclass
class CriterionResult:
    criterion: Criterion
    met: bool
    matched_keyword: str | None = None


@dataclass
class ExampleResult:
    example: Example
    feedback: str
    criterion_results: list[CriterionResult] = field(default_factory=list)
    threshold: float = 0.6

    @property
    def met_count(self) -> int:
        return sum(1 for r in self.criterion_results if r.met)

    @property
    def total_count(self) -> int:
        return len(self.criterion_results)

    @property
    def coverage(self) -> float:
        if self.total_count == 0:
            return 0.0
        return self.met_count / self.total_count

    @property
    def passed(self) -> bool:
        return self.coverage >= self.threshold


def load_dataset(path: str) -> tuple[list[Example], float]:
    """Load and parse the golden dataset JSON file."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            data: dict[str, Any] = json.load(f)
    except FileNotFoundError:
        sys.exit(f"ERROR: dataset file not found: {path}")
    except json.JSONDecodeError as e:
        sys.exit(f"ERROR: dataset file is not valid JSON ({path}): {e}")

    pass_threshold = float(data.get("pass_threshold", 0.6))
    raw_examples = data.get("examples", [])
    if not raw_examples:
        sys.exit(f"ERROR: dataset {path} has no 'examples'.")

    examples: list[Example] = []
    for raw in raw_examples:
        criteria = [
            Criterion(
                id=c["id"],
                description=c.get("description", ""),
                keywords=[k.lower() for k in c["keywords"]],
            )
            for c in raw["expected_criteria"]
        ]
        examples.append(
            Example(
                id=raw["id"],
                answer_quality=raw.get("answer_quality", "unknown"),
                question=raw["question"],
                sample_answer=raw["sample_answer"],
                expected_criteria=criteria,
                notes=raw.get("notes", ""),
            )
        )
    return examples, pass_threshold


def get_feedback_from_claude(example: Example, model: str) -> str:
    """Send the sample answer to Claude and return the coaching feedback text."""
    try:
        import anthropic
    except ImportError:
        sys.exit(
            "ERROR: the 'anthropic' package is not installed.\n"
            "Install it with: pip install anthropic"
        )

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        sys.exit(
            "ERROR: ANTHROPIC_API_KEY is not set.\n"
            "Set it with: export ANTHROPIC_API_KEY=sk-ant-...\n"
            "Or run offline with: python run_evals.py --mock"
        )

    client = anthropic.Anthropic(api_key=api_key)
    user_message = (
        f"PM interview question:\n{example.question}\n\n"
        f"Candidate's answer:\n{example.sample_answer}\n\n"
        "Give your coaching feedback."
    )
    message = client.messages.create(
        model=model,
        max_tokens=DEFAULT_MAX_TOKENS,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_message}],
    )
    return "".join(block.text for block in message.content if block.type == "text").strip()


def get_feedback_mock(example: Example) -> str:
    """Generate deterministic fake feedback for offline testing of the rubric.

    The mock references each expected-criterion dimension so the scoring logic
    can be exercised without calling the API.
    """
    dims = ", ".join(c.id for c in example.expected_criteria)
    return (
        f"[MOCK FEEDBACK for a '{example.answer_quality}' answer] "
        f"Looking at the structure, specificity, metrics, and impact of this answer. "
        f"This covers the dimensions: {dims}. "
        "Consider adding measurable metrics and a clear quantified business outcome, "
        "and make the structure and specific details concrete."
    )


def score_feedback(example: Example, feedback: str, threshold: float) -> ExampleResult:
    """Score feedback by checking keyword coverage of each expected criterion."""
    feedback_lc = feedback.lower()
    results: list[CriterionResult] = []
    for crit in example.expected_criteria:
        matched = next((kw for kw in crit.keywords if kw in feedback_lc), None)
        results.append(
            CriterionResult(criterion=crit, met=matched is not None, matched_keyword=matched)
        )
    return ExampleResult(
        example=example, feedback=feedback, criterion_results=results, threshold=threshold
    )


def print_report(results: list[ExampleResult], threshold: float, model: str, mock: bool) -> float:
    """Print a readable summary report. Returns the overall pass percentage."""
    line = "=" * 70
    print("\n" + line)
    print("ClearVoice PM Interview Coaching — Eval Report")
    print(line)
    print(f"Model:           {'MOCK (offline)' if mock else model}")
    print(f"Pass threshold:  {threshold:.0%} of criteria per example")
    print(f"Examples:        {len(results)}")

    for r in results:
        status = "PASS" if r.passed else "FAIL"
        print("\n" + "-" * 70)
        print(f"[{status}] {r.example.id}  (quality: {r.example.answer_quality})")
        print(f"  Q: {r.example.question}")
        print(f"  Criteria met: {r.met_count}/{r.total_count}  (coverage {r.coverage:.0%})")
        for cr in r.criterion_results:
            mark = "+" if cr.met else "-"
            detail = f"matched '{cr.matched_keyword}'" if cr.met else "no keyword matched"
            print(f"    [{mark}] {cr.criterion.id:<12} {detail}")
        snippet = r.feedback.replace("\n", " ")
        if len(snippet) > 240:
            snippet = snippet[:240] + "..."
        print(f"  Feedback: {snippet}")

    passed = sum(1 for r in results if r.passed)
    total = len(results)
    overall = (passed / total * 100) if total else 0.0
    print("\n" + line)
    print(f"OVERALL: {passed}/{total} examples passed  ->  {overall:.1f}%")
    print(line + "\n")
    return overall


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="ClearVoice mini-eval runner.")
    parser.add_argument("--dataset", default=DEFAULT_DATASET, help="Path to golden dataset JSON.")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="Anthropic model id.")
    parser.add_argument(
        "--threshold",
        type=float,
        default=None,
        help="Override per-example pass threshold (0-1). Defaults to dataset value.",
    )
    parser.add_argument(
        "--mock",
        action="store_true",
        help="Run offline with fake feedback (no API key / no network).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    examples, dataset_threshold = load_dataset(args.dataset)
    threshold = args.threshold if args.threshold is not None else dataset_threshold

    model_label = "MOCK (offline)" if args.mock else args.model
    print(f"Running {len(examples)} ClearVoice evals with model: {model_label} ...")

    results: list[ExampleResult] = []
    for i, example in enumerate(examples, start=1):
        print(f"  [{i}/{len(examples)}] evaluating '{example.id}' ...")
        if args.mock:
            feedback = get_feedback_mock(example)
        else:
            feedback = get_feedback_from_claude(example, args.model)
        results.append(score_feedback(example, feedback, threshold))

    overall = print_report(results, threshold, args.model, args.mock)
    # Exit non-zero if not every example passed, so the eval is CI-friendly.
    return 0 if all(r.passed for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
