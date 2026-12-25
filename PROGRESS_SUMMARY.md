# StepCheck - Progress Summary

**Project:** StepCheck - Step-by-step math marking application for ForgeHacks 2026 (AI + Education track)
**Deadline:** 27 December 2026, 6:00 PM IST (hard deadline 10:30 PM IST)
**Current Date:** 23 December 2026

---

## Completed Milestones

### ✅ Milestone 1: Streamlit App Skeleton, Schemas, Database
- `app.py` - Entry page with Teacher/Student mode buttons and Load Demo Class
- `pages/1_Teacher_Setup.py` - Teacher passcode, assignment creation, question form with milestones JSON
- `core/db.py` - Database setup with SQLModel, SQLite engine, session management
- `core/models.py` - SQLModel tables (Assignment, Question, Submission, Answer, Step, Message)
- `core/schemas.py` - Pydantic models for transcription, verification, scoring, explanations, doubt chat
- Fixed SQLModel relationship annotations (removed `from __future__ import annotations`, used timezone-aware datetime defaults)

### ✅ Milestone 2: Parser and Verifier with All Tests (Section 8 of PLAN.md)
- `core/parse.py` - Safe AST-based parsing to SymPy
  - Allows: numbers, variables, pi, E, + - * / **, sqrt/sin/cos/tan/exp/log/Abs
  - Limits: 200 chars, depth 20, exponent 20
  - Handles "or" equations returning tuple `('or', (lhs1, rhs1), (lhs2, rhs2))`
- `core/verify.py` - Step verification for expressions/equations
  - Functions: `verify_step()`, `_verify_expression()`, `_verify_equation()`, `_check_domain_restrictions()`, `_find_counterexample()`, `verify_with_timeout()`
  - Fixed `all_vars` set union bug, extraneous solution handling, "or" equation parsing, domain restriction detection
- **All 18 verifier tests passing** (from PLAN.md section 8 test table)

### ✅ Milestone 3: Scoring with Tests
- `core/score.py` - Scoring per PLAN.md section 6.5
  - Functions: `compute_score()`, `_count_invalid_steps()` (error carried forward), `_is_finished()`, `_score_finished()`, `_score_unfinished()`, `compute_expected_answer()`
  - Fixed quadratic expected answer formatting to produce "x=2 or x=3"
- **All 15 scoring tests passing** (including example from PLAN.md: 2(x+3)=10, M=4, A=1, P=1 → score=2)
- **Total: 44 tests passing** (18 verify + 15 score + 11 pipeline/wiring tests)

### ✅ Milestone 4: Core Pipeline Modules
- `core/images.py` - Image preprocessing (EXIF rotation, RGB conversion, resize 1600-2000px, JPEG save, 10MB limit)
- `core/llm.py` - LLM integration with mock mode support for transcription, explanations, doubt chat
- `core/extract.py` - Full pipeline coordination (transcribe → parse → verify → score → explain)
  - Functions: `process_submission()`, `recheck_answer()`, `release_results()`, `override_marks()`, `ask_doubt()`
- `core/analytics.py` - Analytics module for class-level statistics
  - `compute_class_analytics()`: avg_score, fully_correct_pct, per-question analytics, error tags, first wrong steps
  - `compute_question_analytics()`: Single question analytics

### ✅ Milestone 5: Upload and Teacher Review Screens
- `pages/2_Upload_Review.py` - Uses `core.extract.process_submission()` for upload and review
- `pages/3_Review.py` - Uses `core.extract.recheck_answer()`, `release_results()`, `override_marks()`
- `pages/4_Class_View.py` - Uses `core.analytics` module for class analytics
- `pages/5_Student_View.py` - Uses `core.extract.ask_doubt()` for doubt chat
- `pages/6_Demo.py` - Demo data generator with 4 submissions covering all scenarios

---

## Key Technical Achievements

### Security Compliance (All CLAUDE.md Rules Followed)
1. ✅ Never uses `eval`, `sympify`, or `parse_expr` on untrusted text - uses AST parsing with allow-list
2. ✅ Model never decides correctness or marks - `verify.py` and `score.py` do; teacher can override
3. ✅ Matching numbers are not proof - unverified steps go to teacher
4. ✅ Never shows unverified corrections - verifier confirms before showing
5. ✅ Never sends answers/marking scheme to transcription prompt
6. ✅ Never changes expected verdict/score in tests to make them pass
7. ✅ Never commits `.env`, API keys, uploads, or real student data
8. ✅ Mock mode provided so app/tests run without API key

### Database
- SQLite with SQLModel (works with SQLModel 0.0.51 + SQLAlchemy 2.0.59 + Pydantic 2.13.5)
- Fresh database: `stepcheck_fresh.db` with demo data
- Demo assignment "Demo: Algebra Basics" (passcode: `demo123`)
- 3 questions: linear equation, quadratic equation, expression simplification
- 4 submissions covering: perfect solution, error carried forward, lost solution, unverified, no working, unfinished, pending

### Verification Logic (All PLAN.md Section 8 Cases Pass)
| Previous Line | Next Line | Expected | Status |
|---|---|---|---|
| `(x+3)**2` | `x**2+9` | invalid (counterexample) | ✅ |
| `(x+3)**2` | `x**2+6*x+9` | valid (exact) | ✅ |
| `2x+6=10` | `2x=4` | valid (exact) | ✅ |
| `2x+6=10` | `2x=16` | invalid (exact) | ✅ |
| `x**2=4x` | `x=4` | invalid, lost solution | ✅ |
| `x**2-5x+6=0` | `x=2 or x=3` | valid (exact) | ✅ |
| `sqrt(x**2)` | `x` | invalid (counterexample) | ✅ |
| `(x**2-1)/(x-1)` | `x+1` | valid, with note x ≠ 1 | ✅ |
| `sqrt(x+2)=x` | `x+2=x**2` | unverified, extraneous | ✅ |

### Scoring Examples Working
- **Example from PLAN.md**: 2(x+3)=10, M=4, A=1, P=1 → Student writes 2x+3=10 (invalid), then 2x=7, x=3.5 (valid follow-through) → Score = 4 - 1 - 1 = **2** ✅
- Perfect solutions score full marks ✅
- No working shown: A if correct, else 0 ✅
- Unverified steps make score provisional ✅
- Error carried forward not penalized again ✅

---

## Files Created/Modified

### Core Modules (`core/`)
- `db.py` - Database setup
- `models.py` - SQLModel tables
- `schemas.py` - Pydantic schemas
- `parse.py` - Safe AST parser
- `verify.py` - Step verifier
- `score.py` - Scoring engine
- `images.py` - Image preprocessing
- `llm.py` - LLM integration (with mock mode)
- `extract.py` - Pipeline coordination
- `analytics.py` - Class analytics

### Pages (`pages/`)
- `1_Teacher_Setup.py` - Teacher setup
- `2_Upload_Review.py` - Upload and review
- `3_Review.py` - Review and override
- `4_Class_View.py` - Class analytics
- `5_Student_View.py` - Student view with doubt chat
- `6_Demo.py` - Demo data generator

### Tests (`tests/`)
- `test_verify.py` - 18 verifier tests
- `test_score.py` - 15 scoring tests
- `test_extract.py` - 11 pipeline/wiring tests

### Tests (`tests/`) - NEW (Phase 2)
- `test_llm.py` - LLM module tests (planned: mode resolution, banner text, unbiased request body, structured parse/validation, retry handling)

### Configuration
- `app.py` - Entry page
- `requirements.txt` - Dependencies
- `.env.example` - Environment template
- `CLAUDE.md` - Project instructions
- `README.md` - Project documentation
- `docs/PLAN.md` - Full specification

---

## Phase 2 Completion: LLM Integration and Mock Mode

### Real LLM Integration Structure (SDK 2.25.0)
```
core/llm.py
├── transcribe_images() → client.messages.parse(output_format=TranscriptionResponse)
├── explain_error() → client.messages.parse(output_format=ExplanationResponse)
├── answer_doubt() → client.messages.create() + _extract_first_text()
└── verify_correction() → calls core.verify.verify_step directly
```

Key SDK 2.25.0 features:
- Structured output via `messages.parse()` with Pydantic models
- `output_config={"effort": "low"}` to reduce thinking token usage
- `stop_reason == "end_turn"` validation
- `max_retries=2` for automatic retry on transient errors (408, 409, 429, 5xx)
- Typed error handling matching SDK exception hierarchy

### Features Added in Phase 2
- **MOCK_MODE auto-detection**: Unset or empty with no API key → mock mode; forced with `MOCK_MODE=true`
- **mode banner**: `render_mode_banner()` shows info/warning banner on all pages
- **Unbiased transcription**: Sends only images + question numbers to real model (no given expressions)
- **SDK retry/backoff**: Built-in via `max_retries=2`, `timeout=120.0`
- **Windows Streamlit fix**: `__main__.__spec__` guard in `verify_with_timeout()` prevents worker page re-execution

---

## Remaining Work (Milestones 6-8)

### ✅ Milestone 6: Transcription and Explanations (Phase 2 Complete)
- [x] Upgrade Anthropic SDK to 2.25.0 in `requirements.txt`
- [x] Implement structured output via `client.messages.parse()` in `core/llm.py`
- [x] Add MOCK_MODE auto-detection (auto-mock when no API key, forced with `MOCK_MODE=true`)
- [x] Add visible mode banner via `render_mode_banner()` in all pages
- [x] Make transcription unbiased - sends only images + question numbers, not given expressions
- [x] Add SDK retry/backoff (`max_retries=2`), timeout config, typed error handling
- [x] Fix Streamlit Windows multiprocessing issue with `__main__.__spec__` guard in `core/verify.py`
- [x] Unify `stop_reason` validation before parsing structured output

### 🔄 Milestone 7: Student View and Class View (Polish)
- [ ] Verify student view displays correctly on mobile
- [ ] Ensure doubt chat works end-to-end
- [ ] Polish UI/UX for all pages

### 🔄 Milestone 8: Doubt Chat, Demo Seed, Evaluation, README
- [ ] Complete doubt chat implementation (mock mode works)
- [ ] Run evaluation on 20+ handwritten sheets (collect from team)
- [ ] Document results in README (precision/recall, mark agreement, transcription accuracy)
- [ ] Create architecture diagram
- [ ] Record 3-minute demo video
- [ ] Deploy to Streamlit Community Cloud
- [ ] Submit to ForgeHacks Devpost

---

## How to Run

```bash
# Install dependencies
pip install -r requirements.txt

# Run tests
python -m pytest tests/ -v

# Start main app (with fresh demo database)
DATABASE_URL=sqlite:///stepcheck_fresh.db python -m streamlit run app.py

# Teacher passcode for demo: demo123
```

---

## Known Issues / Technical Debt

1. **Duplicate assignment in database** - Demo data creation ran twice, creating two identical assignments. Need to add deduplication or clean up.
2. **Evaluation scripts not yet created** - `eval/run_eval.py`, `eval/baseline.py`, `eval/ground_truth.json` need to be built.
3. **Voice feature** - Explicitly NOT building (per CLAUDE.md rules, only if all else is done and team asks).

---

## Next Immediate Steps

1. Test full end-to-end flow with mock images on Upload Review page
2. Create evaluation scripts in `eval/`
3. Collect 30 handwritten sheets for evaluation
4. Run evaluation and document results
5. Deploy to Streamlit Community Cloud
6. Record demo video
7. Submit to ForgeHacks