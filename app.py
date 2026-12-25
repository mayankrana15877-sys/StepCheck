import streamlit as st

from core.llm import render_mode_banner

st.set_page_config(
    page_title="StepCheck",
    page_icon="📐",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Show mode banner at the top
render_mode_banner()

st.title("StepCheck")
st.caption("Step-by-step math marking for teachers and students")

st.markdown("""
Welcome to **StepCheck**. Choose a mode:

- **Teacher** — Create assignments, upload answer sheets, review and release marks
- **Student** — View your marked work and ask doubts (requires a private link)
""")

col1, col2 = st.columns(2)

with col1:
    if st.button("👩‍🏫 Teacher Mode", use_container_width=True, type="primary"):
        st.switch_page("pages/1_Teacher_Setup.py")

with col2:
    if st.button("🎓 Student View", use_container_width=True):
        st.switch_page("pages/5_Student_View.py")

st.divider()

# Demo mode button
if st.button("🎮 Load Demo Class", use_container_width=True):
    st.switch_page("pages/6_Demo.py")

st.markdown("""
---
*Built for ForgeHacks 2026 (AI + Education track)*
""")