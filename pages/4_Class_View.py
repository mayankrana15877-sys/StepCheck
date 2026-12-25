import streamlit as st
from core.db import get_session, init_db
from core.models import Assignment, Question, Submission, Answer, Step
from core.analytics import compute_class_analytics
import pandas as pd
import os
from datetime import datetime

st.set_page_config(page_title="Class View", page_icon="📊", layout="wide")

st.title("📊 Class View")

# Passcode check
passcode = st.text_input("Teacher Passcode", type="password", help="Enter the teacher passcode")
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

    # Header
    st.markdown("## 📊 Class Overview")

    # Assignment selector
    st.subheader("Select Assignment")
    assignments = session.exec(select(Assignment)).all()
    if not assignments:
        st.warning("No assignments found. Create one in Teacher Setup first.")
        st.stop()

    assignment_options = {f"{a.title} (ID: {a.id})": a.id for a in assignments}
    selected_assignment_name = st.selectbox("Assignment", list(assignment_options.keys()),
                                            help="Select an assignment to view class analytics")
    assignment_id = assignment_options[selected_assignment_name]
    assignment = session.get(Assignment, assignment_id)

    # Assignment info cards
    c1, c2 = st.columns(2)
    with c1:
        st.caption(f"**Created:** {assignment.created_at.strftime('%Y-%m-%d')}")
    with c2:
        st.caption(f"**Questions:** {len(assignment.questions)}")

    st.divider()

    # Get all released submissions
    submissions = session.exec(
        select(Submission).where(
            Submission.assignment_id == assignment_id,
            Submission.status == "released"
        )
    ).all()

    if not submissions:
        st.info("📭 No released submissions yet. "
                "Release results from the **Review** page to see class analytics.")
        st.stop()

    # Compute class analytics
    analytics = compute_class_analytics(session, assignment, submissions)

    # === Class Summary Section ===
    st.markdown("### 📈 Class Summary")

    total_students = len(submissions)
    total_questions = len(assignment.questions)
    avg_score = analytics["avg_score"]
    fully_correct_pct = analytics["fully_correct_pct"]

    # Key metrics row
    summary_cols = st.columns(4)
    with summary_cols[0]:
        st.metric("👩‍🏫 Total Students", total_students)
    with summary_cols[1]:
        st.metric("❓ Total Questions", total_questions)
    with summary_cols[2]:
        st.metric("📝 Average Score", f"{avg_score:.1f}" if avg_score else "N/A")
    with summary_cols[3]:
        st.metric("✅ Fully Correct %", f"{fully_correct_pct:.1f}%")

    st.caption(f"*Data from {total_students} released submissions, analysed {datetime.now().strftime('%H:%M:%S')}*")
    st.divider()

    # === Per-Question Analysis ===
    st.markdown("### ❓ Per-Question Analysis")

    question_metrics = []
    for question in assignment.questions:
        q_analytics = analytics["questions"][question.id]
        q_submissions = [s for s in submissions if any(a.question_id == question.id for a in s.answers)]

        # Compute basic metrics
        answered = len(q_submissions)
        fully_correct = sum(1 for a in [next((a for a in s.answers if a.question_id == question.id), None) for s in q_submissions] if a and a.score == question.max_marks)
        avg_marks = sum(a.score for a in [next((a for a in s.answers if a.question_id == question.id), None) for s in q_submissions] if a) / answered if answered else 0
        awaiting_review = q_analytics["awaiting_review"]

        # Error tags
        tag_counter = q_analytics["error_tags"]
        top_tags = dict(sorted(tag_counter.items(), key=lambda x: x[1], reverse=True)[:3])

        question_metrics.append({
            "question": question,
            "answered": answered,
            "avg_marks": round(avg_marks, 2),
            "fully_correct": fully_correct,
            "fully_correct_pct": round(fully_correct / answered * 100, 1) if answered else 0,
            "awaiting_review": awaiting_review,
            "top_tags": top_tags,
            "max_marks": question.max_marks,
        })

    for qm in question_metrics:
        question = qm["question"]
        with st.expander(f"Question {question.number}: {question.given} (M={question.max_marks})",
                         expanded=False):

            # Question overview
            overview_cols = st.columns([2, 1])
            with overview_cols[0]:
                st.markdown(f"**Type:** `{question.type}`")
                st.markdown(f"**Variable:** `{question.variable}`")
                st.markdown(f"**Max Marks:** {question.max_marks}")
                st.markdown(f"**Answer Marks:** {question.answer_marks}")
                st.markdown(f"**Error Penalty:** {question.error_penalty}")

                # Milestones
                if question.milestones:
                    try:
                        milestones = json.loads(question.milestones)
                        st.markdown("**Milestones:**")
                        for ms in milestones:
                            st.caption(f"• {ms.get('expression', '?')} → {ms.get('marks', '?')} marks")
                    except:
                        pass

            with overview_cols[1]:
                # Key stats boxes
                st.markdown("**Quick Stats**")
                st.metric("Answered", qm["answered"] / total_students * 100 if total_students else 0, "%")
                st.metric("Fully Correct", f"{qm['fully_correct_pct']:.1f}%")
                st.metric("Awaiting Review", qm["awaiting_review"])

            # Detailed analytics
            detail_cols = st.columns([2, 1])

            with detail_cols[0]:
                # Average marks
                st.markdown("#### 📊 Average Marks Distribution")
                if qm["answered"] > 0:
                    # Simple distribution
                    score_counts = {}
                    for s in range(qm["max_marks"] + 1):
                        count = sum(1 for a in [next((a for a in subs.answers if a.question_id == question.id), None) for subs in [next((s for s in submissions if any(a.question_id == question.id for a in s.answers)), None)] if a and a.score == s]
                        if count > 0:
                            score_counts[s] = count
                    if score_counts:
                        tag_df = pd.DataFrame(list(score_counts.items()), columns=["Score", "Count"])
                        st.bar_chart(tag_df.set_index("Score"))
                else:
                    st.caption("No submissions yet")

                # First wrong steps
                if q_analytics["first_wrong_steps"]:
                    st.markdown("#### 🔍 Most Common First Wrong Step")
                    for step_text, count in q_analytics["first_wrong_steps"].most_common(3):
                        st.caption(f"🔸 {step_text} ({count} students)")

            with detail_cols[1]:
                # Student marks table
                st.markdown("#### 👥 Student Marks")
                marks_data = []
                for sub in submissions:
                    answer = next((a for a in sub.answers if a.question_id == question.id), None)
                    if answer:
                        marks_data.append({
                            "Roll": sub.roll_no,
                            "Score": f"{answer.score}/{question.max_marks}",
                            "Review": "⚠️" if answer.needs_review else "✓",
                        })
                if marks_data:
                    st.dataframe(pd.DataFrame(marks_data), use_container_width=True, hide_index=True)

                # Awaiting review count
                if qm["awaiting_review"] > 0:
                    st.warning(f"⚠️ {qm['awaiting_review']} items awaiting review")

            # Error tag distribution
            if q_analytics["error_tags"]:
                st.markdown("#### 🏷️ Error Tag Distribution")
                tag_df = pd.DataFrame(
                    list(q_analytics["error_tags"].items()),
                    columns=["Tag", "Count"]
                )
                st.bar_chart(tag_df.set_index("Tag"), use_container_width=True)

            # Overall class tags
    st.divider()
    st.markdown("### 🌟 Overall Error Tag Distribution")
    if analytics["all_error_tags"]:
        all_tags_df = pd.DataFrame(
            list(analytics["all_error_tags"].items()),
            columns=["Tag", "Count"]
        )
        st.bar_chart(all_tags_df.set_index("Tag"), use_container_width=True,
                     help="Count of each error tag across all questions and students")
    else:
        st.caption("No error tags recorded yet.")

    st.caption(f"*Analytics computed from {total_students} students × {total_questions} questions*")