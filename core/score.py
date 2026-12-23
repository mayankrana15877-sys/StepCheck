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


def compute_score(
    steps: List[StepResult],
    config: ScoringConfig,
    variable: str,
    given_expr: str,
    expected_answer: Optional[str] = None,
) -> ScoreResult:
    """
    Compute the score for a student's solution.

    Args:
        steps: List of StepResult objects in order
        config: ScoringConfig with M, A, P, milestones
        variable: The variable being solved for (e.g., "x")
        given_expr: The original question expression
        expected_answer: Expected final answer (optional, computed from given if not provided)

    Returns:
        ScoreResult with score, auto_score, needs_review, is_provisional, etc.
    """
    if not steps:
        # No working shown
        return _score_no_working(config, expected_answer)

    # Check for any unverified steps
    has_unverified = any(s.verdict == StepVerdict.unverified for s in steps)
    is_provisional = has_unverified

    # Count invalid steps (with error carried forward logic)
    invalid_count = _count_invalid_steps(steps)

    # Check if work is finished (variable isolated or final simplification)
    is_finished = _is_finished(steps, variable, given_expr)

    if is_finished:
        score = _score_finished(steps, config, invalid_count, expected_answer)
    else:
        score = _score_unfinished(steps, config, invalid_count, expected_answer)

    score = max(0, score)

    # Determine if final answer is correct
    final_answer_correct = _check_final_answer(steps, expected_answer, variable)

    # Check if any milestone was reached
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
    """Score when no working is shown."""
    if expected_answer is None:
        # Can't determine correctness without expected answer
        return ScoreResult(
            score=0,
            auto_score=0,
            needs_review=True,
            is_provisional=True,
            milestones_reached=[],
            final_answer_correct=None,
        )

    # If expected answer is provided, check if student's answer matches
    # In practice, this would come from the student's last step
    # For now, assume no working means 0 unless we can verify
    return ScoreResult(
        score=0,
        auto_score=0,
        needs_review=True,
        is_provisional=True,
        milestones_reached=[],
        final_answer_correct=False,
    )


def _count_invalid_steps(steps: List[StepResult]) -> int:
    """
    Count invalid steps with error carried forward logic.

    A step that follows correctly from an earlier wrong line is not penalised again.
    """
    invalid_count = 0
    last_was_invalid = False

    for i, step in enumerate(steps):
        if step.verdict == StepVerdict.invalid:
            if not last_was_invalid:
                invalid_count += 1
                last_was_invalid = True
            # If last was invalid and this is valid follow-through, don't count
        elif step.verdict == StepVerdict.valid:
            # Valid step after invalid - this is correct follow-through
            last_was_invalid = False
        else:
            # Unverified step - don't reset the chain, but don't count as invalid either
            pass

    return invalid_count


def _is_finished(steps: List[StepResult], variable: str, given_expr: str) -> bool:
    """
    Check if the work is finished.

    For solve-type questions: variable is isolated (e.g., x = 2)
    For simplify/expand: final expression is simplified
    """
    if not steps:
        return False

    last_step = steps[-1]

    # Check if it's an equation with variable isolated
    if "=" in last_step.raw_text:
        parts = last_step.raw_text.split("=")
        if len(parts) == 2:
            lhs = parts[0].strip()
            rhs = parts[1].strip()
            # Check if lhs is just the variable and rhs is a value/expression
            if lhs == variable and variable not in rhs:
                return True
            if rhs == variable and variable not in lhs:
                return True

    # For expressions, could check if it matches expected simplified form
    # This is a simple heuristic - in practice teacher defines milestones
    return False


def _score_finished(
    steps: List[StepResult],
    config: ScoringConfig,
    invalid_count: int,
    expected_answer: Optional[str],
) -> int:
    """Score for finished work."""
    M = config.max_marks
    A = config.answer_marks
    P = config.error_penalty
    n = invalid_count

    # Check if final answer is wrong
    final_answer_wrong = False
    if expected_answer is not None:
        final_answer_wrong = not _check_final_answer(steps, expected_answer, None)

    penalty = P * n
    answer_penalty = A if final_answer_wrong else 0

    return max(0, M - penalty - answer_penalty)


def _score_unfinished(
    steps: List[StepResult],
    config: ScoringConfig,
    invalid_count: int,
    expected_answer: Optional[str],
) -> int:
    """Score for unfinished work."""
    M = config.max_marks
    A = config.answer_marks
    P = config.error_penalty
    n = invalid_count

    # Find highest milestone reached
    milestone_marks = 0
    for milestone_expr, marks in config.milestones:
        # Check if any step matches this milestone
        for step in steps:
            if _expressions_equivalent(step.raw_text, milestone_expr):
                milestone_marks = max(milestone_marks, marks)
                break

    return max(0, min(milestone_marks, M - A) - P * n)


def _check_final_answer(
    steps: List[StepResult],
    expected_answer: Optional[str],
    variable: Optional[str],
) -> bool:
    """Check if the final answer matches the expected answer."""
    if not steps or expected_answer is None:
        return False

    last_step = steps[-1]
    return _expressions_equivalent(last_step.raw_text, expected_answer)


def _check_milestones(
    steps: List[StepResult],
    config: ScoringConfig,
    variable: str,
) -> List[int]:
    """Check which milestones were reached."""
    reached = []
    for milestone_expr, marks in config.milestones:
        for step in steps:
            if _expressions_equivalent(step.raw_text, milestone_expr):
                reached.append(marks)
                break
    return reached


def _expressions_equivalent(expr1: str, expr2: str) -> bool:
    """Simple check if two expression strings are equivalent."""
    # Normalize whitespace
    e1 = expr1.replace(" ", "")
    e2 = expr2.replace(" ", "")
    return e1 == e2


def compute_expected_answer(given_expr: str, variable: str) -> Optional[str]:
    """Compute the expected answer from the given expression using SymPy."""
    try:
        import sympy as sp
        from core.parse import parse_expression, parse_equation

        # Try to parse as equation first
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
    except Exception:
        return None