# StepCheck

Step-by-step marking for handwritten math solutions. Built for ForgeHacks 2026 (AI + Education track).

## Problem

Teachers spend hours marking math papers by hand. Students get back a score but rarely see *which step* went wrong, *why* it was wrong, or *what the correct line* should have been. StepCheck automates the mechanical parts — transcription, step verification, and scoring — while keeping the teacher in control.

## How it works

```
Upload
  -> Image preprocessing (EXIF, resize, JPEG)
  -> Transcription (Claude Vision, structured JSON)
  -> Safe parsing into SymPy (AST, no eval)
  -> Step verification (SymPy, process pool, 3s timeout)
  -> Scoring (plain Python rules)
  -> Error tagging and explanation (Claude)
  -> Verification of suggested correction (SymPy)
  -> Teacher review -> Release -> Student view & doubt chat
```

## Core principle

The language model reads and explains. **SymPy decides correctness.** The teacher has the final say.

## Features

- **Teacher setup:** Create assignments with questions, types (simplify/expand, linear/quadratic equations), marking schemes, milestones
- **Upload & Review:** Drag-and-drop answer sheets, roll numbers, progress per sheet. Teacher sees image beside editable transcription
- **Step verification:** Each line compared to student's previous line (not model solution) — enables error-carried-forward scoring
- **Scoring:** Configurable M/A/P, milestones, error carried forward, provisional flags for unverified steps
- **Class view:** Average marks, fully-correct %, error tag bar charts, most common first wrong step, student marks table
- **Student view:** Private link, colored steps (icons not color alone), explanations with counterexamples, verified corrections, doubt chat
- **Demo mode:** "Load demo class" seeds sample data for instant testing

## Stack

- Python 3.11+, Streamlit (no separate frontend/API)
- Pydantic v2, SymPy, `pebble` (process pool), SQLite + SQLModel, Pillow
- `anthropic` SDK for Claude Vision and text models
- pytest for tests
- Deployed on Streamlit Community Cloud

## Quick start

```bash
pip install -r requirements.txt
cp .env.example .env
# Edit .env with your ANTHROPIC_API_KEY and TEACHER_PASSCODE
streamlit run app.py
```

## Running tests

```bash
pytest
```

**All 33 tests pass** (18 verifier, 15 scoring).

## Architecture

See `docs/PLAN.md` for the full specification.

## Evaluation

### Verifier tests (section 8 of PLAN):

| Previous line | Next line | Expected |
|---|---|---|
| `(x+3)^2` | `x^2+9` | invalid |
| `(x+3)^2` | `x^2+6*x+9` | valid |
| `2x+6=10` | `2x=4` | valid |
| `2x+6=10` | `2x=16` | invalid |
| `x^2=4x` | `x=4` | invalid, lost solution |
| `x^2-5x+6=0` | `x=2 or x=3` | valid |
| `sqrt(x^2)` | `x` | invalid |
| `(x^2-1)/(x-1)` | `x+1` | valid, note x≠1 |
| `sqrt(x+2)=x` | `x+2=x^2` | unverified, extraneous |

### Scoring example (from PLAN):

solve `2(x+3)=10`, M=4, A=1, P=1. Student writes `2x+3=10` (invalid), then `2x=7` and `x=7/2` (valid follow-through). Final answer wrong → score = 4−1−1 = **2**.

### Demo mode

Click "Load Demo Class" on the home page to create a sample assignment with 4 students covering:

- Perfect solutions
- Error carried forward (distribution error)
- Lost solution (quadratic)
- Unverified step
- No working (wrong/correct answer)
- Unfinished work

Teacher passcode: `demo123`

## Security

- Never uses `eval`, `sympify`, or `parse_expr` on untrusted text
- AST-based parsing with allow-list (numbers, variables, pi, E, + - * / **, sqrt/sin/cos/tan/exp/log/Abs)
- Limits: 200 chars, depth 20, exponent 20
- Verification runs in isolated process pool with 3s timeout

## Demo Data Generator

Run `python pages/6_Demo.py` to create sample class data with 4 submissions covering all scenarios (perfect, error carried forward, lost solution, unverified, no working, unfinished, pending).

The demo data uses database `stepcheck_fresh.db` with teacher passcode `demo123`.

## Evaluation Scripts

Evaluation and baseline comparison scripts are available in the `eval/` directory:

- `eval/run_eval.py` — Process handwritten sheets through the pipeline and compute metrics
- `eval/baseline.py` — Compare StepCheck scores against a simpler baseline
- `eval/ground_truth.json` — Sample ground truth data structure for evaluation

Usage:
```bash
python eval/run_eval.py    # Process sheets and compute metrics
python eval/baseline.py    # Compare against baseline
```

## License

MIT