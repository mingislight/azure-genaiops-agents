"""Personal trainer agent: PhD Program workbook + 5/3/1 overhead press.

  python trainer.py today     show the next session (no Azure needed)
  python trainer.py log       record the session you just finished (no Azure needed)
  python trainer.py publish   create or update the agent in Microsoft Foundry
  python trainer.py coach     daily check-in, overview, and follow-up questions

Code picks the session and does the math. The model only explains and coaches.
"""
import json
import math
import os
import sys
from datetime import date
from pathlib import Path

import openpyxl

HERE = Path(__file__).resolve().parent
LOG_FILE = HERE / "training_log.json"
AGENT_NAME = "fitness-trainer"
PAIN_LIMIT = 4  # at this pain score or higher, impact work is marked SKIP

# (percent of training max, reps). "+" = extra clean reps, stop 1 or 2 short of failure.
WAVES = {
    "5s week": [(0.65, "5"), (0.75, "5"), (0.85, "5+")],
    "3s week": [(0.70, "3"), (0.80, "3"), (0.90, "3+")],
    "1s week": [(0.75, "5"), (0.85, "3"), (0.95, "1+")],
    "light week": [(0.40, "5"), (0.50, "5"), (0.60, "5")],
}
# Weeks 4, 10 and 16 are not listed, so they keep the workbook's own max test.
PRESS_WEEKS = {
    1: "5s week", 2: "3s week", 3: "1s week",
    5: "5s week", 6: "3s week", 7: "1s week", 8: "5s week", 9: "3s week",
    11: "5s week", 12: "3s week", 13: "light week", 14: "3s week", 15: "1s week",
}
IMPACT_WORDS = ("jump", "hop", "sprint", "running", "jog", "landing")

INSTRUCTIONS = """You are Ming's strength, jump, and MMA conditioning coach.
Each day you get JSON with today's session, a check-in, and recent logs.

Rules:
1. The program is already decided. Never change or invent an exercise, set, rep, or weight.
   Only repeat numbers that are in the JSON. If a number is missing, say so.
2. You may suggest less work when recovery is poor. Never suggest more work.
3. If an exercise is marked skip, do not tell Ming to do it.
4. If pain is reported, do not diagnose. For sharp, worsening, or lasting pain,
   say to stop and see a doctor or physical therapist.
5. For chest pain, fainting, or a head injury from MMA, say to stop training and get
   medical care now.
6. Do not give weight-cut or calorie plans.

Daily overview format, under 200 words:
- Focus: one sentence on the goal of today's session.
- Readiness: go, go lighter, or rest, with the reason from the check-in.
- Key cues: up to 3, for the most important exercises.
- MMA: how to space hard sparring from today's work.
- Watch: one thing to track today.

Use short, plain, direct sentences. Be warm and honest. No empty praise."""


def round_to(value, step):
    """Round half up, the same way the workbook does."""
    return int(math.floor(value / step + 0.5) * step) if float(step).is_integer() \
        else math.floor(value / step + 0.5) * step


def load_book():
    path = os.getenv("TRAINER_WORKBOOK")
    files = [Path(path)] if path else [f for f in HERE.glob("*.xlsx") if not f.name.startswith("~$")]
    if len(files) != 1 or not files[0].exists():
        sys.exit(f"Put exactly one .xlsx workbook in {HERE}")
    return openpyxl.load_workbook(files[0], data_only=True)


def load_setup(book):
    ws = book["Setup"]
    setup = {"squat": ws["B4"].value, "units": ws["B5"].value, "step": ws["B6"].value,
             "body_weight": ws["B10"].value, "press": ws["B13"].value}
    for key in ("squat", "step", "body_weight", "press"):
        if not isinstance(setup[key], (int, float)) or setup[key] <= 0:
            sys.exit(f"Setup tab: '{key}' must be a number above 0.")
    return setup


def load_log():
    return json.loads(LOG_FILE.read_text()) if LOG_FILE.exists() else []


def read_sessions(book):
    """Return every (week, day, rows) in program order."""
    sessions = []
    for week in range(1, 17):
        ws, rows = book[f"Week {week}"], None
        for r in ws.iter_rows(min_row=6, max_col=8, values_only=True):
            if str(r[0] or "").startswith("Day "):
                rows = []
                sessions.append((week, int(r[0].split()[1]), rows))
            if r[1] and rows is not None:
                rows.append(r)
    return sessions


def build_session(book, setup, week, day, rows, pain=0):
    step, units, items = setup["step"], setup["units"], []
    for _, name, sets, low, high, _, _, details in rows:
        item = {"exercise": name, "sets": sets or "", "notes": details or ""}
        if name in ("overhead press", "overhead pause press") and week in PRESS_WEEKS:
            tm = round_to(setup["press"] * 0.9, step)
            wave = PRESS_WEEKS[week]
            item["sets"] = "5/3/1 " + wave
            item["weight"] = ", ".join(f"{round_to(tm * p, step)} {units} x {n}" for p, n in WAVES[wave])
            item["notes"] = f"training max {tm} {units}"
        elif isinstance(low, (int, float)):
            top = setup["press"] if "overhead" in name else setup["squat"]
            weights = [str(round_to(top * p, step)) for p in (low, high) if isinstance(p, (int, float))]
            item["weight"] = " to ".join(weights) + f" {units}"
        if pain >= PAIN_LIMIT and any(w in name for w in IMPACT_WORDS):
            item["skip"] = f"pain {pain}/10, no impact work today"
        items.append(item)
    return {"week": week, "day": day, "phase": book[f"Week {week}"]["A2"].value, "exercises": items}


def next_session(pain=0):
    book = load_book()
    setup, done = load_setup(book), {(e["week"], e["day"]) for e in load_log()}
    for week, day, rows in read_sessions(book):
        if (week, day) not in done:
            return setup, build_session(book, setup, week, day, rows, pain)
    sys.exit("All 16 weeks are logged. Read 'Decision Time after Week 16' in the workbook.")


def show(setup, session):
    print(f"\nWeek {session['week']}, Day {session['day']}: {session['phase']}")
    print(f"Squat max {setup['squat']}, press max {setup['press']}, "
          f"body weight {setup['body_weight']} {setup['units']}\n")
    for i, x in enumerate(session["exercises"], 1):
        if x.get("skip"):
            print(f"{i:>2}. SKIP {x['exercise']}: {x['skip']}")
            continue
        parts = [p for p in (x["sets"], x.get("weight"), x["notes"]) if p]
        print(f"{i:>2}. {x['exercise']}" + (": " + " | ".join(parts) if parts else ""))
    print()


def ask_number(text, low, high):
    while True:
        try:
            value = float(input(f"{text} ({low} to {high}): "))
            if low <= value <= high:
                return value
        except ValueError:
            pass
        print("Please enter a number in that range.")


def log_session():
    setup, session = next_session()
    print(f"Logging Week {session['week']}, Day {session['day']}")
    if input("Did you finish this session? (y/n): ").strip().lower() != "y":
        return print("Nothing logged.")
    entry = {"date": date.today().isoformat(), "week": session["week"], "day": session["day"],
             "effort": ask_number("Effort", 1, 10), "pain": ask_number("Pain", 0, 10)}
    if any(x["sets"].startswith("5/3/1") for x in session["exercises"]):
        entry["press_last_set_reps"] = ask_number("Reps on your last press set", 0, 30)
    entry["notes"] = input("Notes: ").strip()
    LOG_FILE.write_text(json.dumps(load_log() + [entry], indent=2))
    print("Logged.")


def foundry():
    from azure.ai.projects import AIProjectClient
    from azure.identity import DefaultAzureCredential
    from dotenv import load_dotenv
    load_dotenv()
    if not os.getenv("AZURE_AI_PROJECT_ENDPOINT"):
        sys.exit("AZURE_AI_PROJECT_ENDPOINT is missing. Finish 'azd up', then save your .env file.")
    return AIProjectClient(endpoint=os.environ["AZURE_AI_PROJECT_ENDPOINT"], credential=DefaultAzureCredential())


def publish():
    from azure.ai.projects.models import PromptAgentDefinition
    client = foundry()
    agent = client.agents.create_version(
        agent_name=AGENT_NAME,
        definition=PromptAgentDefinition(model=os.getenv("MODEL_NAME", "gpt-4.1-mini"), instructions=INSTRUCTIONS),
    )
    print(f"Published {agent.name}, version {agent.version}")


def coach():
    checkin = {"sleep_hours": ask_number("Hours of sleep", 0, 14), "soreness": ask_number("Soreness", 0, 10),
               "pain": ask_number("Joint or tendon pain", 0, 10),
               "mma": input("MMA yesterday, today, or tomorrow? ").strip() or "none"}
    setup, session = next_session(checkin["pain"])
    show(setup, session)
    client = foundry().get_openai_client()
    chat = client.conversations.create()
    message = "Give me today's overview.\n" + json.dumps(
        {"date": date.today().isoformat(), "setup": setup, "session": session,
         "checkin": checkin, "recent_logs": load_log()[-5:]})
    while message:
        reply = client.responses.create(
            conversation=chat.id, input=message,
            extra_body={"agent_reference": {"name": AGENT_NAME, "type": "agent_reference"}})
        print(f"\nCoach: {reply.output_text}\n")
        message = input("You (press Enter to finish): ").strip()


if __name__ == "__main__":
    commands = {"today": lambda: show(*next_session()), "log": log_session, "publish": publish, "coach": coach}
    if len(sys.argv) != 2 or sys.argv[1] not in commands:
        sys.exit(__doc__)
    commands[sys.argv[1]]()
