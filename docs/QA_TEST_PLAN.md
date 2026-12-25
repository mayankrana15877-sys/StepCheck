# StepCheck QA Test Plan

## Document Control
- **Document ID:** QA_TEST_PLAN.md
- **Version:** 1.0
- **Date:** 2026-12-25
- **Author:** QA Automation Engineer
- **Project:** StepCheck — AI-powered mathematics evaluation platform
- **ForgeHacks 2026, AI + Education track**

---

## Testing Objectives

The purpose of this test plan is to independently verify StepCheck's mathematical correctness, reliability, and product quality beyond the existing 33 unit tests. The plan addresses:

1. **Mathematical verification correctness** — Are equivalence checks, error detection, and carry-forward logic mathematically sound?
2. **Parser security** — Are there code-execution vulnerabilities? Are restrictions properly enforced?
3. **Scoring engine reliability** — Are marksfair, deterministic, and reproducible?
4. **Database integrity** — Are relationships correct? Is data preserved? Are there leaks?
5. **AI pipeline reliability** — Does mock mode produce consistent results? Are API failures handled?
6. **End-to-end workflows** — Do teacher and student workflows work correctly from start to finish?
7. **Security and isolation** — Can students access other students' data? Are API keys protected?
8. **Performance and reliability** — Are there timeouts, memory issues, or concurrency problems?

---

## Test Categories

| Category | Focus | Test Count (target) |
|---|---|---|
| Unit Tests | Individual functions, correct input/output | 33 (existing) + 50+ new |
| Mathematical Adversarial | Expression equivalence, domain restrictions, edge cases | 100+ |
| Parser Security | Input rejection, malicious payloads | 25+ |
| Scoring Stress | Carry-forward, overrides, boundaries | 50+ |
| Database Integration | Relationships, cascades, migrations | 30+ |
| AI Pipeline | Transcription, explanations, doubt chat | 20+ |
| End-to-End Workflows | Teacher setup → release → student view | All critical |
| Integration | Cross-module interactions | 20+ |
| Regression | Ensure existing fixes don't break | All existing tests |

---

## Test Case Repository

### Category 1: Mathematical Adversarial Testing

#### A. Expression Equivalence

| Test Case | Expression 1 | Expression 2 | Expected | Risk if Wrong |
|---|---|---|---|---|
| T1 | `x + 1` | `1 + x` | True | False positive: accept non-equivalent |
| T2 | `2 * x` | `x * 2` | True | False positive |
| T3 | `x + x` | `2 * x` | True | False positive: lose multiplicity |
| T4 | `x + x` | `x` | False | False negative: reject equivalent |
| T5 | `x + 1` | `x + 2` | False | False positive/negative |
| T6 | `x - 1` | `1 - x` | False | False positive |
| T7 | `x / 2` | `2 / x` | False | False positive |
| T8 | `(x + 1)^2` | `x^2 + 2*x + 1` | True | False positive/negative |
| T9 | `x^2 - 1` | `(x - 1)*(x + 1)` | True | False positive (domain issues) |
| T10 | `sqrt(x^2)` | `x` | False | Critical: discard domain restriction |
| T10b | `sqrt(x^2)` | `|x|` | True | Domain-aware equivalence |

#### B. Algebraic Transformations

| Category | Test Cases |
|---|---|
| Addition/Subtraction | T1-T7 above |
| Multiplication/Division | T3, T8, x/x vs 1, 2*x vs x*2 |
| Distribution | a*(b + c) vs a*b + a*c |
| Factorization | a*b + a*c vs a*(b + c) |
| Expansion | (a + b)^2 vs a^2 + 2*a*b + b^2 |
| Exponent Rules | x^a * x^b vs x^(a+b), (x^a)^b vs x^(a*b) |
| Negative Numbers | -x vs (-1)*x, x - (-y) vs x + y |
| Fractions | (x + 1)/x vs 1 + 1/x, x/(x + 1) vs 1 - 1/(x + 1) |
| Nested Parentheses | (x + (y + z)) vs (x + y + z) |
| Linear Equations | 2*x + 3 = 7 → x = 2, 2*(x + 3) = 10 → x = 2 |
| Quadratic Equations | x^2 - 5x + 6 = 0 → x = 2 or x = 3 |
| Square Roots | sqrt(x^2) → |x|, not x |
| Rational Expressions | (x^2 - 1)/(x - 1) → x + 1 (x ≠ 1) |
| Domain Restrictions | (x^2 - 1)/(x - 1) vs x + 1 (domain-aware) |
| Division by Zero | 1/x at x = 0, 2/(x - 3) at x = 3 |

#### C. Domain Restrictions

| Test Case | Expression 1 | Expression 2 | Expected | Notes |
|---|---|---|---|---|
| D1 | (x^2 - 1)/(x - 1) | x + 1 | Valid only for x ≠ 1 | Must not silently discard x ≠ 1 |
| D2 | sqrt(x^2) | x | Invalid (should be |x|) | Critical domain issue |
| D3 | 1/x | 1/x | Valid (same restriction) | Restriction preservation |
| D4 | (x + 1)/(x^2 - 1) | 1/(x - 1) | Valid (factor and cancel) | Must track restriction x ≠ ±1 |
| D5 | log(x) | log(x) | Valid (same domain) | Restriction x > 0 |

#### C. Equation Equivalence

| Test Case | Previous Line | Next Line | Expected | Notes |
|---|---|---|---|---|
| E1 | x^2 = 4x | x = 4 | Invalid (loses x=0) | Must not accept as fully equivalent |
| E2 | x^2 = 4x | x = 0 or x = 4 | Valid (captures both) | Both solutions preserved |
| E3 | sqrt(x+2) = x | x + 2 = x^2 | Unverified (extraneous) | Squaring introduces extraneous |
| E4 | x = 2 | x = 2 | Valid | Exact match |
| E5 | 2*x + 6 = 10 | 2*x = 4 | Valid | Subtract 6, divide by 2 |
| E6 | x^2 - 5x + 6 = 0 | x = 2 or x = 3 | Valid | Factored form |

#### D. Parser Security

| Test Case | Input | Expected | Risk |
|---|---|---|---|
| P1 | `__import__('os')` | parse_error | Code execution attempt |
| P2 | `9**9**9` | parse_error (or unverified) | Excessive exponent |
| P3 | `import os` | parse_error | Import keyword |
| P4 | `os.getcwd()` | parse_error | Attribute access |
| P5 | `x**200` | parse_error (or rejected) | Exponent too large |
| P6 | Input > 200 chars | parse_error | Length limit |
| P7 | `x@{}` | parse_error | Invalid syntax |
| P8 | `sqrt(-1)` without complex support | unverified or parse_error | Outside supported grammar |
| P9 | `1/0` | parse_error or unverified | Division by zero in parser |
| P9b | `1/0` in verify context | unverified (counterexample may not exist at defined points) | Verifier behavior |
| P9c | `1/0` in equation context | depends on solveset behavior | Domain restriction |

---

### Category 2: Scoring Engine Stress Testing

| Test ID | Scenario | Max Marks | Answer Marks | Penalty | Milestones | Expected Score | Notes |
|---|---|---|---|---|---|---|---|
| S1 | Perfect solution | 4 | 1 | 1 | [] | 4 | All steps valid |
| S2 | No working, correct answer | 4 | 1 | 1 | [] | 1 | answer_marks only |
| S3 | No working, wrong answer | 4 | 1 | 1 | [] | 0 | Flag for review |
| S4 | One invalid step, valid FT | 4 | 1 | 1 | [] | 2 | Carry-forward: 4 - 1 - 1 = 2 |
| S5 | One invalid step, wrong answer | 4 | 1 | 1 | [] | 1? | Depends on final answer |
| S6 | Two separate invalid steps | 5 | 1 | 1 | [] | 3? | 5 - 1 - 1 = 3 (if answer wrong) |
| S7 | Invalid step followed by another independent invalid | 5 | 1 | 1 | [] | 5 - 2 = 3? | Both counted |
| S8 | Unverified step makes provisional | 4 | 1 | 1 | [] | provisional=True | Any unverified → provisional |
| S9 | Unfinished with milestones | 5 | 1 | 1 | [("2x+6=10", 2), ("2x=4", 3)] | max(min(2, 5-1)-1, 0) = 1? | |
| S10 | Teacher override | 4 | 1 | 1 | [] | Any | override_note preserved |
| S11 | Repeated grading | 4 | 1 | 1 | [] | Same result | Deterministic |
| S12 | Correct FT after wrong start | 4 | 1 | 1 | [] | 2 | Classic carry-forward |
| S13 | New mistake after initial error | 4 | 1 | 1 | [] | 2 + new_penalty? | Must not conceal new error |
| S14 | All steps invalid | 4 | 1 | 1 | [] | 0? | 4 - 4 = 0 if answer wrong |
| S15 | All steps unverified | 4 | 1 | 1 | [] | provisional=True | No valid steps |
| S16 | Zero steps shown | 4 | 1 | 1 | [] | 0 or 1 | No working: A if correct else 0 |
| S17 | Final answer correct despite invalid steps | 4 | 1 | 1 | [] | Depends | e.g. 2(x+3)=10, wrong steps but x=2 correct |
| S18 | Correct reasoning, arithmetic error | 4 | 1 | 1 | [] | e.g. 2x+6=10 (valid), x=2 (arith error) | 2 if final correct, 1 if wrong |

---

### Category 3: Parser Security Stress Testing

| Test ID | Input | Expected | Category |
|---|---|---|---|
| Sec1 | `__import__('os')` | parse_error | Code execution |
| Sec2 | `os.system('dir')` | parse_error | Import + call |
| Sec3 | `9**9**9**9` | parse_error or unverified | Tetrated exponent |
| Sec4 | Input 500 chars | parse_error | Length limit |
| Sec5 | `x@#$%^` | parse_error | Invalid chars |
| Sec5b | `x` with non-alphanumeric | parse_error | Single invalid symbol |
| Sec6 | `1/0` | parse_error or unverified | Division by zero |
| Sec7 | `sqrt(-1)` | parse_error or unverified | Outside real domain |
| Sec8 | `1/(x-1)` at x=1 | parse_error or domain restriction | Rational expression |
| Sec9 | `exp(1000)` | parse_error or unverified | Overflow |
| Sec10 | `pi*E` | parse_error or valid | Allowed constants |
| Sec10b | `E` (Euler's number) | valid | Allowed |
| Sec10c | `pi` | valid | Allowed |
| Sec11 | `abs(x)` | valid | Allowed function |
| Sec12 | `sin(x)` | valid | Allowed function |
| Sec13 | `cos(x)` | valid | Allowed function |
| Sec14 | `tan(x)` | valid | Allowed function |
| Sec15 | `log(x)` | valid (x>0) | Allowed function |
| Sec15b | `log(-1)` | parse_error or unverified | Domain |
| Sec16 | `1/x` at x=0 | parse_error or unverified | Division by zero |
| Sec17 | `x!` (factorial) | parse_error | Outside grammar |
| Sec17b | `choose(x, 3)` | parse_error | Outside grammar |
| Sec18 | `r x` (raw string) | parse_error | Invalid syntax |
| Sec19 | Multiple `=` in equation context | depends | Equation parsing |
| Sec20 | `2x` (missing *) | valid (parser allows) | Implicit multiplication |

---

### Category 4: Database and Data Integrity

| Test ID | Operation | Expected | Verifies |
|---|---|---|---|
| DB1 | Fresh database init | Creates tables, no data | init_db() |
| DB2 | Create assignment | Assignment stored | Assignment model |
| DB3 | Create question | Question stored with FK | Question-Assignment FK |
| DB4 | Create submission | Submission stored | Submission-Assignment FK |
| DB5 | Create answer | Answer stored | Answer-Submission-QFK |
| DB6 | Create step | Step stored | Answer-Step FK |
| DB7 | Create message | Message stored | Step-Message FK |
| DB8 | Read assignment | Assignment retrieved | SELECT query |
| DB9 | Read questions | Questions for assignment | Relationship loading |
| DB10 | Read answers | Answers for submission | Relationship loading |
| DB11 | Read steps | Steps for answer | Relationship loading |
| DB12 | Delete assignment | Cascade delete | ON DELETE CASCADE |
| DB13 | Delete question | Questions deleted | FK integrity |
| DB14 | Delete submission | Submissions deleted | FK integrity |
| DB14b | Delete answer | Answers deleted + steps | Cascade behavior |
| DB15 | Duplicate assignment | Two assignments with same title | Both stored |
| DB16 | Same submission twice | Two submissions same roll_no | Both stored (token unique) |
| DB17 | Session cleanup | Session closed | No leaks |
| DB18 | Existing database compat | Open existing db | Backward compat |
| DB18b | Open stepcheck_fresh.db | Works | Fresh db verified |
| DB18c | Open stepcheck.db | Works | Existing db verified |
| DB19 | Foreign key enforcement | FK violations rejected | PRAGMA foreign_keys |
| DB20 | Cascade on step deletion | Delete answer → steps deleted | ORM cascade |

---

### Category 5: AI Pipeline Testing

| Test ID | Scenario | Expected | Notes |
|---|---|---|---|
| AI1 | Mock transcribe with no API key | Structured JSON output | MOCK_MODE=true |
| AI2 | Mock explain with known error | tag, explanation, correction | Error patterns |
| AI3 | Mock doubt response | Tutor-style response | Conversation flow |
| AI4 | Real API: missing key | Runtime error or fallback | ANTHROPIC_API_KEY |
| AI5 | Real API: network timeout | Graceful handling | try/except |
| AI6 | Real API: rate limit | Error message or retry | Backoff |
| AI7 | Invalid JSON from model | Error, not crash | Response validation |
| AI8 | Missing fields in transcription | Error or defaults | Schema validation |
| AI9 | Transcription preserves step order | Same order as presented | Critical |
| AI10 | Transcription does not invent steps | Same count as expected | Critical |
| AI11 | Teacher correction overrides transcription | Updated steps | recheck_answer() |
| AI12 | Doubt chat saves message | Message in database | Message persistence |
| AI12b | Doubt count limit (20) enforced | Error after 20 | Session state |
| AI13 | AI explanation contradicts verifier | Flag for review | Human override |
| AI13b | AI suggests wrong correction | Verifier catches | verify_correction() |

---

### Category 6: End-to-End Workflows

#### Teacher Workflow

| Test ID | Step | Expected |
|---|---|---|
| TW1 | Open app, enter passcode | Access teacher features |
| TW2 | Create assignment | Assignment stored in DB |
| TW3 | Add question with type/given/marks | Question stored |
| TW4 | Add question with milestones | Milestones stored as JSON |
| TW5 | Upload answer sheet (mock) | Process starts |
| TW6 | View transcription | Steps extracted |
| TW7 | Correct transcription error | Steps editable |
| TW8 | Verify mathematical steps | Verdicts correct |
| TW9 | Override marks | Score changed, note added |
| TW10 | Release results | Status → released |
| TW11 | Reopen released assignment | Data persists |
| TW12 | Verify class view shows correct stats | Analytics match DB |

#### Student Workflow

| Test ID | Step | Expected |
|---|---|---|
| SW1 | Open student link (?token=...) | Access correct submission |
| SW2 | View marks | Score displayed |
| SW3 | View individual steps | Each step with verdict |
| SW4 | Read explanation for invalid step | Counterexample + correction |
| SW5 | View correction for wrong step | Suggested next line |
| SW6 | Submit doubt question | Message saved, AI response |
| SW7 | View doubt history | Up to 20 messages |
| SW8 | Another student's token fails | Access denied |
| SW9 | View domain restrictions | Shown if present |
| SW10 | Navigate between questions | All questions accessible |

#### Class Workflow

| Test ID | Step | Expected |
|---|---|---|
| CW1 | Open class view, enter passcode | Access |
| CW2 | Select assignment | Questions and submissions loaded |
| CW3 | View summary metrics | Correct counts |
| CW4 | View per-question analytics | Marks, tags, first wrong |
| CW5 | Add more submissions | Analytics update |
| CW6 | Test empty class | Graceful handling |
| CW7 | Test class with incomplete submissions | Partial data shown |

---

### Category 7: Security Audit

| Test ID | Check | Expected |
|---|---|---|
| Sec-A1 | API key in .env.example | Not printed/committed |
| Sec-A2 | API key in code | Not hardcoded |
| Sec-A3 | `.gitignore` covers .env | .env ignored |
| Sec-A4 | Uploaded file validation | Size limit (10MB), type check |
| Sec-A5 | Path traversal in uploads | No directory escape |
| Sec-A5b | Upload path sanitization | Safe filenames only |
| Sec-B1 | Student token isolation | Token → only own submission |
| Sec-B2 | Teacher passcode check | Required for teacher pages |
| Sec-B3 | Session handling | No leakage between sessions |
| Sec-B4 | Error messages | No stack traces to users |
| Sec-B5 | Logging | No secrets in logs |
| Sec-B6 | Temporary file cleanup | No leftover files |
| Sec-C1 | Git history for secrets | No committed credentials |
| Sec-C2 | Current working tree | No .env files committed |
| Sec-C3 | Database file in repo | Not committed (or gitignored) |

---

### Category 8: Performance and Reliability

| Test ID | Measure | Expected |
|---|---|---|
| Perf1 | Database query time | < 1 second per query |
| Perf2 | Image preprocessing time | < 2 seconds per image |
| Perf3 | AI API latency (mock) | N/A (no API call) |
| Perf4 | AI API latency (real) | Varies by provider |
| Perf5 | Memory usage per submission | No leak detected |
| Perf6 | Repeated reruns | State persists correctly |
| Perf7 | Large image (2MB) | Resized and processed |
| Perf8 | Small image (100KB) | Processed normally |
| Perf9 | Repeated submission processing | Deterministic results |
| Perf10 | API timeout scenario | Graceful error, not crash |
| Perf11 | Concurrent submissions | Processed sequentially (process pool) |
| Perf12 | Timeout handling (3s) | unverified if timeout |

---

## Baseline Results (Before Additional Tests)

### Existing Test Suite
- **33 tests passed** out of 33
- **18 verifier tests** (PLAN.md section 8)
- **15 scoring tests** (PLAN.md section 6.5)

### Current Project State
- **SQLite database:** `stepcheck_fresh.db` (freshly created)
- **SQLModel version:** 0.0.51 (officially supports code comments referencing 0.0.51)
- **Pillow version:** 11.3.0 (compatible with <12,>=7.1.0)
- **Python version:** 3.14.7
- **All pages start successfully** with `DATABASE_URL=sqlite:///stepcheck_fresh.db`

### Known Limitations (from audit)
1. `_expressions_equivalent()` uses commutative term-set comparison — needs domain-aware validation
2. Duplicate assignment issue resolved by fresh database
3. No real-image testing without ANTHROPIC_API_KEY
3. Expression equivalence may not handle all algebraic cases correctly

---

## Reproduction Instructions

### To Reproduce: Duplicate Assignment Issue
1. Run `python pages/6_Demo.py` twice
2. Observe two "Demo: Algebra Basics" assignments in database
3. Fix: Delete duplicate and recreate fresh database

### To Reproduce: Expression Non-Equivalence
1. Run `python -c "from core.score import _expressions_equivalent; print(_expressions_equivalent('x + 1', '1 + x'))"`
2. Before fix: False (exact string match only)
3. After fix: True (commutative term matching added)

### To Reproduce: Error Carry-Forward
1. Create assignment with question 2(x+3)=10
2. Student: 2x+3=10 (invalid), 2x=7 (valid FT), x=3.5 (valid FT)
3. Expected: score = 4 - 1 - 1 = 2 (one invalid step penalized)
4. Verify: run `python -m pytest tests/test_score.py::TestComputeScore::test_example_from_plan -v`

### To Reproduce: Expression Equivalence Edge Cases
1. Run individual tests from the QA test matrix
2. Verify expected True/NFalse results
3. Document any failures

---

## Severity Scale

| Severity | Definition |
|---|---|
| **Critical** | Mathematical incorrectness, security vulnerability, data loss risk | Must fix before demo |
| **High** | Core functionality defect, test failure, reliability issue | Fix before release |
| **Medium** | Usability defect, edge case not handled, UI polish | Fix before or during demo |
| **Low** | Cosmetic issue, documentation gap, non-critical UX | Address if time permits |

---

## Execution Rules

1. Run `python -m pytest tests/ -v` before and after changes
2. Capture complete tracebacks for all failures
3. Reproduce bugs before fixing root causes
4. Add regression tests for every discovered defect
5. Do not weaken or delete existing tests
6. Document all skipped tests with reasons
7. Document all environment dependencies
8. Do not fabricate test data as real evaluation results
9. Do not claim universal mathematical support — document limitations
10. Separate results: Passed, Failed, Skipped, Not executed, Blocked

---

## Final Deliverables

1. **docs/QA_TEST_PLAN.md** — This document (complete testing strategy)
2. **docs/QA_RESULTS.md** — Actual execution results with failures/limitations
3. **docs/KNOWN_LIMITATIONS.md** — Unsupported math, unverified cases, external deps
4. **Updated automated tests** — All newly discovered regression/adversarial cases
5. **Updated PROJECT_AUDIT.md** — Corrected report wherever claims were unsupported
6. **Improved application** — Justified fixes and product improvements
7. **Final engineering report** — All findings with evidence from automated tests

---

## Directive Summary

> **Do not claim that manual browser testing was performed if it was not.**
> **Do not fabricate test data as real evaluation results.**
> **Do not claim universal mathematical support — document limitations.**
> **Prioritize correctness, reliability, data integrity and teacher trust above adding new features.**
> **A false mathematical verdict is more serious than an unavailable feature.**
> **Start with repository inspection and baseline testing. Then systematically attack, repair, retest and improve.**
> **For every claimed fix, provide evidence from an automated test or reproducible manual verification.**

---

*QA Test Plan v1.0 — 2026-12-25*