import streamlit as st

st.set_page_config(
    page_title="StepCheck",
    page_icon="📐",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.title("StepCheck")
st.caption("Step-by-step math marking for teachers and students")

st.markdown("### Welcome to **StepCheck** — automated step-by-step math marking")

st.markdown("""
**Core principle:** The language model reads and explains. **SymPy decides whether a step is correct**, and the teacher has the final sign-off.

**What you can do:**
- **Teacher mode** — Create assignments with questions and marking schemes, upload handwritten answer sheets, review transcriptions, override marks, and release results
- **Student mode** — View your marked work with step-by-step explanations, counterexamples, and ask doubts on confusing steps
- **Demo mode** — Load a sample class with test data to try the app without uploading anything
""")

col1, col2, col3 = st.columns([1, 1, 1])

with col1:
    st.markdown("### 👩‍🏫 Teacher")
    st.markdown("Create assignments, upload sheets, review and release marks")
    if st.button("Enter Teacher Mode", type="primary", use_container_width=True):
        st.switch_page("pages/1_Teacher_Setup.py")

with col2:
    st.markdown("### 🎓 Student")
    st.markdown("View marked work and ask doubts on confusing steps")
    if st.button("Enter Student View", use_container_width=True):
        st.switch_page("pages/4_Student_View.py")

with col3:
    st.markdown("### 🎮 Demo")
    st.markdown("Try StepCheck with sample data")
    if st.button("Load Demo Class", use_container_width=True):
        st.switch_page("pages/6_Demo.py")

st.divider()

st.markdown(""")
*Built for [ForgeHacks 2026](https://forgehacks-december-2026.devpost.com/), AI + Education track*
*Deadline: 27 December 2026, 6:00 PM IST*
""")