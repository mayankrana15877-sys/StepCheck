import streamlit as st
from core.db import get_session, init_db
from core.models import Assignment, Question
from core.llm import render_mode_banner
import json

st.set_page_config(page_title="Teacher Setup", page_icon="👩\u200d‍🏫")

# Show mode banner
render_mode_banner()

st.title("👩‍🏫 Teacher Setup")

# Passcode check
passcode = st.text_input("Teacher Passcode", type="password")
if not passcode:
    st.stop()

import os
from dotenv import load_dotenv
load_dotenv()
if passcode != os.getenv("TEACHER_PASSCODE", "changeme"):
    st.error("Invalid passcode")
    st.stop()

init_db()

with next(get_session()) as session:
    # Create new assignment
    st.subheader("Create Assignment")
    title = st.text_input("Assignment Title", placeholder="e.g., Algebra Worksheet 1")
    if st.button("Create Assignment"):
        if title:
            assignment = Assignment(title=title)
            session.add(assignment)
            session.commit()
            session.refresh(assignment)
            st.success(f"Created assignment: {title} (ID: {assignment.id})")
        else:
            st.error("Title is required")

    st.divider()

    # List assignments
    st.subheader("Existing Assignments")
    from sqlmodel import select
    assignments = session.exec(select(Assignment)).all()
    for a in assignments:
        with st.expander(f"{a.title} (ID: {a.id})"):
            st.write(f"Created: {a.created_at}")
            st.write(f"Questions: {len(a.questions)}")

            # Add question form
            with st.form(f"add_q_{a.id}"):
                st.write("Add Question")
                q_number = st.text_input("Question Number", placeholder="1, 2a, etc.")
                q_type = st.selectbox("Type", ["simplify", "solve"])
                q_given = st.text_input("Given Expression", placeholder="e.g., 2*(x+3) = 10")
                q_variable = st.text_input("Variable", placeholder="x")
                q_max_marks = st.number_input("Max Marks", min_value=1, value=4)
                q_answer_marks = st.number_input("Answer Marks", min_value=0, value=1)
                q_error_penalty = st.number_input("Error Penalty", min_value=1, value=1)

                st.write("Milestones (JSON array of {expression, marks})")
                q_milestones = st.text_area(
                    "Milestones",
                    value='[{"expression": "x = 2", "marks": 3}]',
                    height=80
                )

                if st.form_submit_button("Add Question"):
                    try:
                        milestones = json.loads(q_milestones)
                        question = Question(
                            assignment_id=a.id,
                            number=q_number,
                            type=q_type,
                            given=q_given,
                            variable=q_variable,
                            max_marks=q_max_marks,
                            answer_marks=q_answer_marks,
                            error_penalty=q_error_penalty,
                            milestones=json.dumps(milestones)
                        )
                        session.add(question)
                        session.commit()
                        st.success("Question added")
                        st.rerun()
                    except json.JSONDecodeError:
                        st.error("Invalid JSON for milestones")

            # Show questions
            for q in a.questions:
                st.code(f"Q{q.number}: {q.given} (type: {q.type}, M={q.max_marks}, A={q.answer_marks}, P={q.error_penalty})")
                if st.button(f"Delete Q{q.number}", key=f"del_{q.id}"):
                    session.delete(q)
                    session.commit()
                    st.rerun()

            if st.button(f"Delete Assignment {a.id}", key=f"del_a_{a.id}"):
                session.delete(a)
                session.commit()
                st.rerun()