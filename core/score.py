"""Scoring module for StepCheck.

Implements the scoring rules from PLAN.md section 6.5:
- M = max marks, A = answer marks, P = penalty (default 1), n = invalid steps
- No working: A if answer correct, else 0; flag for review
- Finished: max(0, M - P*n - (A if final answer wrong else 0))
- Unfinished: max(0, min(milestone marks reached, M - A) - P*n)
- Correct follow-through from wrong line is not penalised again
- Any unverified step makes score provisional
"""

import re
from dataclasses import dataclass
from typing import List, Optional
from core.schemas import StepResult, StepVerdict, ScoreResult


def _normalize_milestone(m):
    """Accept both ('expr', marks) tuples and {'expression', 'marks'} dicts."""
    if isinstance(m, dict):
        expr = m.get("expression", m.get("expr", ""))
        return (str(expr), int(m.get("marks", 0) or 0))
    if isinstance(m, (list, tuple)) and len(m) == 2:
        return (str(m[0]), int(m[1]))
    return ("", 0)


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
        self.milestones = [_normalize_milestone(m) for m in self.milestones]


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

    # Only the final answer is written (no working shown): A if correct, else 0.
    if len(steps) == 1 and _is_finished(steps, variable, given_expr):
        return _score_answer_only(steps[0], config, expected_answer)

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


def _score_answer_only(step: StepResult, config: ScoringConfig, expected_answer: Optional[str]) -> ScoreResult:
    """Score a sheet where the student wrote only the final answer (no working shown)."""
    is_correct = expected_answer is not None and _answers_equivalent(step.raw_text, expected_answer)
    score = config.answer_marks if is_correct else 0
    return ScoreResult(
        score=score,
        auto_score=score,
        needs_review=True,
        is_provisional=step.verdict == StepVerdict.unverified,
        milestones_reached=[],
        final_answer_correct=is_correct,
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


def _is_isolated_equation(text: str, variable: str) -> bool:
    """True if the line is an equation with the variable alone on one side (handles 'or')."""
    if not variable or "=" not in text:
        return False
    for part in re.split(r"\s+or\s+", text):
        if "=" not in part:
            return False
        lhs, _, rhs = part.partition("=")
        lhs, rhs = lhs.strip(), rhs.strip()
        if lhs == variable and variable not in rhs:
            continue
        if rhs == variable and variable not in lhs:
            continue
        return False
    return True


def _is_finished(steps: List[StepResult], variable: str, given_expr: str) -> bool:
    """
    Check if the work is finished.

    For solve-type questions: variable is isolated (e.g., x = 2 or x = 2 or x = 3).
    For simplify/expand: the last step is not an equation (a simplified expression).
    """
    if not steps:
        return False

    last_text = steps[-1].raw_text

    if "=" in last_text:
        return _is_isolated_equation(last_text, variable)

    # A standalone expression: finished if the given was an expression (not an equation).
    return "=" not in (given_expr or "")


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
    """Check if the finished final answer matches the expected answer."""
    if not steps or expected_answer is None:
        return False

    last_step = steps[-1]
    if variable is not None and not _is_finished(steps, variable, ""):
        return False
    return _answers_equivalent(last_step.raw_text, expected_answer)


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
    """Normalized string compare used to match a step against a milestone line."""
    e1 = re.sub(r"\s+", "", expr1 or "").lower()
    e2 = re.sub(r"\s+", "", expr2 or "").lower()
    return e1 == e2


def _answers_equivalent(line: str, expected: str) -> bool:
    """Check whether a final answer line means the same thing as the expected answer."""
    if _expressions_equivalent(line, expected):
        return True

    # Compare by SymPy when both parse in the same category.
    try:
        import sympy as sp
        from core.parse import parse_expression

        eq_line, eq_expected = "=" in (line or ""), "=" in (expected or "")
        if eq_line and eq_expected:
            s1 = _solution_set(line, None)
            s2 = _solution_set(expected, None)
            if s1 is not None and s2 is not None:
                return s1 == s2
        if not eq_line and not eq_expected:
            a = parse_expression(line or "")
            b = parse_expression(expected or "")
            return sp.simplify(a.expr - b.expr) == 0
    except Exception:
        pass
    return False


def _solution_set(text: str, variable: Optional[str]):
    """Real solution set of an equation line (possibly 'or'-joined), or None if unparseable."""
    import sympy as sp
    from core.parse import parse_equation

    def add_equation(result, lhs, rhs):
        var = variable or _single_symbol(lhs, rhs)
        if var is None:
            return None
        return result.union(sp.solveset(sp.Eq(lhs, rhs), var, domain=sp.S.Reals))

    try:
        parts = [p.strip() for p in re.split(r"\s+or\s+", text.strip())]
        result = sp.EmptySet
        for part in parts:
            parsed = parse_equation(part, {"x": sp.symbols("x", real=True)})
            if isinstance(parsed, tuple) and parsed and parsed[0] == "or":
                for lhs, rhs in parsed[1:]:
                    result = add_equation(result, lhs, rhs)
                    if result is None:
                        return None
            else:
                lhs, rhs = parsed
                result = add_equation(result, lhs, rhs)
                if result is None:
                    return None
        return result
    except Exception:
        return None


def _single_symbol(lhs, rhs):
    import sympy as sp
    syms = lhs.free_symbols | rhs.free_symbols
    if len(syms) != 1:
        return None
    name = next(iter(syms)).name
    return sp.symbols(name, real=True)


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