import streamlit as st
from core.db import get_session, init_db
from core.models import Assignment, Question, Submission, Answer, Step
from core.extract import process_submission
from core.llm import render_mode_banner
import json
import os
from datetime import datetime
import secrets
from pathlib import Path

st.set_page_config(page_title="Upload & Review", page_icon="📤", layout="wide")

# Show mode banner
render_mode_banner()

st.title("📤 Upload & Review")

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

    # Upload section
    st.subheader("Upload Answer Sheet")
    col1, col2 = st.columns([2, 1])

    with col1:
        roll_no = st.text_input("Roll Number", placeholder="e.g., 2026001")
        uploaded_file = st.file_uploader("Answer Sheet Image", type=["jpg", "jpeg", "png"])

    with col2:
        st.write("")  # spacing
        st.write("")
        if st.button("Upload & Process", type="primary", use_container_width=True):
            if not roll_no:
                st.error("Roll number is required")
            elif not uploaded_file:
                st.error("Please upload an image")
            else:
                # Save image
                upload_dir = Path(os.getenv("UPLOAD_DIR", "uploads"))
                upload_dir.mkdir(exist_ok=True)

                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                safe_roll = roll_no.replace("/", "_").replace("\\", "_")
                filename = f"{safe_roll}_{timestamp}_{uploaded_file.name}"
                filepath = upload_dir / filename

                with open(filepath, "wb") as f:
                    f.write(uploaded_file.getbuffer())

                # Create submission
                student_token = secrets.token_urlsafe(16)
                submission = Submission(
                    assignment_id=assignment_id,
                    roll_no=roll_no,
                    student_token=student_token,
                    status="transcribing",
                    image_paths=json.dumps([str(filepath)]),
                )
                session.add(submission)
                session.commit()
                session.refresh(submission)

                # Process submission (uses core.extract pipeline with mock mode)
                result = process_submission(submission.id)
                if result.get("success"):
                    st.success(f"Uploaded and processed! Student token: {student_token}")
                else:
                    st.error(f"Processing failed: {result.get('error', 'Unknown error')}")
                st.rerun()

    st.divider()

    # Submissions list
    st.subheader("Submissions for this Assignment")
    submissions = session.exec(select(Submission).where(Submission.assignment_id == assignment_id)).all()

    for sub in submissions:
        with st.expander(f"Roll: {sub.roll_no} | Status: {sub.status} | Token: {sub.student_token[:8]}..."):
            col1, col2, col3 = st.columns([2, 1, 1])

            with col1:
                st.write(f"Created: {sub.created_at}")
                if sub.error_message:
                    st.error(f"Error: {sub.error_message}")

            with col2:
                if sub.status == "checked":
                    if st.button("Review", key=f"review_{sub.id}"):
                        st.session_state["review_submission_id"] = sub.id
                        st.switch_page("pages/3_Review.py")

            with col3:
                if sub.status == "released":
                    st.success("Released")
                elif sub.status == "checked":
                    if st.button("Release", key=f"release_{sub.id}"):
                        from core.extract import release_results
                        result = release_results(sub.id)
                        if result.get("success"):
                            st.success("Results released!")
                        else:
                            st.error(f"Failed: {result.get('error', 'Unknown error')}")
                        st.rerun()


if __name__ == "__main__":
    pass