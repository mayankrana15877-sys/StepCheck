import streamlit as st
from core.db import get_session, init_db
from core.models import Assignment, Question, Submission, Answer, Step
from core.analytics import compute_class_analytics
from core.llm import render_mode_banner
import json
import pandas as pd
import os

st.set_page_config(page_title="Class View", page_icon="📊", layout="wide")

# Show mode banner
render_mode_banner()

st.title("📊 Class View")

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

with next(get_session()) as session:
    from sqlmodel import select
    # Assignment selector
    st.subheader("Select Assignment")
    assignments = session.exec(select(Assignment)).all()
    if not assignments:
        st.warning("No assignments found. Create one in Teacher Setup first.")
        st.stop()

    assignment_options = {f"{a.title} (ID: {a.id})": a.id for a in assignments}
    selected_assignment_name = st.selectbox("Assignment", list(assignment_options.keys()))
    assignment_id = assignment_options[selected_assignment_name]
    assignment = session.get(Assignment, assignment_id)

    st.divider()

    # Get all released submissions
    submissions = session.exec(
        select(Submission).where(
            Submission.assignment_id == assignment_id,
            Submission.status == "released"
        )
    ).all()

    if not submissions:
        st.info("No released submissions yet. Release results from the Review page.")
        st.stop()

    # Compute class analytics using shared module
    analytics = compute_class_analytics(session, assignment, submissions)

    # Summary metrics
    st.subheader("Class Summary")
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Total Students", len(submissions))
    with col2:
        st.metric("Questions", len(assignment.questions))
    with col3:
        avg_score = analytics["avg_score"]
        st.metric("Average Score", f"{avg_score:.1f}" if avg_score else "N/A")
    with col4:
        fully_correct = analytics["fully_correct_pct"]
        st.metric("Fully Correct %", f"{fully_correct:.1f}%")

    st.divider()

    # Per-question analysis
    st.subheader("Per-Question Analysis")

    for question in assignment.questions:
        with st.expander(f"Question {question.number}: {question.given} (M={question.max_marks})", expanded=True):
            q_analytics = analytics["questions"][question.id]

            col1, col2 = st.columns([1, 2])

            with col1:
                st.write(f"**Type:** {question.type}")
                st.write(f"**Average Marks:** {q_analytics['avg_marks']:.2f} / {question.max_marks}")
                st.write(f"**Fully Correct:** {q_analytics['fully_correct_pct']:.1f}%")
                st.write(f"**Awaiting Review:** {q_analytics['awaiting_review']}")

                # Error tag distribution
                if q_analytics["error_tags"]:
                    st.write("**Error Tags:**")
                    tag_df = pd.DataFrame(
                        list(q_analytics["error_tags"].items()),
                        columns=["Tag", "Count"]
                    )
                    st.bar_chart(tag_df.set_index("Tag"))

            with col2:
                # Most common first wrong step
                if q_analytics["first_wrong_steps"]:
                    st.write("**Most Common First Wrong Step:**")
                    for step_text, count in q_analytics["first_wrong_steps"].most_common(3):
                        st.write(f"  • {step_text} ({count} students)")

                # Student marks table
                st.write("**Student Marks:**")
                marks_data = []
                for sub in submissions:
                    answer = next((a for a in sub.answers if a.question_id == question.id), None)
                    if answer:
                        marks_data.append({
                            "Roll No": sub.roll_no,
                            "Score": answer.score,
                            "Auto Score": answer.auto_score,
                            "Needs Review": "⚠️" if answer.needs_review else "",
                            "Status": sub.status
                        })
                if marks_data:
                    st.dataframe(pd.DataFrame(marks_data), use_container_width=True)

    st.divider()

    # Overall tag bar chart
    st.subheader("Overall Error Tag Distribution")
    if analytics["all_error_tags"]:
        all_tags_df = pd.DataFrame(
            list(analytics["all_error_tags"].items()),
            columns=["Tag", "Count"]
        )
        st.bar_chart(all_tags_df.set_index("Tag"), use_container_width=True)


if __name__ == "__main__":
    pass