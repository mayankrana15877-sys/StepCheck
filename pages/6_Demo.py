import streamlit as st
from core.db import get_session, init_db
from core.models import Assignment, Question, Submission, Answer, Step
from core.schemas import StepVerdict, VerificationMethod
from core.llm import render_mode_banner
import json
import uuid
from datetime import datetime, timedelta, timezone

st.set_page_config(page_title="Demo Data", page_icon="🎬", layout="wide")


def main():
    # Show mode banner
    render_mode_banner()

    init_db()

    st.title("🎬 Demo Data Generator")
    st.caption("Create sample classes, assignments, and submissions for testing")

    with next(get_session()) as session:
        # Check if demo data already exists
        from sqlmodel import select
        existing_assignment = session.exec(select(Assignment).where(Assignment.title == "Demo: Algebra Basics")).first()

        if existing_assignment:
            st.success("Demo data already exists!")
            st.info(f"Assignment: {existing_assignment.title} (ID: {existing_assignment.id})")
            st.info(f"Teacher passcode: {existing_assignment.teacher_passcode}")

            if st.button("Regenerate Demo Data", type="secondary"):
                # Delete existing demo data
                _delete_demo_data(session)
                st.rerun()
        else:
            st.info("No demo data found. Click below to create it.")
            if st.button("Create Demo Data", type="primary"):
                _create_demo_data(session)
                st.success("Demo data created!")
                st.rerun()

        st.divider()

        # Show all assignments for reference
        st.subheader("All Assignments")
        assignments = session.exec(select(Assignment)).all()
        for a in assignments:
            with st.expander(f"{a.title} (Passcode: {a.teacher_passcode})"):
                st.write(f"ID: {a.id}")
                st.write(f"Created: {a.created_at}")
                questions = session.exec(select(Question).where(Question.assignment_id == a.id)).all()
                for q in questions:
                    st.write(f"  Q{q.number}: {q.given} (M={q.max_marks}, A={q.answer_marks}, P={q.penalty})")


def _delete_demo_data(session):
    """Delete all demo assignments and related data."""
    from sqlmodel import select
    demo_assignments = session.exec(select(Assignment).where(Assignment.title.like("Demo:%"))).all()
    for a in demo_assignments:
        # Delete cascades to questions, submissions, answers, steps, messages
        session.delete(a)
    session.commit()


def _create_demo_data(session):
    """Create a full demo class with assignments, questions, and submissions."""
    # Create assignment
    assignment = Assignment(
        title="Demo: Algebra Basics",
        teacher_passcode="demo123",
        created_at=datetime.now(timezone.utc) - timedelta(days=2),
    )
    session.add(assignment)
    session.flush()

    # Create questions
    questions_data = [
        {
            "number": 1,
            "type": "linear",
            "given": "Solve: 2(x + 3) = 10",
            "variable": "x",
            "max_marks": 4,
            "answer_marks": 1,
            "penalty": 1,
            "milestones": json.dumps({
                "expand": 1,
                "isolate": 1,
                "solve": 1
            }),
            "expected_answer": "x=2",
        },
        {
            "number": 2,
            "type": "quadratic",
            "given": "Solve: x^2 - 5x + 6 = 0",
            "variable": "x",
            "max_marks": 3,
            "answer_marks": 1,
            "penalty": 1,
            "milestones": json.dumps({
                "factor": 1,
                "solve": 1
            }),
            "expected_answer": "x=2 or x=3",
        },
        {
            "number": 3,
            "type": "expression",
            "given": "Simplify: 3(x + 2) - 2(x - 1)",
            "variable": "x",
            "max_marks": 2,
            "answer_marks": 1,
            "penalty": 1,
            "milestones": json.dumps({
                "expand": 1,
                "collect": 1
            }),
            "expected_answer": "x+8",
        },
    ]

    questions = []
    for qd in questions_data:
        q = Question(assignment_id=assignment.id, **qd)
        session.add(q)
        questions.append(q)
    session.flush()

    # Create submissions with various scenarios
    submissions_data = [
        {
            "roll_no": "A001",
            "student_token": str(uuid.uuid4())[:8],
            "status": "released",
            "answers": [
                # Perfect solution
                {
                    "question_id": questions[0].id,
                    "score": 4,
                    "provisional": False,
                    "needs_review": False,
                    "steps": [
                        {"index": 0, "raw_text": "2(x + 3) = 10", "verdict": "valid", "method": "exact"},
                        {"index": 1, "raw_text": "2x + 6 = 10", "verdict": "valid", "method": "exact"},
                        {"index": 2, "raw_text": "2x = 4", "verdict": "valid", "method": "exact"},
                        {"index": 3, "raw_text": "x = 2", "verdict": "valid", "method": "exact"},
                    ]
                },
                # Perfect quadratic
                {
                    "question_id": questions[1].id,
                    "score": 3,
                    "provisional": False,
                    "needs_review": False,
                    "steps": [
                        {"index": 0, "raw_text": "x^2 - 5x + 6 = 0", "verdict": "valid", "method": "exact"},
                        {"index": 1, "raw_text": "(x - 2)(x - 3) = 0", "verdict": "valid", "method": "exact"},
                        {"index": 2, "raw_text": "x = 2 or x = 3", "verdict": "valid", "method": "exact"},
                    ]
                },
                # Perfect simplification
                {
                    "question_id": questions[2].id,
                    "score": 2,
                    "provisional": False,
                    "needs_review": False,
                    "steps": [
                        {"index": 0, "raw_text": "3(x + 2) - 2(x - 1)", "verdict": "valid", "method": "exact"},
                        {"index": 1, "raw_text": "3x + 6 - 2x + 2", "verdict": "valid", "method": "exact"},
                        {"index": 2, "raw_text": "x + 8", "verdict": "valid", "method": "exact"},
                    ]
                },
            ]
        },
        {
            "roll_no": "A002",
            "student_token": str(uuid.uuid4())[:8],
            "status": "released",
            "answers": [
                # One invalid step (error carried forward)
                {
                    "question_id": questions[0].id,
                    "score": 2,
                    "provisional": False,
                    "needs_review": False,
                    "steps": [
                        {"index": 0, "raw_text": "2(x + 3) = 10", "verdict": "valid", "method": "exact"},
                        {"index": 1, "raw_text": "2x + 3 = 10", "verdict": "invalid", "method": "counterexample",
                         "explanation": "Should be 2x + 6 = 10 (forgot to multiply 3 by 2)",
                         "counterexample": "x=2 gives 7=10", "correction": "2x + 6 = 10", "tag": "distribution_error"},
                        {"index": 2, "raw_text": "2x = 7", "verdict": "valid", "method": "exact"},  # Follow-through
                        {"index": 3, "raw_text": "x = 3.5", "verdict": "valid", "method": "exact"},  # Follow-through
                    ]
                },
                # Quadratic with lost solution
                {
                    "question_id": questions[1].id,
                    "score": 1,
                    "provisional": False,
                    "needs_review": False,
                    "steps": [
                        {"index": 0, "raw_text": "x^2 - 5x + 6 = 0", "verdict": "valid", "method": "exact"},
                        {"index": 1, "raw_text": "x(x - 5) = -6", "verdict": "invalid", "method": "counterexample",
                         "explanation": "Lost solution x=3. Dividing by (x-2) loses a solution.",
                         "counterexample": "lost_solution", "correction": "(x - 2)(x - 3) = 0", "tag": "lost_solution"},
                        {"index": 2, "raw_text": "x = 2", "verdict": "valid", "method": "exact"},
                    ]
                },
                # Simplification with unverified step
                {
                    "question_id": questions[2].id,
                    "score": 1,
                    "provisional": True,
                    "needs_review": True,
                    "steps": [
                        {"index": 0, "raw_text": "3(x + 2) - 2(x - 1)", "verdict": "valid", "method": "exact"},
                        {"index": 1, "raw_text": "3x + 6 - 2x - 2", "verdict": "unverified", "method": "unsupported",
                         "explanation": "Sign error on -2(-1), but could not be auto-verified"},
                        {"index": 2, "raw_text": "x + 4", "verdict": "valid", "method": "exact"},
                    ]
                },
            ]
        },
        {
            "roll_no": "A003",
            "student_token": str(uuid.uuid4())[:8],
            "status": "released",
            "answers": [
                # No working, wrong answer
                {
                    "question_id": questions[0].id,
                    "score": 0,
                    "provisional": False,
                    "needs_review": True,
                    "steps": [
                        {"index": 0, "raw_text": "x = 5", "verdict": "invalid", "method": "counterexample",
                         "explanation": "No working shown. Answer is incorrect.",
                         "counterexample": "2(5+3)=16≠10", "correction": "x=2", "tag": "no_working_wrong_answer"},
                    ]
                },
                # No working, correct answer
                {
                    "question_id": questions[1].id,
                    "score": 1,  # answer_marks only
                    "provisional": False,
                    "needs_review": True,
                    "steps": [
                        {"index": 0, "raw_text": "x = 2 or x = 3", "verdict": "valid", "method": "exact",
                         "explanation": "No working shown but answer is correct"},
                    ]
                },
                # Unfinished - only first milestone
                {
                    "question_id": questions[2].id,
                    "score": 1,
                    "provisional": True,
                    "needs_review": False,
                    "steps": [
                        {"index": 0, "raw_text": "3(x + 2) - 2(x - 1)", "verdict": "valid", "method": "exact"},
                        {"index": 1, "raw_text": "3x + 6 - 2x + 2", "verdict": "valid", "method": "exact"},
                        # Missing final collection step
                    ]
                },
            ]
        },
        {
            "roll_no": "A004",
            "student_token": str(uuid.uuid4())[:8],
            "status": "pending",  # Not released yet
            "answers": [
                {
                    "question_id": questions[0].id,
                    "score": 0,
                    "provisional": True,
                    "needs_review": True,
                    "steps": [
                        {"index": 0, "raw_text": "2(x + 3) = 10", "verdict": "valid", "method": "exact"},
                        {"index": 1, "raw_text": "2x + 6 = 10", "verdict": "valid", "method": "exact"},
                    ]
                },
            ]
        },
    ]

    for sd in submissions_data:
        submission = Submission(
            assignment_id=assignment.id,
            roll_no=sd["roll_no"],
            student_token=sd["student_token"],
            image_paths=json.dumps([]),
            status=sd["status"],
            created_at=datetime.now(timezone.utc) - timedelta(days=1),
        )
        session.add(submission)
        session.flush()

        for ad in sd["answers"]:
            answer = Answer(
                submission_id=submission.id,
                question_id=ad["question_id"],
                score=ad["score"],
                provisional=ad["provisional"],
                needs_review=ad["needs_review"],
            )
            session.add(answer)
            session.flush()

            for step_data in ad["steps"]:
                step = Step(
                    answer_id=answer.id,
                    index=step_data["index"],
                    raw_text=step_data["raw_text"],
                    verdict=step_data["verdict"],
                    method=step_data.get("method"),
                    explanation=step_data.get("explanation"),
                    counterexample=step_data.get("counterexample"),
                    correction=step_data.get("correction"),
                    tag=step_data.get("tag"),
                )
                session.add(step)

    session.commit()


if __name__ == "__main__":
    main()