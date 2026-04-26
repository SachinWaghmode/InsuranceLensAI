import streamlit as st

from backend.db import SessionLocal, update_task_status
from backend.utils import estimate_action_benefit, render_benefit_donut, render_page, require_current_business, run_and_persist_scoring


render_page(
    "Fix-It Plan",
    "Turn blockers into a practical checklist. Each task persists locally, so the profile keeps its progress across restarts.",
)

profile = require_current_business()
if profile is None:
    st.stop()

scoring = run_and_persist_scoring(profile["business"]["id"])
profile = scoring["profile"]
tasks = profile["tasks"]

if not tasks:
    st.info("No tasks yet. Complete more intake details and refresh the dashboard.")
    st.stop()

done_count = sum(1 for task in tasks if task["status"] == "done")
st.progress(done_count / len(tasks))
st.caption(f"{done_count} of {len(tasks)} tasks completed")
st.caption("Premium examples below use a sample $1,000 annual premium. Actual quotes vary.")

fix_plan_lookup = {item["action"]: item for item in scoring["fix_plan"]}

for task in tasks:
    fix_details = fix_plan_lookup.get(task["title"], {})
    benefit = estimate_action_benefit(fix_details or {"action": task["title"], "expected_impact": "Medium"}, scoring["overall_score"])
    checked = task["status"] == "done"
    st.markdown('<div class="aii-card" style="margin-bottom:0.8rem;">', unsafe_allow_html=True)
    toggle_col, info_col = st.columns([1.2, 2.2])
    with toggle_col:
        new_value = st.checkbox(
            task["title"],
            value=checked,
            key=f"task_checkbox_{task['id']}",
        )
        st.caption(
            f"Category: {task['category'].replace('_', ' ').title()} · Impact: {fix_details.get('expected_impact', 'n/a')} · Effort: {fix_details.get('effort', 'n/a')}"
        )
    with info_col:
        st.markdown(
            f"""
            <div class="aii-benefit-row" style="margin-top:0;">
                {render_benefit_donut(benefit)}
                <div>
                    <div class="aii-driver-value">+{benefit['score_gain']} pts</div>
                    <p class="aii-muted">Estimated readiness score: {scoring['overall_score']} to {benefit['new_score']}</p>
                    <p class="aii-muted">Premium example: ${benefit['premium_before']:,} to ${benefit['premium_after']:,} (-{benefit['savings_pct']}%)</p>
                    <p class="aii-benefit-note">Estimated savings: ${benefit['savings_amount']:,} per year</p>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    st.markdown("</div>", unsafe_allow_html=True)
    if new_value != checked:
        with SessionLocal() as session:
            update_task_status(session, task["id"], "done" if new_value else "open")
            session.commit()
        st.toast("Task status updated.")
        st.rerun()

if done_count == len(tasks):
    st.success("All current fix-it tasks are marked done.")
