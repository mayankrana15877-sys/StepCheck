import streamlit as st
from core.db import get_session, init_db
from core.models import Assignment, Question, Submission, Answer, Step
from core.schemas import StepResult, StepVerdict, VerificationMethod, ErrorTag
from core.extract import recheck_answer, release_results, override_marks
from core.llm import render_mode_banner
import json
import os

st.set_page_config(page_title="Review", page_icon="🔍", layout="wide")


def main():
    # Show mode banner
    render_mode_banner()

    st.title("🔍 Review Transcription & Marks")

    # Passcode check
    passcode = st.text_input("Teacher Passcode", type="password")
    if not passcode:
        st.stop()

    from dotenv import load_dotenv
    load_dotenv()
    if passcode != os.getenv("TEACHER_PASSCODE", "changeme"):
        st.error("Invalid passcode")
        st.stop()

    init_db()

    # Get submission from session state or query param
    submission_id = st.session_state.get("review_submission_id")
    if not submission_id:
        # Check query params
        query_params = st.query_params
        if "submission_id" in query_params:
            submission_id = int(query_params["submission_id"])
            st.session_state["review_submission_id"] = submission_id

    if not submission_id:
        st.error("No submission selected. Go back to Upload & Review.")
        st.stop()

    with next(get_session()) as session:
        submission = session.get(Submission, submission_id)
        if not submission:
            st.error("Submission not found")
            st.stop()

        assignment = session.get(Assignment, submission.assignment_id)

        st.subheader(f"Review: {assignment.title} - Roll {submission.roll_no}")
        st.caption(f"Status: {submission.status} | Token: {submission.student_token}")

        # Show image if exists
        image_paths = json.loads(submission.image_paths)
        if image_paths:
            col1, col2 = st.columns([1, 2])
            with col1:
                st.image(image_paths[0], caption="Student Answer Sheet", use_container_width=True)

            with col2:
                _render_review_form(session, submission, assignment)

        else:
            _render_review_form(session, submission, assignment)

        # Actions
        st.divider()
        col1, col2, col3 = st.columns(3)
        with col1:
            if st.button("← Back to Upload", use_container_width=True):
                st.switch_page("pages/2_Upload_Review.py")

        with col2:
            if submission.status == "checked":
                if st.button("Release Results", type="primary", use_container_width=True):
                    result = release_results(submission_id)
                    if result.get("success"):
                        st.success("Results released!")
                    else:
                        st.error(f"Failed: {result.get('error', 'Unknown error')}")
                    st.rerun()

        with col3:
            if st.button("Re-check", use_container_width=True):
                # Re-check all answers
                for answer in submission.answers:
                    recheck_answer(answer.id)
                st.success("Re-check complete!")
                st.rerun()


def _render_review_form(session, submission: Submission, assignment: Assignment):
    """Render the review form for all answers."""
    for answer in submission.answers:
        question = session.get(Question, answer.question_id)
        with st.expander(f"Question {question.number}: {question.given} (M={question.max_marks})", expanded=True):
            st.write(f"**Type:** {question.type} | **Variable:** {question.variable}")
            st.write(f"**Auto Score:** {answer.auto_score} | **Final Score:** {answer.score} | **Needs Review:** {answer.needs_review}")

            from sqlmodel import select
            # Show steps
            steps = session.exec(select(Step).where(Step.answer_id == answer.id).order_by(Step.index)).all()

            for i, step in enumerate(steps):
                _render_step_editor(session, step, answer, question, i)

            # Override score
            st.write("---")
            new_score = st.number_input(
                "Override Score",
                min_value=0,
                max_value=question.max_marks,
                value=answer.score,
                key=f"score_{answer.id}"
            )
            override_note = st.text_input(
                "Override Note",
                value=answer.override_note or "",
                key=f"note_{answer.id}"
            )

            if st.button("Save Override", key=f"save_{answer.id}"):
                result = override_marks(answer.id, new_score, override_note)
                if result.get("success"):
                    st.success("Override saved!")
                else:
                    st.error(f"Failed: {result.get('error', 'Unknown error')}")
                st.rerun()


def _render_step_editor(session, step: Step, answer: Answer, question: Question, index: int):
    """Render editor for a single step."""
    verdict_colors = {
        "valid": "🟢",
        "invalid": "🔴",
        "unverified": "🟡",
    }
    verdict_icons = {
        "valid": "✓",
        "invalid": "✗",
        "unverified": "?",
    }

    col1, col2, col3, col4 = st.columns([3, 1, 2, 2])

    with col1:
        # Raw text (editable)
        new_text = st.text_input(
            f"Step {index + 1}",
            value=step.raw_text,
            key=f"text_{step.id}",
            label_visibility="collapsed"
        )

    with col2:
        # Verdict
        verdict_options = ["valid", "invalid", "unverified"]
        current_idx = verdict_options.index(step.verdict) if step.verdict in verdict_options else 2
        new_verdict = st.selectbox(
            "Verdict",
            verdict_options,
            index=current_idx,
            key=f"verdict_{step.id}",
            label_visibility="collapsed"
        )

    with col3:
        # Method
        method_options = ["exact", "counterexample", "timeout", "parse_error", "unsupported", ""]
        method_idx = method_options.index(step.method) if step.method in method_options else 5
        new_method = st.selectbox(
            "Method",
            method_options,
            index=method_idx,
            key=f"method_{step.id}",
            label_visibility="collapsed"
        )

    with col4:
        # Confidence
        conf_options = ["high", "low"]
        conf_idx = conf_options.index(step.confidence) if step.confidence in conf_options else 0
        new_conf = st.selectbox(
            "Confidence",
            conf_options,
            index=conf_idx,
            key=f"conf_{step.id}",
            label_visibility="collapsed"
        )

    # Show counterexample if present
    if step.counterexample:
        st.caption(f"Counterexample: {step.counterexample}")

    # Show domain restrictions
    if step.parsed:
        try:
            parsed = json.loads(step.parsed)
            if "domain_restrictions" in parsed:
                for dr in parsed["domain_restrictions"]:
                    st.caption(f"Domain: {dr['variable']} {dr['restriction']}")
        except Exception:
            pass

    # Save button for this step
    if st.button("Save Step", key=f"save_step_{step.id}"):
        step.raw_text = new_text
        step.verdict = new_verdict
        step.method = new_method if new_method else None
        step.confidence = new_conf
        session.commit()
        st.success(f"Step {index + 1} updated!")
        st.rerun()

    st.divider()


if __name__ == "__main__":
    main()