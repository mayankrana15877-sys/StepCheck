import streamlit as st
from core.db import get_session, init_db
from core.models import Assignment, Question, Submission, Answer, Step, Message
from core.schemas import StepVerdict
from core.extract import ask_doubt
from core.llm import render_mode_banner
import json
import os

st.set_page_config(page_title="Student View", page_icon="🎓", layout="wide")

# Show mode banner
render_mode_banner()

# Get token from query params
query_params = st.query_params
token = query_params.get("token")


def main():
    if not token:
        st.title("🎓 Student View")
        st.info("Please access this page via your private link (with ?token=...).")
        st.stop()

    init_db()

    with next(get_session()) as session:
        from sqlmodel import select
        # Find submission by token
        submission = session.exec(select(Submission).where(Submission.student_token == token)).first()

        if not submission:
            st.error("Invalid or expired link.")
            st.stop()

        if submission.status != "released":
            st.warning("Results not released yet. Please wait for your teacher.")
            st.stop()

        assignment = session.get(Assignment, submission.assignment_id)

        st.title(f"🎓 Your Results: {assignment.title}")
        st.caption(f"Roll Number: {submission.roll_no}")

        # Show image if exists
        image_paths = json.loads(submission.image_paths)
        if image_paths:
            st.image(image_paths[0], caption="Your Answer Sheet", use_container_width=True)

        st.divider()

        # Show each question
        total_score = 0
        total_max = 0

        for answer in submission.answers:
            question = session.get(Question, answer.question_id)
            total_score += answer.score
            total_max += question.max_marks

            with st.expander(f"Question {question.number}: {question.given} — **{answer.score} / {question.max_marks}**", expanded=True):
                st.write(f"**Type:** {question.type} | **Variable:** {question.variable}")

                if answer.needs_review:
                    st.warning("⚠️ This answer needs teacher review")

                steps = session.exec(select(Step).where(Step.answer_id == answer.id).order_by(Step.index)).all()

                for i, step in enumerate(steps):
                    _render_student_step(session, step, i, answer, question)

        st.divider()
        st.subheader(f"Total: {total_score} / {total_max}")


def _render_student_step(session, step: Step, index: int, answer: Answer, question: Question):
    """Render a step for the student view."""
    verdict_colors = {
        "valid": "🟢",
        "invalid": "🔴",
        "unverified": "🟡",
    }
    verdict_labels = {
        "valid": "Correct",
        "invalid": "Incorrect",
        "unverified": "Needs Review",
    }

    # Step header with verdict icon
    verdict = step.verdict
    icon = verdict_colors.get(verdict, "⚪")
    label = verdict_labels.get(verdict, verdict)

    st.markdown(f"### {icon} Step {index + 1}: {label}")

    # Show the student's line
    st.code(step.raw_text, language="text")

    # Show explanation for invalid steps
    if verdict == "invalid":
        if step.explanation:
            st.error(f"**Why it's wrong:** {step.explanation}")
        if step.counterexample and step.counterexample != "lost_solution":
            st.info(f"**Counterexample:** {step.counterexample}")
        elif step.counterexample == "lost_solution":
            st.info("**Lost solution:** A valid solution was lost in this step.")

        # Show correction if available and verified
        if step.correction:
            st.success(f"**Correct step:** {step.correction}")

        # Doubt chat for this step
        _render_doubt_chat(session, step, answer, question)

    elif verdict == "unverified":
        st.warning("This step could not be automatically verified. Your teacher will review it.")
        if step.explanation:
            st.info(f"Note: {step.explanation}")

    # Domain restrictions
    if step.parsed:
        try:
            parsed = json.loads(step.parsed)
            if "domain_restrictions" in parsed:
                for dr in parsed["domain_restrictions"]:
                    st.caption(f"⚠️ Domain restriction: {dr['variable']} {dr['restriction']}")
        except Exception:
            pass


def _render_doubt_chat(session, step: Step, answer: Answer, question: Question):
    """Render doubt chat for a step."""
    st.write("---")
    st.write("**💬 Ask a doubt about this step**")

    # Show existing messages
    messages = session.exec(select(Message).where(Message.step_id == step.id).order_by(Message.created_at)).all()

    for msg in messages:
        if msg.role == "user":
            st.chat_message("user").write(msg.text)
        else:
            st.chat_message("assistant").write(msg.text)

    # Chat input
    if "doubt_count" not in st.session_state:
        st.session_state.doubt_count = {}

    key = f"doubt_{step.id}"
    current_count = st.session_state.doubt_count.get(key, len([m for m in messages if m.role == "user"]))

    if current_count >= 20:
        st.error("Maximum doubts (20) reached for this step.")
    else:
        user_input = st.chat_input("Type your question...", key=f"chat_{step.id}")
        if user_input:
            # Save user message
            user_msg = Message(step_id=step.id, role="user", text=user_input)
            session.add(user_msg)
            session.commit()

            # Get AI response using core.extract
            result = ask_doubt(step.id, user_input)
            if not result.get("success"):
                st.error(f"Failed to get response: {result.get('error')}")

            st.rerun()

    st.caption("⚠️ AI answers can be wrong; ask your teacher if unsure.")


if __name__ == "__main__":
    main()