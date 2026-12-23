"""Tests for the scoring module."""

import pytest
import sympy as sp
from core.score import (
    compute_score,
    ScoringConfig,
    compute_expected_answer,
    _count_invalid_steps,
)
from core.schemas import StepResult, StepVerdict, ScoreResult


def make_step(index: int, raw_text: str, verdict: StepVerdict, kind: str = "equation") -> StepResult:
    """Helper to create a StepResult."""
    return StepResult(
        index=index,
        raw_text=raw_text,
        parsed=None,
        confidence="high",
        verdict=verdict,
        method=None,
        domain_restrictions=[],
        tag=None,
        explanation=None,
        counterexample=None,
        correction=None,
    )


class TestScoringConfig:
    def test_default_penalty(self):
        config = ScoringConfig(max_marks=4, answer_marks=1)
        assert config.error_penalty == 1

    def test_custom_milestones(self):
        config = ScoringConfig(
            max_marks=5,
            answer_marks=1,
            milestones=[("2*x=4", 2), ("x=2", 3)]
        )
        assert len(config.milestones) == 2


class TestCountInvalidSteps:
    def test_single_invalid(self):
        steps = [
            make_step(0, "2*x+6=10", StepVerdict.valid),
            make_step(1, "2*x=4", StepVerdict.invalid),  # wrong step
        ]
        assert _count_invalid_steps(steps) == 1

    def test_invalid_followed_by_valid_followthrough(self):
        """Error carried forward: invalid then valid follow-through should count as 1 invalid."""
        steps = [
            make_step(0, "2*(x+3)=10", StepVerdict.valid),
            make_step(1, "2*x+3=10", StepVerdict.invalid),  # distribution error
            make_step(2, "2*x=7", StepVerdict.valid),  # valid follow-through
            make_step(3, "x=7/2", StepVerdict.valid),  # valid follow-through
        ]
        assert _count_invalid_steps(steps) == 1

    def test_multiple_separate_invalids(self):
        """Two separate invalid steps should count as 2."""
        steps = [
            make_step(0, "2*x+6=10", StepVerdict.valid),
            make_step(1, "2*x=4", StepVerdict.invalid),  # first error
            make_step(2, "x=2", StepVerdict.valid),  # valid follow-through
            make_step(3, "x=5", StepVerdict.invalid),  # second error (not follow-through)
        ]
        assert _count_invalid_steps(steps) == 2

    def test_unverified_does_not_count_as_invalid(self):
        steps = [
            make_step(0, "2*x+6=10", StepVerdict.valid),
            make_step(1, "2*x=4", StepVerdict.unverified),
            make_step(2, "x=2", StepVerdict.valid),
        ]
        assert _count_invalid_steps(steps) == 0


class TestComputeScore:
    def test_example_from_plan(self):
        """Test the example from PLAN.md: 2(x+3)=10, M=4, A=1, P=1.
        Student: 2x+3=10 (invalid), 2x=7 (valid FT), x=7/2 (valid FT).
        Final answer wrong, score = 4 - 1 - 1 = 2.
        """
        x = sp.symbols("x", real=True)
        config = ScoringConfig(max_marks=4, answer_marks=1, error_penalty=1)
        steps = [
            make_step(0, "2*(x+3)=10", StepVerdict.valid),
            make_step(1, "2*x+3=10", StepVerdict.invalid),  # distribution error
            make_step(2, "2*x=7", StepVerdict.valid),  # valid follow-through
            make_step(3, "x=7/2", StepVerdict.valid),  # valid follow-through
        ]
        expected_answer = "x=5"
        result = compute_score(steps, config, "x", "2*(x+3)=10", expected_answer)
        assert result.score == 2
        assert result.auto_score == 2
        assert result.final_answer_correct == False
        assert result.is_provisional == False
        assert result.needs_review == False

    def test_perfect_solution(self):
        """Perfect solution with no errors should get full marks."""
        config = ScoringConfig(max_marks=4, answer_marks=1, error_penalty=1)
        steps = [
            make_step(0, "2*(x+3)=10", StepVerdict.valid),
            make_step(1, "2*x+6=10", StepVerdict.valid),
            make_step(2, "2*x=4", StepVerdict.valid),
            make_step(3, "x=2", StepVerdict.valid),
        ]
        expected_answer = "x=2"
        result = compute_score(steps, config, "x", "2*(x+3)=10", expected_answer)
        assert result.score == 4
        assert result.final_answer_correct == True

    def test_no_working_shown(self):
        """No working shown - should flag for review."""
        config = ScoringConfig(max_marks=4, answer_marks=1, error_penalty=1)
        steps = []
        result = compute_score(steps, config, "x", "2*(x+3)=10", "x=2")
        assert result.needs_review == True
        assert result.is_provisional == True

    def test_unverified_step_makes_provisional(self):
        """Any unverified step makes the score provisional."""
        config = ScoringConfig(max_marks=4, answer_marks=1, error_penalty=1)
        steps = [
            make_step(0, "2*(x+3)=10", StepVerdict.valid),
            make_step(1, "2*x+6=10", StepVerdict.unverified),  # unverified
            make_step(2, "2*x=4", StepVerdict.valid),
            make_step(3, "x=2", StepVerdict.valid),
        ]
        expected_answer = "x=2"
        result = compute_score(steps, config, "x", "2*(x+3)=10", expected_answer)
        assert result.is_provisional == True
        assert result.needs_review == True

    def test_unfinished_work_with_milestones(self):
        """Unfinished work should use milestone scoring."""
        config = ScoringConfig(
            max_marks=5,
            answer_marks=1,
            error_penalty=1,
            milestones=[("2*x+6=10", 2), ("2*x=4", 3)]
        )
        steps = [
            make_step(0, "2*(x+3)=10", StepVerdict.valid),
            make_step(1, "2*x+6=10", StepVerdict.valid),  # reaches first milestone
            # stops here - unfinished
        ]
        expected_answer = "x=2"
        result = compute_score(steps, config, "x", "2*(x+3)=10", expected_answer)
        # min(milestone=2, M-A=4) - P*n = min(2, 4) - 0 = 2
        assert result.score == 2
        assert result.needs_review == True  # unfinished

    def test_unfinished_with_penalty(self):
        """Unfinished work with invalid step."""
        config = ScoringConfig(
            max_marks=5,
            answer_marks=1,
            error_penalty=1,
            milestones=[("2*x+6=10", 2), ("2*x=4", 3)]
        )
        steps = [
            make_step(0, "2*(x+3)=10", StepVerdict.valid),
            make_step(1, "2*x+3=10", StepVerdict.invalid),  # invalid
            make_step(2, "2*x+6=10", StepVerdict.valid),  # reaches first milestone
        ]
        expected_answer = "x=2"
        result = compute_score(steps, config, "x", "2*(x+3)=10", expected_answer)
        # min(milestone=2, M-A=4) - P*n = min(2, 4) - 1 = 1
        assert result.score == 1


class TestComputeExpectedAnswer:
    def test_linear_equation(self):
        ans = compute_expected_answer("2*x+6=10", "x")
        assert ans == "x=2"

    def test_quadratic_equation(self):
        ans = compute_expected_answer("x**2-5*x+6=0", "x")
        # Should be x=2 or x=3
        assert "x=2" in ans and "x=3" in ans

    def test_expression_no_answer(self):
        ans = compute_expected_answer("x**2+2*x+1", "x")
        assert ans is None


if __name__ == "__main__":
    pytest.main([__file__, "-v"])