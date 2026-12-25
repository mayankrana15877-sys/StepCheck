import streamlit as st
from core.db import get_session, init_db
from core.models import Assignment, Question
from sqlmodel import select
import json

st.set_page_config(page_title="Teacher Setup", page_icon="👩‍🏫")

st.title("👩‍🏫 Teacher Setup")

# Passcode check
passcode = st.text_input("Teacher Passcode", type="password", help="Enter the passcode to access teacher features")
if not passcode:
    st.stop()

from dotenv import load_dotenv
load_dotenv()
if passcode != os.getenv("TEACHER_PASSCODE", "changeme"):
    st.error("Invalid passcode")
    st.stop()

init_db()

with next(get_session()) as session:
    # Header
    st.subheader("StepCheck Teacher Dashboard")

    col_left, col_right = st.columns([2, 1])

    with col_left:
        # Create new assignment
        st.markdown("#### 📋 Create New Assignment")
        with st.form("new_assignment", clear_on_submit=True):
            title = st.text_input("Assignment Title", placeholder="e.g., Algebra Worksheet 1")
            submitted = st.form_submit_button("Create Assignment", type="primary")

        if submitted and title:
            assignment = Assignment(title=title)
            session.add(assignment)
            session.commit()
            session.refresh(assignment)
            st.success(f"Created assignment: **{title}** (ID: {assignment.id})")
            st.rerun()
        elif submitted:
            st.error("Assignment title is required")

        st.divider()

        # List assignments
        st.markdown("#### 📚 Existing Assignments")
        assignments = session.exec(select(Assignment)).all()

        if not assignments:
            st.info("No assignments yet. Create one above.")
        else:
            for a in assignments:
                with st.expander(f"{a.title} (ID: {a.id})", expanded=False):
                    st.caption(f"Created: {a.created_at.strftime('%Y-%m-%d')}")
                    st.caption(f"Questions: {len(a.questions)}")

                    # Add question form
                    with st.form(f"add_q_{a.id}"):
                        st.write("➕ Add Question")
                        q_number = st.text_input("Question Number", placeholder="1, 2a, etc.")
                        q_type = st.selectbox("Type", ["simplify", "solve", "expand"],
                                              help="simplify: simplify an expression, solve: solve an equation, expand: expand/factor")
                        q_given = st.text_input("Given Expression", placeholder="e.g., 2*(x+3) = 10")
                        q_variable = st.text_input("Variable", placeholder="x")
                        c1, c2 = st.columns(2)
                        with c1:
                            q_max_marks = st.number_input("Max Marks", min_value=1, value=4,
                                                         help="Maximum marks for this question")
                        with c2:
                            q_answer_marks = st.number_input("Answer Marks", min_value=0, value=1,
                                                            help="Marks awarded for correct final answer")
                        q_error_penalty = st.number_input("Error Penalty (P)", min_value=1, value=1,
                                                         help="Penalty per invalid step (default: 1)")

                        st.write("📌 Milestones (JSON)")
                        st.caption("Marks achieved at each milestone. Format: `[{\"expression\": \"x = 2\", \"marks\": 3}]`")
                        q_milestones = st.text_area(
                            "Milestones",
                            value='[{"expression": "x = 2", "marks": 3}]',
                            height=70,
                            help="Example: [{\"expression\": \"x = 2\", \"marks\": 3}]"
                        )

                        c_submit, c_cancel = st.columns([1, 1])
                        with c_submit:
                            add_q = st.form_submit_button("➕ Add Question", type="primary")
                        with c_cancel:
                            if st.form_submit_button("❌ Cancel"):
                                st.rerun()

                    if add_q:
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
                            st.success("✅ Question added successfully")
                            st.rerun()
                        except json.JSONDecodeError:
                            st.error("❌ Invalid JSON format for milestones. Check the format.")

                    # Show existing questions
                    st.divider()
                    if a.questions:
                        st.markdown("**Questions in this assignment:**")
                        for q in a.questions:
                            st.code(f"Q{q.number}: {q.given} (type: {q.type}, M={q.max_marks}, A={q.answer_marks}, P={q.error_penalty})")
                            cdel1, cdel2 = st.columns(2)
                            with cdel1:
                                if st.button(f"🗑️ Delete Q{q.number}", key=f"del_{q.id}", help="Delete this question"):
                                    session.delete(q)
                                    session.commit()
                                    st.rerun()
                            with cdel2:
                                if st.button(f"👁️ Review Q{q.number}", key=f"review_{q.id}", help="Go to review page for this question"):
                                    st.info(f"Question {q.number} selected for review")
                    else:
                        st.caption("No questions yet. Add a question above.")
    with col_right:
        st.markdown("#### ℹ️ About")
        st.markdown("""
        **StepCheck** helps teachers mark math solutions step-by-step.

        - **Transcription:** Claude Vision reads handwritten sheets
        - **Verification:** SymPy proves each step (not the LLM)
        - **Scoring:** Configurable M/A/P rules with error carried forward
        - **Class view:** Analytics on common mistakes
        - **Student view:** Explanations and doubt chat

        **Tips:**
        - Use `demo123` as passcode for testing
        - Supported types: `simplify`, `solve`, `expand`
        - Max 200 chars per step, exponents up to 20
        """)