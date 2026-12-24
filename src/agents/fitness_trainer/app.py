"""Web page for the personal trainer. Keep this file next to trainer.py.

  streamlit run src/agents/fitness_trainer/app.py
"""
import hmac
import json
import os
import time
from datetime import date

import streamlit as st
from dotenv import load_dotenv

import trainer

load_dotenv()
DRAFT_FILE = trainer.HERE / "training_draft.json"  # today's ticks and check-in survive a phone lock
st.set_page_config(page_title="My Trainer", page_icon="💪", layout="centered")


def require_pin():
    """This computer needs no PIN. Any other device must enter TRAINER_PIN from .env."""
    host = (st.context.headers.get("Host") or "").rsplit(":", 1)[0]
    if host in ("localhost", "127.0.0.1") or st.session_state.get("unlocked"):
        return
    pin = os.getenv("TRAINER_PIN", "")
    if not pin:
        st.error("Phone access is off. Add TRAINER_PIN to your .env file, then restart the app.")
        st.stop()
    with st.form("pin"):
        typed = st.text_input("PIN", type="password")
        if st.form_submit_button("Unlock", width="stretch"):
            if hmac.compare_digest(typed.encode(), pin.encode()):
                st.session_state["unlocked"] = True
                st.rerun()
            time.sleep(2)
            st.error("Wrong PIN.")
    st.stop()


def load_draft(week, day):
    if DRAFT_FILE.exists():
        draft = json.loads(DRAFT_FILE.read_text())
        if (draft["week"], draft["day"]) == (week, day) and draft["date"] == date.today().isoformat():
            return draft
    return {"date": date.today().isoformat(), "week": week, "day": day,
            "done": [], "checkin": None, "chat_id": None, "messages": []}


def save_draft(draft):
    DRAFT_FILE.write_text(json.dumps(draft, indent=2))


@st.cache_resource
def agent_client():
    return trainer.foundry().get_openai_client()


def ask_coach(draft, message, label=None):
    """Send one message to the Foundry agent and keep the reply in the draft."""
    try:
        with st.spinner("Your coach is thinking..."):
            client = agent_client()
            if not draft["chat_id"]:
                draft["chat_id"] = client.conversations.create().id
            reply = client.responses.create(
                conversation=draft["chat_id"], input=message,
                extra_body={"agent_reference": {"name": trainer.AGENT_NAME, "type": "agent_reference"}})
    except (Exception, SystemExit) as error:
        st.error(f"The coach isn't available, but your session below still works. Details: {error}")
        return False
    if label:
        draft["messages"].append({"role": "user", "text": label})
    draft["messages"].append({"role": "assistant", "text": reply.output_text})
    save_draft(draft)
    return True


require_pin()
if "saved" in st.session_state:
    st.success(st.session_state.pop("saved"))

try:
    setup, session = trainer.next_session()
    draft = load_draft(session["week"], session["day"])
    if draft["checkin"]:
        setup, session = trainer.next_session(draft["checkin"]["pain"])
except SystemExit as message:
    st.info(str(message))
    st.stop()

st.title(f"Week {session['week']}, Day {session['day']}")
units = setup["units"]
st.caption(f"{session['phase']} · Squat max {setup['squat']} · Press max {setup['press']} · "
           f"Body weight {setup['body_weight']} {units}")
if session["week"] in (5, 11) and session["day"] == 1:
    st.warning("You tested your maxes last week. Update the Setup tab in your workbook before you lift.")

# 1. Check-in
with st.expander("Daily check-in", expanded=not draft["checkin"]):
    with st.form("checkin"):
        old = draft["checkin"] or {}
        sleep = st.number_input("Hours of sleep", 0.0, 14.0, float(old.get("sleep_hours", 7)), 0.5)
        soreness = st.slider("Soreness", 0, 10, int(old.get("soreness", 0)))
        pain = st.slider("Joint or tendon pain", 0, 10, int(old.get("pain", 0)))
        mma = st.text_input("MMA yesterday, today, or tomorrow?", old.get("mma", ""))
        if st.form_submit_button("Get today's overview", type="primary", width="stretch"):
            draft["checkin"] = {"sleep_hours": sleep, "soreness": soreness, "pain": pain, "mma": mma or "none"}
            draft["messages"], draft["chat_id"] = [], None
            save_draft(draft)
            setup, session = trainer.next_session(pain)
            data = {"date": draft["date"], "setup": setup, "session": session,
                    "checkin": draft["checkin"], "recent_logs": trainer.load_log()[-5:]}
            if ask_coach(draft, "Give me today's overview.\n" + json.dumps(data)):
                st.rerun()

# 2. Coach
for m in draft["messages"]:
    with st.chat_message(m["role"]):
        st.markdown(m["text"])
if draft["messages"]:
    with st.form("question", clear_on_submit=True):
        question = st.text_input("Ask your coach")
        if st.form_submit_button("Send", width="stretch") and question.strip():
            if ask_coach(draft, question.strip(), label=question.strip()):
                st.rerun()

# 3. Session
st.subheader("Today's session")
done = []
for i, x in enumerate(session["exercises"]):
    if x.get("skip"):
        st.markdown(f"🚫 ~~{x['exercise']}~~  \n:red[{x['skip']}]")
        continue
    detail = " · ".join(p for p in (x["sets"], x["notes"]) if p)
    label = f"**{x['exercise']}**" + (f"  \n:blue[**{x['weight']}**]" if x.get("weight") else "")
    if st.checkbox(label, value=i in draft["done"], key=f"{session['week']}-{session['day']}-{i}"):
        done.append(i)
    if detail:
        st.caption(detail)
if done != draft["done"]:
    draft["done"] = done
    save_draft(draft)
active = sum(1 for x in session["exercises"] if not x.get("skip"))
st.progress(len(done) / active if active else 0.0, f"{len(done)} of {active} done")

# 4. Log
st.subheader("Finish and save")
with st.form("log"):
    effort = st.slider("Effort", 1, 10, 7)
    pain_after = st.slider("Pain after training", 0, 10, 0)
    has_press = any(x["sets"].startswith("5/3/1") for x in session["exercises"])
    reps = st.number_input("Reps on your last press set", 0, 30, 0) if has_press else None
    notes = st.text_area("Notes")
    if st.form_submit_button("Save workout", type="primary", width="stretch"):
        entry = {"date": date.today().isoformat(), "week": session["week"], "day": session["day"],
                 "effort": effort, "pain": pain_after, "completed": f"{len(done)}/{active}", "notes": notes.strip()}
        if has_press:
            entry["press_last_set_reps"] = reps
        trainer.LOG_FILE.write_text(json.dumps(trainer.load_log() + [entry], indent=2))
        DRAFT_FILE.unlink(missing_ok=True)
        st.session_state["saved"] = f"Saved Week {session['week']}, Day {session['day']}. Your next session is below."
        st.rerun()

# 5. History
log = trainer.load_log()
if log:
    with st.expander(f"History ({len(log)})"):
        for e in reversed(log[-20:]):
            st.markdown(f"**{e['date']}** · Week {e['week']}, Day {e['day']} · effort {e['effort']:g} · "
                        f"pain {e['pain']:g}" + (f"  \n{e['notes']}" if e.get("notes") else ""))
        if st.button("Undo last saved workout"):
            trainer.LOG_FILE.write_text(json.dumps(log[:-1], indent=2))
            st.rerun()
