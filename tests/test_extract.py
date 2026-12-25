"""Regression tests for the pipeline wiring in core/extract.py and core/score.py."""

import json

import pytest
from PIL import Image
from sqlmodel import Session, SQLModel, create_engine, select

import core.db as dbmod
import core.extract as extract
from core.models import Answer, Assignment, Question, Step, Submission
from core.schemas import StepResult, StepVerdict
from core.score import ScoringConfig, compute_score


@pytest.fixture
def engine(tmp_path, monkeypatch):
    """Isolated SQLite database for each test."""
    eng = create_engine(f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    monkeypatch.setattr(dbmod, "engine", eng)
    SQLModel.metadata.create_all(eng)
    return eng


def _make_steps(index_texts, verdicts):
    return [
        StepResult(index=i, raw_text=t, confidence="high", verdict=v)
        for i, (t, v) in enumerate(zip(index_texts, verdicts))
    ]


# --- kind mapping -----------------------------------------------------------

def test_question_kind_mapping():
    assert extract.question_kind("solve", "2*(x+3)=10") == "equation"
    assert extract.question_kind("linear", "2*(x+3)=10") == "equation"
    assert extract.question_kind("quadratic", "x**2-5*x+6=0") == "equation"
    assert extract.question_kind("simplify", "3*(x+2)-2*(x-1)") == "expression"
    assert extract.question_kind("expand", "3*(x+2)") == "expression"
    assert extract.question_kind("", "x+1") == "expression"
    assert extract.question_kind("", "x=1") == "equation"


# --- milestones accept both DB dicts and score tuples -----------------------

def test_milestones_dict_and_tuple_equivalent():
    steps = _make_steps(
        ["2*(x+3)=10", "2*x+6=10"],
        [StepVerdict.valid, StepVerdict.valid],
    )
    tuple_cfg = ScoringConfig(4, 1, 1, [("2*x+6=10", 2)])
    dict_cfg = ScoringConfig(4, 1, 1, [{"expression": "2*x+6=10", "marks": 2}])
    assert compute_score(steps, tuple_cfg, "x", "2*(x+3)=10", "x=2").score == 2
    assert compute_score(steps, dict_cfg, "x", "2*(x+3)=10", "x=2").score == 2


def test_milestones_do_not_match_by_solution_set():
    """A milestone line must match the step text, not merely share its solution set."""
    steps = _make_steps(
        ["2*(x+3)=10", "2*x+6=10"],
        [StepVerdict.valid, StepVerdict.valid],
    )
    cfg = ScoringConfig(5, 1, 1, [("2*x+6=10", 2), ("2*x=4", 3)])
    result = compute_score(steps, cfg, "x", "2*(x+3)=10", "x=2")
    assert result.score == 2
    assert result.milestones_reached == [2]


# --- finished detection and final-answer equivalence ------------------------

def test_or_equation_counts_as_finished():
    steps = _make_steps(
        ["(x-2)*(x-3)=0", "x=2 or x=3"],
        [StepVerdict.valid, StepVerdict.valid],
    )
    cfg = ScoringConfig(3, 1, 1)
    result = compute_score(steps, cfg, "x", "x**2-5*x+6=0", "x=2 or x=3")
    assert result.score == 3
    assert result.needs_review is False
    assert result.final_answer_correct is True


def test_final_answer_whitespace_equivalent():
    steps = _make_steps(
        ["2*x+6=10", "2*x=4", "x = 2"],
        [StepVerdict.valid, StepVerdict.valid, StepVerdict.valid],
    )
    cfg = ScoringConfig(4, 1, 1)
    assert compute_score(steps, cfg, "x", "2*(x+3)=10", "x=2").score == 4


def test_simplify_expression_counts_as_finished():
    steps = _make_steps(
        ["3*x+6-2*x+2", "x+8"],
        [StepVerdict.valid, StepVerdict.valid],
    )
    cfg = ScoringConfig(2, 1, 1)
    result = compute_score(steps, cfg, "x", "3*(x+2)-2*(x-1)", "x+8")
    assert result.score == 2
    assert result.final_answer_correct is True


# --- answer-only (no working shown) -----------------------------------------

def test_answer_only_correct_gets_answer_marks():
    steps = _make_steps(["x=2"], [StepVerdict.valid])
    cfg = ScoringConfig(4, 1, 1)
    result = compute_score(steps, cfg, "x", "2*(x+3)=10", "x=2")
    assert result.score == 1
    assert result.needs_review is True
    assert result.final_answer_correct is True


def test_answer_only_wrong_gets_zero():
    steps = _make_steps(["x=5"], [StepVerdict.invalid])
    cfg = ScoringConfig(4, 1, 1)
    result = compute_score(steps, cfg, "x", "2*(x+3)=10", "x=2")
    assert result.score == 0
    assert result.final_answer_correct is False


# --- process_submission end to end (mocked transcription) -------------------

def _seed(engine, question_type="solve", given="2*(x+3)=10", milestones=None, answer_marks=1):
    with Session(engine) as s:
        a = Assignment(title="T", teacher_passcode="x")
        s.add(a)
        s.flush()
        q = Question(
            assignment_id=a.id,
            number="1",
            type=question_type,
            given=given,
            variable="x",
            max_marks=4,
            answer_marks=answer_marks,
            error_penalty=1,
            milestones=json.dumps(milestones or []),
        )
        s.add(q)
        s.flush()
        img = q_number = f"sheet_{question_type}.png"
        Image.new("RGB", (600, 800), "white").save(img)
        sub = Submission(
            assignment_id=a.id,
            roll_no="R1",
            student_token="tok",
            status="uploaded",
            image_paths=json.dumps([img]),
        )
        s.add(sub)
        s.commit()
        return sub.id


def test_process_submission_scores_plan_example_and_stores_correction(engine, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(dbmod, "engine", engine)
    sub_id = _seed(engine, milestones=[{"expression": "2*x+6=10", "marks": 1}])

    transcription = {"answers": [{"question_number": "1", "steps": [
        {"raw_text": "2*x+6=10", "kind": "equation", "confidence": "high"},
        {"raw_text": "2*x+3=10", "kind": "equation", "confidence": "high"},
        {"raw_text": "2*x=7", "kind": "equation", "confidence": "high"},
        {"raw_text": "x=7/2", "kind": "equation", "confidence": "high"},
    ]}]}
    monkeypatch.setattr(extract, "transcribe_images", lambda *a, **k: transcription)

    result = extract.process_submission(sub_id)
    assert result["success"] is True

    with Session(engine) as s:
        sub = s.get(Submission, sub_id)
        assert sub.status == "checked"
        ans = sub.answers[0]
        assert ans.score == 2
        assert ans.needs_review is False
        steps = s.exec(select(Step).where(Step.answer_id == ans.id).order_by(Step.index)).all()
        assert [st.verdict for st in steps] == ["valid", "invalid", "valid", "valid"]
        assert steps[1].correction == "2*x+6=10"
        assert steps[1].tag is not None


def test_process_submission_unverified_correction_is_not_stored(engine, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(dbmod, "engine", engine)
    sub_id = _seed(engine)

    transcription = {"answers": [{"question_number": "1", "steps": [
        {"raw_text": "2*x+3=10", "kind": "equation", "confidence": "high"},
    ]}]}
    monkeypatch.setattr(extract, "transcribe_images", lambda *a, **k: transcription)
    # A correction that does not follow from the previous line.
    monkeypatch.setattr(extract, "explain_error", lambda **k: {
        "tag": "sign_error", "explanation": "bad", "correction": "x=99",
    })

    result = extract.process_submission(sub_id)
    assert result["success"] is True
    with Session(engine) as s:
        ans = s.exec(select(Answer)).first()
        step = s.exec(select(Step).where(Step.answer_id == ans.id)).first()
        assert step.verdict == "invalid"
        assert step.correction is None


def test_recheck_keeps_steps_and_reruns_verification(engine, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(dbmod, "engine", engine)
    sub_id = _seed(engine)

    # Transcription misreads the final answer as 2.5.
    transcription = {"answers": [{"question_number": "1", "steps": [
        {"raw_text": "2*x+6=10", "kind": "equation", "confidence": "high"},
        {"raw_text": "2*x=4", "kind": "equation", "confidence": "high"},
        {"raw_text": "x=2.5", "kind": "equation", "confidence": "high"},
    ]}]}
    monkeypatch.setattr(extract, "transcribe_images", lambda *a, **k: transcription)
    extract.process_submission(sub_id)

    with Session(engine) as s:
        ans = s.exec(select(Answer)).first()
        answer_id = ans.id
        assert ans.score == 2
        steps = s.exec(select(Step).where(Step.answer_id == ans.id).order_by(Step.index)).all()
        assert steps[2].verdict == "invalid"

        # Teacher fixes the transcription: the student actually wrote x=2.
        steps[2].raw_text = "x=2"
        s.commit()

    res = extract.recheck_answer(answer_id)
    assert res["success"] is True
    with Session(engine) as s:
        ans = s.get(Answer, answer_id)
        steps = s.exec(select(Step).where(Step.answer_id == ans.id).order_by(Step.index)).all()
        assert len(steps) == 3
        assert all(st.verdict == "valid" for st in steps)
        assert ans.score == 4
        assert ans.needs_review is False
