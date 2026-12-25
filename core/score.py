"""Scoring module for StepCheck.

Implements the scoring rules from PLAN.md section 6.5:
- M = max marks, A = answer marks, P = penalty (default 1), n = invalid steps
- No working: A if answer correct, else 0; flag for review
- Finished: max(0, M - P*n - (A if final answer wrong else 0))
- Unfinished: max(0, min(milestone marks reached, M - A) - P*n)
- Correct follow-through from wrong line is not penalised again
- Any unverified step makes score provisional
"""

from dataclasses import dataclass
from typing import List, Optional
import re
from core.schemas import StepResult, StepVerdict, ScoreResult


@dataclass
class ScoringConfig:
    """Configuration for scoring a question."""
    max_marks: int          # M
    answer_marks: int       # A
    error_penalty: int = 1  # P
    milestones: List[tuple] = None  # List of (expression_str, marks)

    def __post_init__(self):
        if self.milestones is None:
            self.milestones = []


def _count_invalid_steps(steps: List[StepResult]) -> int:
    """Count invalid steps with error carried forward logic."""
    invalid_count = 0
    last_was_invalid = False
    for i, step in enumerate(steps):
        if step.verdict == StepVerdict.invalid:
            if not last_was_invalid:
                invalid_count += 1
                last_was_invalid = True
        elif step.verdict == StepVerdict.valid:
            last_was_invalid = False
    return invalid_count


def _is_finished(steps: List[StepResult], variable: str, given_expr: str) -> bool:
    if not steps:
        return False
    last_step = steps[-1]
    if "=" in last_step.raw_text:
        parts = last_step.raw_text.split("=")
        if len(parts) == 2:
            lhs = parts[0].strip()
            rhs = parts[1].strip()
            if lhs == variable and variable not in rhs:
                return True
            if rhs == variable and variable not in lhs:
                return True
    return False


def _score_finished(steps, config, invalid_count, expected_answer):
    M = config.max_marks
    A = config.answer_marks
    P = config.error_penalty
    n = invalid_count
    last_raw = steps[-1].raw_text
    if expected_answer is not None and last_raw.strip() != expected_answer.strip():
        final_answer_wrong = True
    else:
        final_answer_wrong = False
    penalty = P * n
    answer_penalty = A if final_answer_wrong else 0
    return max(0, M - penalty - answer_penalty)


def _score_unfinished(steps, config, invalid_count, expected_answer):
    M = config.max_marks
    A = config.answer_marks
    P = config.error_penalty
    n = invalid_count
    milestone_marks = 0
    for milestone_expr, marks in config.milestones:
        for step in steps:
            if step.raw_text.strip() == milestone_expr.strip():
                milestone_marks = max(milestone_marks, marks)
                break
    return max(0, min(milestone_marks, M - A) - P * n)


def _check_final_answer(steps, expected_answer, variable):
    if not steps or expected_answer is None:
        return False
    last_raw = steps[-1].raw_text
    return last_raw.strip() == expected_answer.strip()


def _check_milestones(steps, config, variable):
    reached = []
    for milestone_expr, marks in config.milestones:
        for step in steps:
            if step.raw_text.strip() == milestone_expr.strip():
                reached.append(marks)
                break
    return reached


def compute_score(
    steps: List[StepResult],
    config: ScoringConfig,
    variable: str,
    given_expr: str,
    expected_answer: Optional[str] = None,
) -> ScoreResult:
    if not steps:
        return _score_no_working(config, expected_answer)

    has_unverified = any(s.verdict == StepVerdict.unverified for s in steps)
    is_provisional = has_unverified
    invalid_count = _count_invalid_steps(steps)
    is_finished = _is_finished(steps, variable, given_expr)

    if is_finished:
        score = _score_finished(steps, config, invalid_count, expected_answer)
    else:
        score = _score_unfinished(steps, config, invalid_count, expected_answer)

    score = max(0, score)
    final_answer_correct = _check_final_answer(steps, expected_answer, variable)
    milestones_reached = _check_milestones(steps, config, variable)
    needs_review = is_provisional or not is_finished

    return ScoreResult(
        score=score,
        auto_score=score,
        needs_review=needs_review,
        is_provisional=is_provisional,
        milestones_reached=milestones_reached,
        final_answer_correct=final_answer_correct,
    )


def _score_no_working(config: ScoringConfig, expected_answer: Optional[str]) -> ScoreResult:
    if expected_answer is None:
        return ScoreResult(
            score=0, auto_score=0, needs_review=True,
            is_provisional=True, milestones_reached=[], final_answer_correct=None,
        )
    return ScoreResult(
        score=0, auto_score=0, needs_review=True,
        is_provisional=True, milestones_reached=[], final_answer_correct=False,
    )


class ScoreResult:
    """Result of scoring a student's solution."""
    def __init__(self, score=0, auto_score=0, needs_review=False,
                 is_provisional=False, milestones_reached=None,
                 final_answer_correct=None):
        self.score = score
        self.auto_score = auto_score
        self.needs_review = needs_review
        self.is_provisional = is_provisional
        self.milestones_reached = milestones_reached if milestones_reached is not None else []
        self.final_answer_correct = final_answer_correct


def compute_expected_answer(given_expr: str, variable: str) -> Optional[str]:
    """Compute the expected answer from the given expression using SymPy."""
    import sympy as sp
    from core.parse import parse_expression, parse_equation
    if "=" in given_expr:
        lhs_expr, rhs_expr = parse_equation(given_expr, {variable: sp.symbols(variable, real=True)})
        eq = sp.Eq(lhs_expr, rhs_expr)
        solutions = sp.solveset(eq, sp.symbols(variable, real=True), domain=sp.S.Reals)
        if isinstance(solutions, sp.FiniteSet) and len(solutions) == 1:
            sol = list(solutions)[0]
            return f"{variable}={sol}"
        elif isinstance(solutions, sp.FiniteSet):
            return f"{variable}=" + f" or {variable}=".join(str(s) for s in solutions)
    return None