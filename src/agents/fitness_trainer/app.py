"""Web page for the personal trainer. Keep this file next to trainer.py.

  bash src/agents/fitness_trainer/start.sh
"""
import hmac
import json
import os
import re
import time
from datetime import date
from html import escape
from urllib.parse import quote

import streamlit as st
from streamlit import config
from dotenv import load_dotenv

import trainer

load_dotenv()
DRAFT_FILE = trainer.HERE / f"training_draft_{trainer.load_settings()['program']}.json"  # today's ticks and check-in survive a phone lock
st.set_page_config(page_title="Ming's Trainer", page_icon=str(trainer.HERE / "ming_logo.png"), layout="centered")

LOOK = {"jump": "Jump", "bbb": "BBB", "wod": "CrossFit", "strong": "Strongman"}  # short names

# Ming's logo as a shape, so it can take the color of each theme.
LOGO = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="42 374 1170 577"><path d="M305 392Q305 374 323 '
        '374H472Q482 374 488 384L627 615 766 384Q772 374 782 374H931Q949 374 949 392V900H801V580L636 869Q627 882 '
        '618 869L453 580V900H305Z"/><rect x="262" y="883" width="235" height="68" rx="15"/><rect x="757" y="883" '
        'width="235" height="68" rx="15"/><rect x="240" y="647" width="70" height="52"/><rect x="944" y="647" '
        'width="70" height="52"/><rect x="141" y="478" width="104" height="393" rx="27"/><rect x="1009" y="478" '
        'width="104" height="393" rx="27"/><rect x="42" y="548" width="82" height="252" rx="27"/><rect x="1130" '
        'y="548" width="82" height="252" rx="27"/></svg>')

# Shown at the top of every BBB workout: (name, details)
BBB_WARMUP = [("Jump rope", "10 minutes"),
              ("Foam roller / abs roller", "5 minutes. Foam roll lats, groin, IT band, shoulders, back, lower back, and calves")]

# One theme per program. head = title block, main = buttons and big plates, alt = 35 lb plate.
THEMES = {
    "jump": dict(base="dark", bg="#000000", surface="#1C1C1C", text="#FFFFFF", muted="#CFCFCF", line="#4A4A4A",
                 border="#8A8A8A", head="#FFD100", on_head="#000000", track="#FFFFFF", fill="#000000", edge="#FFD100",
                 main="#FFD100", on_main="#000000", alt="#FFFFFF", on_alt="#000000", steel="#FFFFFF"),  # black, yellow, white
    "bbb": dict(base="light", bg="#FFFFFF", surface="#F4F4F4", text="#1A1A1A", muted="#555555", line="#D8D8D8",
                border="#8F8F8F", head="#B5122B", on_head="#FFFFFF", track="#7E0C1E", fill="#F2C14E", edge="#F2C14E",
                main="#B5122B", on_main="#FFFFFF", alt="#F2C14E", on_alt="#1A1A1A", steel="#C99A2E"),  # white, red, gold
    "wod": dict(base="dark", bg="#0B1F3F", surface="#17315C", text="#FFFFFF", muted="#C8D6EA", line="#35527F",
                border="#8AA3C8", head="#6CC8F5", on_head="#0B1F3F", track="#FFFFFF", fill="#0B1F3F", edge="#6CC8F5",
                main="#6CC8F5", on_main="#0B1F3F", alt="#FFFFFF", on_alt="#0B1F3F", steel="#FFFFFF"),  # navy, sky blue, white
    "strong": dict(base="light", bg="#E3E6E1", surface="#FFFFFF", text="#121A15", muted="#48534B", line="#B4BBB3",
                   border="#7F897F", head="#1D5C38", on_head="#FFFFFF", track="#12402A", fill="#FFFFFF", edge="#121A15",
                   main="#1D5C38", on_main="#FFFFFF", alt="#121A15", on_alt="#FFFFFF", steel="#7C857D"),  # granite, green, black
}
# Plates: (weight, style, height in px). Big plates are solid, small ones are outlined.
PLATES = {"lbs": (45, [(45, "solid", 46), (35, "alt", 40), (25, "ring", 34), (10, "line", 28), (5, "line", 24), (2.5, "line", 20)]),
          "kg": (20, [(25, "solid", 46), (20, "solid", 46), (15, "alt", 40), (10, "ring", 34), (5, "line", 28),
                      (2.5, "line", 24), (1.25, "line", 20)])}


def use_theme(name):
    """Color Streamlit's own widgets to match the program. Reruns once when the program changes."""
    theme = THEMES[name]
    wanted = {"theme.base": theme["base"], "theme.primaryColor": theme["main"], "theme.backgroundColor": theme["bg"],
              "theme.secondaryBackgroundColor": theme["surface"], "theme.textColor": theme["text"],
              "theme.borderColor": theme["border"]}
    if any(config.get_option(k) != v for k, v in wanted.items()):
        for key, value in wanted.items():
            config.set_option(key, value)
        st.rerun()
    colors = "".join(f"--{k.replace('_', '-')}: {v};" for k, v in theme.items() if k != "base")
    logo = f"--logo: url('data:image/svg+xml,{quote(LOGO)}');"
    st.html("<style>:root {" + colors + logo + "}" + CSS + "</style>")


CSS = """
.stApp {background: var(--bg)}
[data-stale="true"] {opacity: 1 !important; transition: none !important}  /* no fading between programs */
.stMainBlockContainer {max-width: 34rem;
    padding: 0 max(1rem, env(safe-area-inset-right)) calc(4rem + env(safe-area-inset-bottom)) max(1rem, env(safe-area-inset-left))}
.top h1, .set b {font-family: "Barlow Condensed", Barlow, sans-serif}
.top {background: var(--head); color: var(--on-head); border-bottom: 6px solid var(--edge); margin: 0 -1rem;
      padding: calc(1.2rem + env(safe-area-inset-top)) 1rem 1rem}
.top h1 {font-size: clamp(3rem, 17vw, 4.4rem); line-height: .9; font-weight: 700; margin: .1rem 0 .5rem; padding: 0;
         color: inherit; overflow-wrap: anywhere}
.top h1.mid {font-size: clamp(2.6rem, 14vw, 4.4rem)}
.top h1.long {font-size: clamp(2rem, 10.5vw, 2.8rem); line-height: 1}
.top p {margin: 0; font-size: 1rem; line-height: 1.4}
.track {height: 10px; background: var(--track); margin-top: .9rem}
.track div {height: 100%; background: var(--fill)}
.top .foot {display: flex; justify-content: space-between; align-items: center; margin-top: .5rem; font-weight: 600}
.logo {display: block; aspect-ratio: 1170 / 577; background: currentColor;
       -webkit-mask: var(--logo) center/contain no-repeat; mask: var(--logo) center/contain no-repeat}
.logo.small {width: 3.6rem}
.logo.big {width: min(15rem, 62vw); margin: .8rem 0 1.4rem}
h2.group {font-family: "Barlow Condensed", Barlow, sans-serif; font-size: 1.9rem; font-weight: 700; line-height: 1.1;
          margin: 0; padding: .3rem 0 0}
h2.group.next {margin-top: 2.5rem; padding-top: 1.1rem; border-top: 5px solid var(--main)}
.warm {list-style: none; margin: .5rem 0 1.4rem; padding: .2rem 0 .2rem 1rem; border-left: 6px solid var(--edge)}
.warm li {margin: 0; padding: .3rem 0; font-size: 1.05rem; line-height: 1.4}
.warm b {display: block; font-size: 1.2rem}
.how {font-size: 1.05rem; margin: 0 0 .15rem 1.55rem}
.note {font-size: .95rem; color: var(--muted); margin: 0 0 .15rem 1.55rem}
.set {display: grid; grid-template-columns: 5.4rem minmax(0, 1fr); align-items: center; margin-left: 1.55rem; min-height: 54px}
.set b {font-size: 2rem; line-height: 1; display: block}
.set span {font-size: .95rem; color: var(--muted)}
.bar {display: flex; align-items: center; height: 50px; overflow: hidden;
      background: linear-gradient(var(--steel), var(--steel)) center/100% 6px no-repeat}
.bar i {font-style: normal; font-size: .72rem; font-weight: 700; flex: 0 0 25px; margin-right: 2px; border-radius: 3px;
        display: flex; align-items: center; justify-content: center; box-sizing: border-box}
.bar .solid {background: var(--main); color: var(--on-main)}
.bar .alt {background: var(--alt); color: var(--on-alt)}
.bar .ring {background: var(--bg); color: var(--main); border: 2px solid var(--main)}
.bar .line {background: var(--bg); color: var(--text); border: 2px solid var(--text)}
.bar em {font-style: normal; font-size: .9rem; color: var(--muted); background: var(--bg); padding-right: .5rem}
.skip {margin: .2rem 0; font-size: 1.05rem; color: var(--muted)}
.skip s {font-weight: 600}
.wod {white-space: pre-line; font-size: 1.2rem; line-height: 1.5; background: var(--surface); padding: 1rem;
      border-left: 6px solid var(--main); margin: .2rem 0 .4rem; overflow-wrap: anywhere}
.log {border-top: 1px solid var(--line); padding: .6rem 0; overflow-wrap: anywhere}
.log b {font-size: 1.1rem}
.log p {margin: 0; color: var(--muted)}
[class*="st-key-ex-"] {border-top: 1px solid var(--line); padding: .5rem 0 .6rem; gap: .25rem}
[class*="st-key-ex-"] [data-testid="stCheckbox"] label {min-height: 44px; align-items: center}
[class*="st-key-ex-"] [data-testid="stCheckbox"] p {font-size: 1.3rem; font-weight: 600; line-height: 1.25}
[class*="st-key-ex-"]:has(input:checked) :is(.how, .note, .set) {display: none}
[class*="st-key-ex-"]:has(input:checked) [data-testid="stCheckbox"] p {color: var(--muted); text-decoration: line-through}
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p {color: var(--muted) !important; opacity: 1 !important; font-size: .95rem}
[data-testid="stButtonGroup"] button {min-height: 44px; padding-left: .3rem; padding-right: .3rem; min-width: 0}
.stTabs [role="tab"] {min-height: 44px}
.stTabs [role="tab"] p {font-size: 1.15rem; font-weight: 600}
[data-testid="stAlertContainer"] {background: var(--surface); border: 2px solid var(--main); color: var(--text)}
.stButton button, .stFormSubmitButton button, .stLinkButton a {min-height: 3rem; font-weight: 600}
button[kind="primaryFormSubmit"], button[kind="primaryFormSubmit"] p {color: var(--on-main)}
.stApp input, .stApp textarea {font-size: 16px}  /* smaller text makes iPhones zoom in */
@media (max-width: 350px) {
  .set {grid-template-columns: 4.6rem minmax(0, 1fr); margin-left: 0}
  .how, .note {margin-left: 0}
  [data-testid="stButtonGroup"] button p {font-size: .85rem}
}
@media (min-width: 800px) {  /* tablets, sideways phones, and computers: two columns */
  .stMainBlockContainer {max-width: 62rem}
  [class*="st-key-group-"] {display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0 2.5rem; align-items: start}
  .st-key-coach, .st-key-finish {max-width: 34rem}
}
"""
use_theme(trainer.load_settings()["program"])


def set_rows(weight):
    """Turn '80 lbs x 5, 90 lbs x 5' or '250 to 315 lbs' into (weight, label) rows."""
    pairs = re.findall(r"([\d.]+) \w+ x (\d+\+?)", weight)
    if pairs:
        many = re.search(r"(\d+) sets", weight)
        return [(float(w), f"{many[1]} sets of {n}" if many else f"{n} rep" + ("" if n == "1" else "s")) for w, n in pairs]
    numbers = [float(n) for n in re.findall(r"[\d.]+", weight)]
    return list(zip(numbers, ("start", "top set") if len(numbers) == 2 else ("",)))


def plates_html(weight, units):
    """Draw the plates for one side of the bar."""
    bar, plates = PLATES["kg" if str(units).lower().startswith("kg") else "lbs"]
    if weight < bar:
        return ""
    side, drawn, names = (weight - bar) / 2, "", []
    for size, style, height in plates:
        while side >= size - 1e-9:
            side -= size
            names.append(f"{size:g}")
            drawn += f'<i class="{style}" style="height:{height}px">{size:g}</i>'
    if not names:
        return '<div class="bar"><em>Empty bar</em></div>'
    return f'<div class="bar" role="img" aria-label="Each side: {", ".join(names)}">{drawn}</div>'


def header(title, lines, done=None, total=0, big_logo=False):
    track = "" if done is None else (f'<div class="track"><div style="width:{100 * done / max(total, 1):.0f}%"></div></div>'
                                     f'<div class="foot"><span>{done} of {total} done</span>'
                                     '<span class="logo small" role="img" aria-label="Ming logo"></span></div>')
    logo = '<span class="logo big" role="img" aria-label="Ming logo"></span>' if big_logo else ""
    size = ' class="long"' if len(title) > 16 else ' class="mid"' if len(title) > 13 else ""
    return (f'<div class="top">{logo}<h1{size}>{escape(title)}</h1>'
            + "".join(f"<p>{escape(x)}</p>" for x in lines) + track + "</div>")


def require_pin():
    """This computer needs no PIN. Any other device must enter TRAINER_PIN from .env."""
    host = (st.context.headers.get("Host") or "").rsplit(":", 1)[0]
    if host in ("localhost", "127.0.0.1") or st.session_state.get("unlocked"):
        return
    pin = os.getenv("TRAINER_PIN", "")
    if not pin:
        st.error("Phone access is off. Add TRAINER_PIN to your .env file, then restart the app.")
        st.stop()
    st.html(header("Ming's Trainer", ["Enter your PIN to open today's workout."], big_logo=True))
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


def ask_coach(draft, message, label=None):
    """Send one message to the coach and keep the reply in the draft."""
    try:
        with st.spinner("Your coach is thinking..."):
            text = trainer.ask(draft, message)
    except (Exception, SystemExit) as error:
        st.error(f"The coach isn't available, but your workout still works. {error}")
        return False
    if label:
        draft["messages"].append({"role": "user", "text": label})
    draft["messages"].append({"role": "assistant", "text": text})
    save_draft(draft)
    return True


require_pin()
if "saved" in st.session_state:
    st.success(st.session_state.pop("saved"))

# 0. Program switch. Each program keeps its own place, ticks, and check-in.
def save_choice(name):
    """Runs before the page is drawn, so a switch draws the page only once."""
    value, new = st.session_state[name], trainer.load_settings()
    if value is None:  # tapped the program that is already open
        return
    if name == "program":
        new["program"] = value
    elif name == "level":
        new["wod"]["level"] = value
    else:
        new["strong"]["source"] = value
    trainer.save_settings(new)


def skip_archive():
    new = trainer.load_settings()
    new["strong"]["archive_index"] += 1
    trainer.save_settings(new)


settings = trainer.load_settings()
choice, session, draft, problem = settings["program"], None, None, ""
ready = choice != "bbb" or trainer.bbb_ready(settings)
if ready:  # load the workout first, so the header is right the first time
    try:
        setup, session = trainer.next_session()
        draft = load_draft(session["week"], session["day"])
        if draft["checkin"]:
            setup, session = trainer.next_session(draft["checkin"]["pain"])
    except SystemExit as message:
        session, problem = None, str(message)
    except Exception as error:  # a surprise in a file or website must not blank the page
        session, problem = None, f"This workout couldn't be opened. Try another program. Details: {error}"


def page_header(done_count):
    if not session:
        return header(trainer.PROGRAMS[choice], [])
    active = sum(1 for x in session["exercises"] if not x.get("skip"))
    lines = [session["phase"]] + ([] if choice == "bbb" else [trainer.describe(setup)])
    return header(session["title"], lines, done_count, active)


def count_done():
    return sum(1 for i, x in enumerate(session["exercises"]) if i in draft["done"] and not x.get("skip"))


top = st.html(page_header(count_done() if session else 0))  # updated in place, so it never blinks
st.session_state["program"] = choice
st.segmented_control("Program", list(trainer.PROGRAMS), key="program", on_change=save_choice, args=("program",),
                     format_func=lambda k: LOOK[k], label_visibility="collapsed", width="stretch")

if choice == "bbb":
    bbb = settings["bbb"]
    with st.expander("BBB settings", expanded=not ready):
        with st.form("bbb", border=False):
            st.caption("Enter tested one-rep maxes from before Month 1. The app uses 90% as your training max "
                       "and adds the monthly increases for you.")
            maxes = {k: st.number_input(trainer.BBB_NAMES[k].capitalize() + " max", 0.0, 1500.0,
                                        float(bbb["maxes"].get(k, 0)), 5.0) for k, _, _ in trainer.BBB_LIFTS}
            options = list(trainer.BBB_ASSISTANCE)
            assistance = st.radio("5x10 weight in Months 1 / 2 / 3", options, index=options.index(bbb["assistance"]))
            if st.form_submit_button("Save settings", type="primary", width="stretch"):
                if min(maxes.values()) <= 0:
                    st.error("Enter all four maxes.")
                else:
                    settings["bbb"] = {"maxes": maxes, "assistance": assistance}
                    trainer.save_settings(settings)
                    st.rerun()
    if not ready:
        st.stop()

if choice == "wod":
    st.session_state["level"] = settings["wod"]["level"]
    st.radio("Level", trainer.WOD_LEVELS, horizontal=True, key="level", on_change=save_choice, args=("level",))

if choice == "strong":
    st.session_state["source"] = settings["strong"]["source"]
    st.radio("Workouts", list(trainer.STRONG_SOURCES), format_func=trainer.STRONG_SOURCES.get, key="source",
             on_change=save_choice, args=("source",))
    if settings["strong"]["source"] == "archive":
        st.button("Skip to the next archive workout", width="stretch", on_click=skip_archive)

if not session:
    st.info(problem)
    if choice in ("jump", "bbb") and ("logged" in problem or "finished" in problem):
        if st.button("Start this program again"):
            settings["runs"][choice] += 1
            trainer.save_settings(settings)
            st.rerun()
    st.stop()

if choice == "jump" and session["week"] in (5, 11) and session["day"] == 1:
    st.warning("You tested your maxes last week. Update the Setup tab in your workbook before you lift.")

workout_tab, coach_tab, finish_tab = st.tabs(["Workout", "Coach", "Finish"], width="stretch")

with workout_tab:
    # 1. Session
    if choice == "bbb":
        st.html('<h2 class="group">Warm up</h2><ul class="warm">'
                + "".join(f"<li><b>{escape(name)}</b>{escape(detail)}</li>" for name, detail in BBB_WARMUP) + "</ul>")
    elif not draft["checkin"]:
        st.caption("Not sure if you're ready today? Open Coach and check in first.")
    if choice != "jump" and draft["checkin"] and draft["checkin"]["pain"] >= trainer.PAIN_LIMIT:
        st.warning("You reported pain. Skip any movement that hurts, and do not push through it.")
    done, drew_plates = [], False
    numbered = list(enumerate(session["exercises"]))
    for g, title in enumerate(dict.fromkeys(x.get("group") for _, x in numbered)):
        if title:
            st.html(f'<h2 class="group{" next" if g else ""}">{escape(title)}</h2>')
        with st.container(key=f"group-{g}"):
            for i, x in (pair for pair in numbered if pair[1].get("group") == title):
                name = x["exercise"][0].upper() + x["exercise"][1:]
                with st.container(key=f"ex-{i}"):
                    if x.get("skip"):
                        st.html(f'<p class="skip"><s>{escape(name)}</s><br>Skip: {escape(x["skip"])}</p>')
                        continue
                    if st.checkbox(name, value=i in draft["done"],
                                   key=f"{choice}-{settings['runs'][choice]}-{session['week']}-{session['day']}-{i}"):
                        done.append(i)
                    if x["exercise"] == "Workout of the Day":
                        st.html(f'<div class="wod">{escape(x["sets"])}</div>')
                        if x["notes"]:
                            st.caption(x["notes"])
                        st.link_button("See the original post", session["source"], width="stretch")
                        continue
                    detail = f'<p class="how">{escape(x["sets"])}</p>' if x["sets"] else ""
                    detail += f'<p class="note">{escape(x["notes"])}</p>' if x["notes"] else ""
                    for weight, label in set_rows(x.get("weight", "")):
                        picture = plates_html(weight, setup["units"])
                        drew_plates = drew_plates or bool(picture)
                        detail += f'<div class="set"><div><b>{weight:g}</b><span>{label or setup["units"]}</span></div>{picture}</div>'
                    if detail:
                        st.html(detail)
    if drew_plates:
        bar = "20 kg" if str(setup["units"]).lower().startswith("kg") else "45 lb"
        st.caption(f"Weights are in {setup['units']} and include a {bar} bar. The plates shown go on each side.")
    if done != draft["done"]:
        draft["done"] = done
        save_draft(draft)
        top.html(page_header(len(done)))
    active = sum(1 for x in session["exercises"] if not x.get("skip"))

with coach_tab, st.container(key="coach"):
    # 2. Check-in
    with st.expander("Daily check-in", expanded=not draft["checkin"]):
        with st.form("checkin", border=False):
            old = draft["checkin"] or {}
            sleep = st.number_input("Hours of sleep", 0.0, 14.0, float(old.get("sleep_hours", 7)), 0.5)
            soreness = st.slider("Soreness", 0, 10, int(old.get("soreness", 0)))
            pain = st.slider("Joint or tendon pain", 0, 10, int(old.get("pain", 0)))
            mma = st.text_input("MMA yesterday, today, or tomorrow?", old.get("mma", ""))
            if st.form_submit_button("Get today's overview", type="primary", width="stretch"):
                draft["checkin"] = {"sleep_hours": sleep, "soreness": soreness, "pain": pain, "mma": mma or "none"}
                draft["messages"], draft["chat_id"], draft["history"] = [], None, []
                save_draft(draft)
                setup, session = trainer.next_session(pain)
                data = {"date": draft["date"], "setup": setup, "session": session,
                        "checkin": draft["checkin"], "recent_logs": trainer.load_log()[-5:]}
                if ask_coach(draft, "Give me today's overview.\n" + json.dumps(data)):
                    st.rerun()

    # 3. Coach
    for m in draft["messages"]:
        with st.chat_message(m["role"], avatar=":material/sports_mma:" if m["role"] == "assistant" else ":material/person:"):
            st.markdown(m["text"])
    if draft["messages"]:
        with st.form("question", clear_on_submit=True, border=False):
            question = st.text_input("Ask your coach")
            if st.form_submit_button("Send", width="stretch") and question.strip():
                if ask_coach(draft, question.strip(), label=question.strip()):
                    st.rerun()

with finish_tab, st.container(key="finish"):
    # 4. Log
    with st.form("log", border=False):
        effort = st.slider("Effort", 1, 10, 7)
        pain_after = st.slider("Pain after training", 0, 10, 0)
        has_press = any("+" in x.get("weight", "") for x in session["exercises"])
        reps = st.number_input("Reps on your last press set", 0, 30, 0) if has_press else None
        notes = st.text_area("Notes")
        if st.form_submit_button("Save workout", type="primary", width="stretch"):
            extra = {"press_last_set_reps": reps} if has_press else {}
            trainer.add_log(session, effort=effort, pain=pain_after, completed=f"{len(done)}/{active}",
                            notes=notes.strip(), **extra)
            DRAFT_FILE.unlink(missing_ok=True)
            st.session_state["saved"] = f"Saved {session['title']}."
            st.rerun()

    # 5. History
    log = trainer.program_log(settings)
    if log:
        with st.expander(f"History ({len(log)})"):
            for e in reversed(log[-20:]):
                name = e.get("title") or f"Week {e['week']}, Day {e['day']}"
                when = date.fromisoformat(e["date"]).strftime("%b %d")
                st.html(f'<div class="log"><b>{escape(name)}</b><p>{when}, effort {e["effort"]:g}, pain {e["pain"]:g}</p>'
                        + (f'<p>{escape(e["notes"])}</p>' if e.get("notes") else "") + "</div>")
            if st.button("Undo last saved workout"):
                everything = trainer.load_log()
                everything.remove(log[-1])
                trainer.LOG_FILE.write_text(json.dumps(everything, indent=2))
                if log[-1]["week"] == -1:
                    settings["strong"]["archive_index"] = log[-1]["day"]
                    trainer.save_settings(settings)
                st.rerun()
