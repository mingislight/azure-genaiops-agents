"""Personal trainer agent with four programs: jump training, 5/3/1 BBB, CrossFit WOD, and Strongman WOD.

  python trainer.py jump      switch to jump training (your PhD Program workbook)
  python trainer.py bbb       switch to the 5/3/1 Boring But Big 3-month challenge
  python trainer.py wod       switch to the CrossFit Workout of the Day
  python trainer.py strong    switch to the Strongman WOD
  python trainer.py today     show the next session (no Azure needed)
  python trainer.py log       record the session you just finished (no Azure needed)
  python trainer.py publish   create or update the agent in Microsoft Foundry
  python trainer.py coach     daily check-in, overview, and follow-up questions

Code picks the session and does the math. The model only explains and coaches.
"""
import json
import math
import os
import re
import sys
import xml.etree.ElementTree as ElementTree
from datetime import date
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path

import openpyxl

HERE = Path(__file__).resolve().parent
LOG_FILE = HERE / "training_log.json"
SETTINGS_FILE = HERE / "training_settings.json"
WOD_FILE = HERE / "training_wod.json"  # today's workout, so the site is read once a day
STRONG_FILE = HERE / "training_strongman.json"  # the Strongman workout loaded last
AGENT_NAME = "fitness-trainer"
PAIN_LIMIT = 4  # at this pain score or higher, impact work is marked SKIP

PROGRAMS = {"jump": "Explosive training (jumping)", "bbb": "5/3/1 BBB 3-month challenge", "wod": "CrossFit WOD",
            "strong": "Strongman WOD"}
STRONG_SITE = "https://strongmanwod.wordpress.com/category/"
STRONG_SOURCES = {"new": "New workout every day", "archive": "Rob's archive (2011 to 2016)"}
WOD_LEVELS = ["Rx", "Intermediate", "Beginner"]
JUMP_PRESS_531 = True  # False brings back the workbook's own overhead press sets
UPPER_BODY = {"lu raises", "overhead press", "overhead pause press", "weighted muscle-ups", "muscle-ups", "handstand walk",
              "one arm chin ups", "DB chest press", "seal DB row", "push-ups", "one arm BW row"}

# BBB follows the "3 Month Challenge" on blackironbeast.com: 5x10 uses the paired lift,
# weights round up, and the light week keeps the 5x10 sets.
# One lift per day, and how much its training max goes up each month (lbs, kg).
BBB_LIFTS = [("press", 5, 2.5), ("deadlift", 10, 5), ("bench", 5, 2.5), ("squat", 10, 5)]
BBB_PAIR = {"press": "bench", "deadlift": "squat", "bench": "press", "squat": "deadlift"}
BBB_NAMES = {"press": "overhead press", "deadlift": "deadlift", "bench": "bench press", "squat": "squat"}
BBB_ASSISTANCE = {"60 / 70 / 80%": (0.60, 0.70, 0.80), "50 / 60 / 70% (original)": (0.50, 0.60, 0.70)}
BBB_WEEKS = ["5s week", "3s week", "1s week", "light week"]
UPPER_OPTIONAL = [("curls (optional)", "3x10"), ("triceps pushdowns (optional)", "3x10"), ("face pulls (optional)", "3x10")]
BBB_ACCESSORY = {"press": [("chin-ups", "5x10")] + UPPER_OPTIONAL, "deadlift": [("ab wheel", "5x10 to 20")],
                 "bench": [("dumbbell rows", "5x10")] + UPPER_OPTIONAL, "squat": [("hanging leg raises", "5x10")]}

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


def round_up(value, step):
    return round(math.ceil(value / step - 1e-9) * step, 2)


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


def load_settings():
    settings = json.loads(SETTINGS_FILE.read_text()) if SETTINGS_FILE.exists() else {}
    settings.setdefault("program", "jump")
    settings["runs"] = {"jump": 1, "bbb": 1, "wod": 1, "strong": 1, **settings.get("runs", {})}
    settings.setdefault("bbb", {"maxes": {}, "assistance": "60 / 70 / 80%"})
    settings.setdefault("wod", {"level": "Intermediate"})
    settings.setdefault("strong", {"source": "new", "archive_index": 0})
    return settings


def save_settings(settings):
    SETTINGS_FILE.write_text(json.dumps(settings, indent=2))


def program_log(settings):
    """Logged sessions for the current run of the current program."""
    name = settings["program"]
    return [e for e in load_log() if e.get("program", "jump") == name
            and e.get("run", 1) == settings["runs"][name]]


def bbb_ready(settings):
    maxes = settings["bbb"]["maxes"]
    return all(isinstance(maxes.get(k), (int, float)) and maxes[k] > 0 for k, _, _ in BBB_LIFTS)


def bbb_training_max(settings, setup, lift, month):
    kg = str(setup["units"]).lower().startswith("kg")
    jump = {k: (metric if kg else lbs) for k, lbs, metric in BBB_LIFTS}[lift]
    return round(settings["bbb"]["maxes"][lift] * 0.9 + jump * (month - 1), 2)


def build_bbb(settings, setup, week, day):
    month, wave = (week - 1) // 4 + 1, BBB_WEEKS[(week - 1) % 4]
    lift, step, units = BBB_LIFTS[day - 1][0], setup["step"], setup["units"]
    tm, name = bbb_training_max(settings, setup, lift, month), BBB_NAMES[lift]

    def sets(pairs):
        return ", ".join(f"{round_up(tm * p, step):g} {units} x {n}" for p, n in pairs)

    items = [{"exercise": f"{name} main sets", "sets": wave, "weight": sets((p, n.rstrip("+")) for p, n in WAVES[wave]),
              "notes": f"training max {tm:g} {units}, stop at the listed reps"}]
    if wave != "light week":
        items.insert(0, {"exercise": f"{name} warmup", "sets": "3 sets",
                         "weight": sets([(0.4, 5), (0.5, 5), (0.6, 3)]), "notes": ""})
    pair, percent = BBB_PAIR[lift], BBB_ASSISTANCE[settings["bbb"]["assistance"]][month - 1]
    weight = round_up(bbb_training_max(settings, setup, pair, month) * percent, step)
    items.append({"exercise": f"{BBB_NAMES[pair]} BBB sets", "sets": f"5x10 at {percent:.0%} of {BBB_NAMES[pair]} training max",
                  "weight": f"{weight:g} {units} x 10, 5 sets", "notes": "same weight for all 5 sets"})
    for x in items:
        x["group"] = "Main work and BBB sets"
    items += [{"exercise": e, "sets": v, "notes": "", "group": "Accessory work"} for e, v in BBB_ACCESSORY[lift]]
    return {"program": PROGRAMS["bbb"], "title": f"Week {week}, Day {day}", "week": week, "day": day,
            "phase": f"Month {month}, {wave}: {name}", "exercises": items}


class ArticleText(HTMLParser):
    """Collect the text of the first <article> on a CrossFit day page."""

    def __init__(self):
        super().__init__()
        self.state, self.text = "before", ""

    def handle_starttag(self, tag, attrs):
        if tag == "article" and self.state == "before":
            self.state = "inside"
        elif self.state == "inside" and tag in ("br", "p", "li", "div"):
            self.text += "\n"

    def handle_endtag(self, tag):
        if tag == "article" and self.state == "inside":
            self.state = "after"

    def handle_data(self, data):
        if self.state == "inside":
            self.text += re.sub(r"\s+", " ", data)


def parse_wod(html):
    """Return {"rest": bool, "Rx": text, "Intermediate": text, "Beginner": text}."""
    parser = ArticleText()
    parser.feed(html)
    lines = [" ".join(x.split()) for x in parser.text.split("\n")]
    text = "\n".join(x for x in lines if x and not x.lower().startswith("post "))
    if not text:
        return None
    if re.match(r"rest day\b", text, re.I):
        return {"rest": True}
    parts = re.split(r"(Stimulus and Strategy|Intermediate option|Beginner option|Scaling|Resources|"
                     r"Find a gym near you)\s*:", text, flags=re.I)
    found = {parts[i].lower(): parts[i + 1].strip() for i in range(1, len(parts), 2)}
    return {"rest": False, "Rx": parts[0].strip(), "Intermediate": found.get("intermediate option", ""),
            "Beginner": found.get("beginner option", "")}


def load_wod():
    today = date.today()
    url = f"https://www.crossfit.com/{today:%y%m%d}"
    if WOD_FILE.exists():
        saved = json.loads(WOD_FILE.read_text())
        if saved["date"] == today.isoformat():
            return saved
    import requests
    try:
        page = requests.get(url, timeout=15, headers={"User-Agent": "personal-trainer-app (home use)"})
        page.raise_for_status()
        page.encoding = "utf-8"
        wod = parse_wod(page.text)
    except requests.RequestException:
        wod = None
    if not wod:
        sys.exit(f"Today's CrossFit workout couldn't be loaded. Open it here: {url}")
    wod.update(date=today.isoformat(), url=url)
    WOD_FILE.write_text(json.dumps(wod, indent=2))
    return wod


def build_wod(settings):
    wod = load_wod()
    if wod["rest"]:
        sys.exit(f"CrossFit lists a rest day today. Recover well. {wod['url']}")
    level = settings["wod"]["level"]
    note = "" if wod[level] else f"No {level} version was posted, so this is the Rx version. Scale it down."
    return {"program": PROGRAMS["wod"], "title": f"WOD for {date.today():%b %d}", "week": 0,
            "day": int(f"{date.today():%y%m%d}"), "phase": f"{level} version", "source": wod["url"],
            "exercises": [{"exercise": "Warm up", "sets": "10 minutes, include today's movements", "notes": ""},
                          {"exercise": "Workout of the Day", "sets": wod[level] or wod["Rx"], "notes": note},
                          {"exercise": "Cool down", "sets": "5 to 10 minutes", "notes": ""}]}


def parse_feed(xml):
    """Return the workouts in a WordPress feed, in feed order."""
    items = []
    for item in ElementTree.fromstring(xml).iter("item"):
        parser = ArticleText()
        parser.feed("<article>" + (item.findtext("{http://purl.org/rss/1.0/modules/content/}encoded") or "") + "</article>")
        lines = [" ".join(x.split()) for x in parser.text.split("\n")]
        text = "\n".join(x for x in lines if x and not re.match(r"(strongmanwod \d|post )", x, re.I))
        items.append({"title": item.findtext("title", "").strip(), "url": item.findtext("link", "").strip(), "text": text,
                      "date": parsedate_to_datetime(item.findtext("pubDate")).date().isoformat()})
    return items


def load_strongman(settings):
    """Today's new workout, or the next one in Rob's archive (newest first)."""
    source, index = settings["strong"]["source"], settings["strong"]["archive_index"]
    today = date.today().isoformat()
    key = today if source == "new" else f"archive-{index}"
    if STRONG_FILE.exists():
        saved = json.loads(STRONG_FILE.read_text())
        if saved["key"] == key:
            return saved
    page = STRONG_SITE + ("new-programming/" if source == "new" else "strongmanwod/")
    import requests
    try:
        feed = requests.get(page + "feed/", params={} if source == "new" else {"paged": index // 10 + 1}, timeout=15,
                            headers={"User-Agent": "personal-trainer-app (home use)"})
        feed.raise_for_status()
        items = parse_feed(feed.content)
    except (requests.RequestException, ElementTree.ParseError):
        sys.exit(f"The Strongman workout couldn't be loaded. Open the site here: {page}")
    if source == "new":
        items = [x for x in items if x["date"] == today]
    else:
        items = items[index % 10:]
    if not items:
        sys.exit(f"No Strongman workout is posted for today yet. Check the site: {page}")
    STRONG_FILE.write_text(json.dumps({"key": key, **items[0]}, indent=2))
    return {"key": key, **items[0]}


def build_strongman(settings):
    wod, archive = load_strongman(settings), settings["strong"]["source"] == "archive"
    if not archive and "rest day" in wod["title"].lower():
        sys.exit(f"Strongman WOD lists a rest day today. Recover well. {wod['url']}")
    return {"program": PROGRAMS["strong"], "title": wod["title"], "source": wod["url"],
            "week": -1 if archive else 0,
            "day": settings["strong"]["archive_index"] if archive else int(f"{date.today():%y%m%d}"),
            "phase": "From Rob's archive" if archive else "Today's workout",
            "exercises": [{"exercise": "Warm up", "sets": "10 minutes, include today's movements", "notes": ""},
                          {"exercise": "Workout of the Day", "sets": wod["text"] or "Open the original post.",
                           "notes": "Listed weights are for advanced athletes. Scale them to your own maxes."},
                          {"exercise": "Cool down", "sets": "5 to 10 minutes", "notes": ""}]}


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
        if JUMP_PRESS_531 and name in ("overhead press", "overhead pause press") and week in PRESS_WEEKS:
            tm, wave = setup["press"] * 0.9, PRESS_WEEKS[week]
            item["sets"] = "5/3/1 light week" if wave == "light week" else f"5/3/1, {wave}"
            item["weight"] = ", ".join(f"{round_up(tm * p, step):g} {units} x {n}" for p, n in WAVES[wave])
            item["notes"] = f"training max {tm:g} {units}" + (
                "" if wave == "light week" else ". On the + set, do extra clean reps and stop 1 or 2 short of failure")
        elif isinstance(low, (int, float)):
            top = setup["press"] if "overhead" in name else setup["squat"]
            weights = [str(round_to(top * p, step)) for p in (low, high) if isinstance(p, (int, float))]
            item["weight"] = " to ".join(weights) + f" {units}"
        if pain >= PAIN_LIMIT and any(w in name for w in IMPACT_WORDS):
            item["skip"] = f"pain {pain}/10, no impact work today"
        items.append(item)
    has_531 = any(str(x["sets"]).startswith("5/3/1") for x in items)
    for x in items:
        x["group"] = ("Upper body 5/3/1" if has_531 else "Upper body") if x["exercise"] in UPPER_BODY else "Lower body and jumps"
    items.sort(key=lambda x: x["group"] != "Lower body and jumps")  # keeps the workbook order inside each group
    return {"program": PROGRAMS["jump"], "title": f"Week {week}, Day {day}", "week": week, "day": day,
            "phase": book[f"Week {week}"]["A2"].value, "exercises": items}


def next_session(pain=0):
    """Return (setup, session) for the first session not logged yet in the current program."""
    settings, book = load_settings(), load_book()
    setup = load_setup(book)
    done = {(e["week"], e["day"]) for e in program_log(settings)}
    if settings["program"] == "bbb":
        if not bbb_ready(settings):
            sys.exit("Enter your four maxes on the web page first (BBB settings).")
        for week in range(1, 13):
            for day in range(1, 5):
                if (week, day) not in done:
                    month = (week - 1) // 4 + 1
                    maxes = settings["bbb"]["maxes"]
                    setup = {"units": setup["units"], "step": setup["step"], "body_weight": setup["body_weight"],
                             "one_rep_maxes": maxes, "training_maxes": {
                                 k: bbb_training_max(settings, setup, k, month) for k, _, _ in BBB_LIFTS}}
                    return setup, build_bbb(settings, setup, week, day)
        sys.exit("You finished all 12 weeks. Test new maxes before you start again.")
    if settings["program"] in ("wod", "strong"):
        session = build_wod(settings) if settings["program"] == "wod" else build_strongman(settings)
        if session["week"] == 0 and (session["week"], session["day"]) in done:
            sys.exit("Today's workout is saved. The next one appears tomorrow.")
        return {k: setup[k] for k in ("units", "body_weight")}, session
    for week, day, rows in read_sessions(book):
        if (week, day) not in done:
            return setup, build_session(book, setup, week, day, rows, pain)
    sys.exit("All 16 weeks are logged. Read 'Decision Time after Week 16' in the workbook.")


def describe(setup):
    if "training_maxes" in setup:
        return "Training maxes: " + ", ".join(f"{k} {v:g}" for k, v in setup["training_maxes"].items()) + f" {setup['units']}"
    if "squat" not in setup:
        return f"Body weight {setup['body_weight']} {setup['units']}"
    return (f"Squat max {setup['squat']}, press max {setup['press']}, "
            f"body weight {setup['body_weight']} {setup['units']}")


def add_log(session, **fields):
    settings = load_settings()
    entry = {"date": date.today().isoformat(), "program": settings["program"],
             "run": settings["runs"][settings["program"]], "week": session["week"], "day": session["day"],
             "title": session["title"], **fields}
    LOG_FILE.write_text(json.dumps(load_log() + [entry], indent=2))
    if session["week"] == -1:  # move to the next archive workout
        settings["strong"]["archive_index"] = session["day"] + 1
        save_settings(settings)


def show(setup, session):
    print(f"\n{session['program']}\n{session['title']}: {session['phase']}")
    print(describe(setup) + "\n")
    group = None
    for i, x in enumerate(session["exercises"], 1):
        if x.get("group") != group:
            group = x.get("group")
            print(("\n" if i > 1 else "") + group)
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
    print(f"Logging {session['title']}")
    if input("Did you finish this session? (y/n): ").strip().lower() != "y":
        return print("Nothing logged.")
    entry = {"effort": ask_number("Effort", 1, 10), "pain": ask_number("Pain", 0, 10)}
    if any("+" in x.get("weight", "") for x in session["exercises"]):
        entry["press_last_set_reps"] = ask_number("Reps on your last press set", 0, 30)
    entry["notes"] = input("Notes: ").strip()
    add_log(session, **entry)
    print("Logged.")


def switch(program):
    save_settings({**load_settings(), "program": program})
    print(f"Switched to {PROGRAMS[program]}.")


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
    commands = {"jump": lambda: switch("jump"), "bbb": lambda: switch("bbb"),
                "wod": lambda: switch("wod"), "strong": lambda: switch("strong"),
                "today": lambda: show(*next_session()), "log": log_session, "publish": publish, "coach": coach}
    if len(sys.argv) != 2 or sys.argv[1] not in commands:
        sys.exit(__doc__)
    commands[sys.argv[1]]()
