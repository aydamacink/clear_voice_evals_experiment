# ClearVoice Evals Experiment

A tiny, dependency-light eval system for **ClearVoice**, an AI-powered PM (product
management) interview coaching tool. ClearVoice takes a user's answer to a PM
interview question and returns structured coaching feedback. This repo measures
how good that feedback is against a golden benchmark.

## What it does

1. **Loads a golden dataset** (`golden_dataset.json`) of PM interview questions,
   sample user answers, and the feedback criteria each answer should elicit.
2. **Calls the Anthropic Claude API** (`claude-sonnet-4-6` by default) to generate
   coaching feedback for each sample answer.
3. **Scores** the AI's feedback against the golden criteria with a simple
   keyword-coverage rubric.
4. **Outputs a pass/fail per example** plus an **overall percentage** and prints a
   readable summary report to the terminal.

## The golden dataset

`golden_dataset.json` contains 3 examples spanning the quality spectrum:

| id | quality | what it looks like |
|----|---------|--------------------|
| `weak-1` | **weak** | no structure, vague, no metrics |
| `decent-1` | **decent** | clear structure/process but no metrics |
| `strong-1` | **strong** | structured (STAR), specific, with metrics and quantified impact |

Each example lists `expected_criteria` — the coaching dimensions the feedback
should address (`structure`, `metrics`, `specificity`, `impact`). Each criterion
has a list of `keywords` (including synonyms) used for matching.

## The scoring rubric

For each example:

- A criterion is **met** if any of its keywords appears (case-insensitive) in the
  AI's feedback text.
- **coverage** = (criteria met) / (total criteria).
- The example **passes** if `coverage >= pass_threshold` (default `0.6`, set in the
  dataset and overridable with `--threshold`).

The **overall score** is the percentage of examples that passed.

> **Note on the rubric's simplicity:** keyword coverage checks whether the feedback
> *addresses* the key dimensions (structure, metrics, specificity, impact). It does
> not distinguish a positive mention ("great use of metrics") from a critical one
> ("you're missing metrics") — both count as covering the "metrics" dimension. This
> is intentional: the goal is a transparent, deterministic, framework-free baseline
> that you can read top to bottom in one file. Swap in an LLM-as-judge later if you
> want sentiment-aware grading.

## Setup

Requires Python 3.10+.

```bash
pip install -r requirements.txt
```

### Provide your Anthropic API key

The script reads your key from the **`ANTHROPIC_API_KEY`** environment variable. No
key is stored in this repo — you supply your own locally. There are two ways to set
it:

**Option A — export it in your shell (per session):**

```bash
export ANTHROPIC_API_KEY=sk-ant-...   # macOS / Linux
# Windows PowerShell:  $env:ANTHROPIC_API_KEY = "sk-ant-..."
```

**Option B — use a `.env` file (auto-loaded):**

Copy the provided example and fill in your real key:

```bash
cp .env.example .env
# then edit .env and replace the placeholder with your real key
```

`.env.example` shows the expected format:

```
ANTHROPIC_API_KEY=sk-ant-your-key-here
```

The script loads `.env` automatically on startup (via `python-dotenv`), so no
manual `source` step is needed — just create `.env` and run.

`.env` is gitignored so your real key never gets committed. Get a key at
<https://console.anthropic.com/settings/keys>.

## Run it

```bash
python run_evals.py
```

Useful flags:

```bash
python run_evals.py --model claude-sonnet-4-6   # choose the model
python run_evals.py --threshold 0.75            # stricter per-example pass bar
python run_evals.py --dataset golden_dataset.json
python run_evals.py --mock                      # offline: fake feedback, no API key
```

`--mock` generates deterministic placeholder feedback so you can exercise the
loading + scoring + reporting logic without a key or network access.

## What to expect

A report like:

```
======================================================================
ClearVoice PM Interview Coaching — Eval Report
======================================================================
Model:           claude-sonnet-4-6
Pass threshold:  60% of criteria per example
Examples:        3

----------------------------------------------------------------------
[PASS] weak-1  (quality: weak)
  Q: Tell me about a product you improved. How did you measure success?
  Criteria met: 4/4  (coverage 100%)
    [+] structure    matched 'structure'
    [+] metrics      matched 'metrics'
    [+] specificity  matched 'specific'
    [+] impact       matched 'impact'
  Feedback: Your answer would benefit from a clearer structure ...
...
======================================================================
OVERALL: 3/3 examples passed  ->  100.0%
======================================================================
```

The process exits `0` if every example passes and `1` otherwise, so it can be
wired into CI.

## Files

- `golden_dataset.json` — the benchmark data (questions, answers, criteria).
- `run_evals.py` — the eval runner (load → call Claude → score → report).
- `requirements.txt` — dependencies (`anthropic`, `python-dotenv`).
- `.env.example` — template showing the `ANTHROPIC_API_KEY` format (copy to `.env`).
