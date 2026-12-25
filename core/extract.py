"""Extraction and processing pipeline for StepCheck.

Coordinates the full pipeline: transcription -> parsing -> verification -> scoring -> explanation.
"""

import json
from pathlib import Path
from typing import Dict, List, Optional, Any

import sympy as sp

from core.db import get_session
from core.models import Assignment, Question, Submission, Answer, Step
from core.schemas import StepResult, StepVerdict, VerificationMethod, ErrorTag, ScoreResult
from core.images import preprocess_image, validate_image
from core.parse import parse_expression, parse_equation
from core.verify import verify_step
from core.score import compute_score, ScoringConfig, compute_expected_answer
from core.llm import (
    transcribe_images,
    explain_error,
    verify_correction,
)


def question_kind(question_type: str, given: str = "") -> str:
    """Map a question's type to the verifier's kind vocabulary: 'equation' or 'expression'."""
    qt = (question_type or "").strip().lower()
    if qt in ("solve", "linear", "quadratic", "equation"):
        return "equation"
    if qt in ("simplify", "expand", "expression"):
        return "expression"
    return "equation" if "=" in (given or "") else "expression"


def step_kind(raw_text: str, fallback: str = "expression") -> str:
    """Infer the verifier kind of a single transcribed line from its text."""
    if "=" in (raw_text or ""):
        return "equation"
    if raw_text and raw_text.strip():
        return "expression"
    return fallback


def _milestones_for(question: Question) -> List[Any]:
    """Parse the question's milestone JSON into a list."""
    raw = question.milestones
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
    except (TypeError, ValueError):
        return []
    return parsed if isinstance(parsed, list) else []


def _score_answer(session, answer: Answer, question: Question, schema_steps: List[StepResult]) -> ScoreResult:
    """Score an answer and write the result back onto the Answer row."""
    config = ScoringConfig(
        max_marks=question.max_marks,
        answer_marks=question.answer_marks,
        error_penalty=question.error_penalty,
        milestones=_milestones_for(question),
    )
    expected_answer = compute_expected_answer(question.given, question.variable)
    score_result = compute_score(schema_steps, config, question.variable, question.given, expected_answer)
    answer.score = score_result.score
    answer.auto_score = score_result.auto_score
    answer.needs_review = score_result.needs_review
    return score_result


def _schema_steps_from(steps) -> List[StepResult]:
    """Convert Step rows into StepResult schemas for the scorer."""
    return [
        StepResult(
            index=s.index,
            raw_text=s.raw_text,
            parsed=s.parsed,
            confidence=s.confidence,
            verdict=StepVerdict(s.verdict),
            method=VerificationMethod(s.method) if s.method else None,
            counterexample=s.counterexample,
        )
        for s in steps
    ]


def process_submission(submission_id: int) -> Dict[str, Any]:
    """Process a submission: transcribe, verify, score, and explain.

    This is the main pipeline function called after upload.
    """
    with next(get_session()) as session:
        submission = session.get(Submission, submission_id)
        if not submission:
            return {"success": False, "error": "Submission not found"}

        assignment = session.get(Assignment, submission.assignment_id)
        if not assignment:
            return {"success": False, "error": "Assignment not found"}

        # Update status
        submission.status = "transcribing"
        session.commit()

        try:
            # 1. Preprocess images
            image_paths = json.loads(submission.image_paths)
            processed_paths = []
            for img_path in image_paths:
                valid, error = validate_image(Path(img_path))
                if not valid:
                    return {"success": False, "error": f"Invalid image: {error}"}
                processed = preprocess_image(Path(img_path), Path("uploads/processed"))
                processed_paths.append(processed)

            # 2. Transcribe
            question_numbers = [q.number for q in assignment.questions]
            given_expressions = {q.number: q.given for q in assignment.questions}

            # In mock mode, pass given_expressions for realistic mock data
            # In real mode, send only images + question numbers (unbiased)
            from core import llm as llm_module
            if llm_module.MOCK_MODE and llm_module.ANTHROPIC_API_KEY:
                # Forced mock with key - use given expressions for realistic mocks
                transcription = transcribe_images(processed_paths, question_numbers, given_expressions)
            elif llm_module.MOCK_MODE:
                # Auto mock (no key) - use given expressions for realistic mocks
                transcription = transcribe_images(processed_paths, question_numbers, given_expressions)
            else:
                # Real API call - UNBIASED: only send images + question numbers
                transcription = transcribe_images(processed_paths, question_numbers)

            # 3. Process each answer
            for ans_data in transcription.get("answers", []):
                q_num = ans_data["question_number"]
                question = next((q for q in assignment.questions if q.number == q_num), None)
                if not question:
                    continue

                # Create Answer record
                answer = Answer(
                    submission_id=submission.id,
                    question_id=question.id,
                    score=0,
                    auto_score=0,
                    needs_review=False,
                )
                session.add(answer)
                session.commit()
                session.refresh(answer)

                # Process steps
                steps_data = ans_data.get("steps", [])
                step_results = _process_steps(session, answer, question, steps_data)

                # 4. Score
                schema_steps = _schema_steps_from(answer.steps)
                _score_answer(session, answer, question, schema_steps)

            # 5. Update status to checked
            submission.status = "checked"
            session.commit()

            return {"success": True, "submission_id": submission_id}

        except Exception as e:
            submission.status = "failed"
            submission.error_message = str(e)
            session.commit()
            return {"success": False, "error": str(e)}


def _stored_steps(session, answer_id: int):
    from sqlmodel import select

    return session.exec(
        select(Step).where(Step.answer_id == answer_id).order_by(Step.index)
    ).all()


def _verify_line(prev_raw, prev_kind, raw_text, declared_kind, variables):
    """Verify one line against the previous line, using the verifier's kind vocabulary."""
    kind = declared_kind if declared_kind in ("equation", "expression") else step_kind(raw_text)
    return verify_step(prev_raw, raw_text, prev_kind, kind, variables)


def _process_steps(
    session,
    answer: Answer,
    question: Question,
    steps_data: List[Dict[str, Any]],
) -> List[StepResult]:
    """Process and verify each step."""
    variables = {question.variable: sp.symbols(question.variable, real=True)}
    step_results = []
    first_kind = question_kind(question.type, question.given)

    for i, step_data in enumerate(steps_data):
        raw_text = step_data["raw_text"]
        kind = step_data.get("kind") or step_kind(raw_text)

        # Previous line: the given for step 0, else the student's previous line.
        prev_raw = question.given if i == 0 else steps_data[i - 1]["raw_text"]
        prev_kind = first_kind if i == 0 else step_kind(prev_raw)

        result = _verify_line(prev_raw, prev_kind, raw_text, kind, variables)
        step_results.append(result)

        step = Step(
            answer_id=answer.id,
            index=i,
            raw_text=raw_text,
            parsed=json.dumps({"expr": raw_text}),
            confidence=step_data.get("confidence", "high"),
            verdict=result.verdict.value,
            method=result.method.value if result.method else None,
            counterexample=result.counterexample,
        )
        if result.domain_restrictions:
            step.parsed = json.dumps({
                "expr": raw_text,
                "domain_restrictions": [
                    {"variable": dr.variable, "restriction": dr.restriction}
                    for dr in result.domain_restrictions
                ],
            })
        session.add(step)

    session.commit()

    _add_explanations(session, answer, question, step_results)

    return step_results


def _add_explanations(
    session,
    answer: Answer,
    question: Question,
    step_results: List[StepResult],
):
    """Add explanations and verified corrections for invalid steps."""
    steps = _stored_steps(session, answer.id)
    variables = {question.variable: sp.symbols(question.variable, real=True)}
    first_kind = question_kind(question.type, question.given)

    for i, (step, result) in enumerate(zip(steps, step_results)):
        if result.verdict != StepVerdict.invalid:
            continue

        prev_raw = question.given if i == 0 else steps[i - 1].raw_text
        prev_kind = first_kind if i == 0 else step_kind(prev_raw)

        explanation = explain_error(
            question_type=question.type,
            given=question.given,
            variable=question.variable,
            previous_line=prev_raw,
            wrong_line=step.raw_text,
            verdict=result.verdict.value,
            counterexample=result.counterexample,
        )

        step.tag = explanation.get("tag")
        step.explanation = explanation.get("explanation")
        step.correction = None

        # Never show an unverified correction: retry once, then drop it.
        correction = explanation.get("correction")
        if correction:
            correction_kind = step_kind(correction, prev_kind)
            if verify_correction(prev_raw, correction, prev_kind, correction_kind, variables):
                step.correction = correction
            else:
                retry = explain_error(
                    question_type=question.type,
                    given=question.given,
                    variable=question.variable,
                    previous_line=prev_raw,
                    wrong_line=step.raw_text,
                    verdict=result.verdict.value,
                    counterexample=result.counterexample,
                )
                retry_correction = retry.get("correction")
                if retry_correction:
                    retry_kind = step_kind(retry_correction, prev_kind)
                    if verify_correction(prev_raw, retry_correction, prev_kind, retry_kind, variables):
                        step.correction = retry_correction

    session.commit()


def recheck_answer(answer_id: int) -> Dict[str, Any]:
    """Re-verify and re-score an answer in place, keeping its steps."""
    with next(get_session()) as session:
        answer = session.get(Answer, answer_id)
        if not answer:
            return {"success": False, "error": "Answer not found"}

        question = session.get(Question, answer.question_id)
        steps = _stored_steps(session, answer.id)

        variables = {question.variable: sp.symbols(question.variable, real=True)}
        first_kind = question_kind(question.type, question.given)

        step_results = []
        for i, step in enumerate(steps):
            prev_raw = question.given if i == 0 else steps[i - 1].raw_text
            prev_kind = first_kind if i == 0 else step_kind(prev_raw)

            result = _verify_line(prev_raw, prev_kind, step.raw_text, None, variables)
            step_results.append(result)

            step.verdict = result.verdict.value
            step.method = result.method.value if result.method else None
            step.counterexample = result.counterexample
            if result.domain_restrictions:
                step.parsed = json.dumps({
                    "expr": step.raw_text,
                    "domain_restrictions": [
                        {"variable": dr.variable, "restriction": dr.restriction}
                        for dr in result.domain_restrictions
                    ],
                })
            # Explanations are regenerated below; clear any stale ones.
            step.tag = None
            step.explanation = None
            step.correction = None

        session.commit()

        _add_explanations(session, answer, question, step_results)

        _score_answer(session, answer, question, _schema_steps_from(steps))
        session.commit()

        return {"success": True, "score": answer.score}


def override_marks(answer_id: int, new_score: int, note: str) -> Dict[str, Any]:
    """Teacher override of marks with a note."""
    with next(get_session()) as session:
        answer = session.get(Answer, answer_id)
        if not answer:
            return {"success": False, "error": "Answer not found"}

        question = session.get(Question, answer.question_id)
        if new_score < 0 or new_score > question.max_marks:
            return {"success": False, "error": "Invalid score"}

        answer.score = new_score
        answer.override_note = note
        answer.needs_review = True
        session.commit()

        return {"success": True, "score": new_score}


def release_results(submission_id: int) -> Dict[str, Any]:
    """Release results for a submission."""
    with next(get_session()) as session:
        submission = session.get(Submission, submission_id)
        if not submission:
            return {"success": False, "error": "Submission not found"}

        submission.status = "released"
        for answer in submission.answers:
            answer.needs_review = False
        session.commit()

        return {"success": True}


def class_summary(assignment_id: int) -> Dict[str, Any]:
    """Get class summary analytics."""
    from core.analytics import compute_class_analytics

    with next(get_session()) as session:
        assignment = session.get(Assignment, assignment_id)
        if not assignment:
            return {"error": "Assignment not found"}

        from sqlmodel import select
        submissions = session.exec(
            select(Submission).where(
                Submission.assignment_id == assignment_id,
                Submission.status == "released"
            )
        ).all()

        return compute_class_analytics(session, assignment, submissions)


def student_view(student_token: str) -> Optional[Dict[str, Any]]:
    """Get student view data."""
    with next(get_session()) as session:
        from sqlmodel import select
        submission = session.exec(
            select(Submission).where(Submission.student_token == student_token)
        ).first()

        if not submission:
            return None

        if submission.status != "released":
            return {"status": "not_released"}

        assignment = session.get(Assignment, submission.assignment_id)

        result = {
            "assignment_title": assignment.title,
            "roll_no": submission.roll_no,
            "image_paths": json.loads(submission.image_paths),
            "answers": [],
        }

        for answer in submission.answers:
            question = session.get(Question, answer.question_id)
            steps = session.exec(
                select(Step).where(Step.answer_id == answer.id).order_by(Step.index)
            ).all()

            result["answers"].append({
                "question_number": question.number,
                "question_given": question.given,
                "question_type": question.type,
                "variable": question.variable,
                "score": answer.score,
                "max_marks": question.max_marks,
                "needs_review": answer.needs_review,
                "steps": [
                    {
                        "index": s.index,
                        "raw_text": s.raw_text,
                        "verdict": s.verdict,
                        "method": s.method,
                        "counterexample": s.counterexample,
                        "tag": s.tag,
                        "explanation": s.explanation,
                        "correction": s.correction,
                        "parsed": s.parsed,
                    }
                    for s in steps
                ],
            })

        return result


def ask_doubt(step_id: int, question_text: str) -> Dict[str, Any]:
    """Process a student doubt question."""
    from core.llm import answer_doubt

    with next(get_session()) as session:
        step = session.get(Step, step_id)
        if not step:
            return {"success": False, "error": "Step not found"}

        answer = session.get(Answer, step.answer_id)
        question = session.get(Question, answer.question_id)
        submission = session.get(Submission, answer.submission_id)

        # Get all steps for context
        steps = session.exec(
            __import__("sqlmodel", fromlist=["select"]).select(Step).where(Step.answer_id == answer.id).order_by(Step.index)
        ).all()

        student_steps = [
            {
                "raw_text": s.raw_text,
                "verdict": s.verdict,
                "explanation": s.explanation,
                "correction": s.correction,
            }
            for s in steps
        ]

        response = answer_doubt(
            question_type=question.type,
            given=question.given,
            variable=question.variable,
            student_steps=student_steps,
            step_index=step.index,
            question=question_text,
        )

        # Save message
        from core.models import Message
        user_msg = Message(step_id=step_id, role="user", text=question_text)
        ai_msg = Message(step_id=step_id, role="assistant", text=response)
        session.add(user_msg)
        session.add(ai_msg)
        session.commit()

        return {"success": True, "response": response}