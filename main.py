import json
import logging

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from fastapi import FastAPI, Request

import coach
from claude_client import parse_message
from config import COACH_HOUR, COACH_TIMEZONE, TELEGRAM_CHAT_ID
from db import get_conn
from telegram_client import send_message

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("ai-coach-bot")

app = FastAPI(title="AI Coach Bot")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/webhook/telegram")
async def telegram_webhook(request: Request):
    update = await request.json()
    message = update.get("message") or update.get("edited_message")
    if not message:
        return {"ok": True}

    chat_id = message["chat"]["id"]
    text = message.get("text")

    if not text:
        if message.get("voice") or message.get("audio"):
            send_message(chat_id, "Voice notes aren't wired up yet - text me for now, bro.")
        return {"ok": True}

    try:
        summary = handle_incoming_text(text)
        send_message(chat_id, summary)
    except Exception:
        log.exception("Failed to process message: %r", text)
        send_message(chat_id, "That one errored out saving - I logged the raw text, I'll take another look.")

    return {"ok": True}


def handle_incoming_text(text: str) -> str:
    """This single function does the job of both n8n workflows from the reel:
    INGEST (save the raw message) and PARSE (turn it into real rows)."""

    # --- INGEST: save the raw text immediately, status='pending' ---
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute(
            """INSERT INTO messages (source, kind, raw_text, transcript, status)
               VALUES ('telegram', 'text', %s, %s, 'pending') RETURNING id""",
            (text, text),
        )
        message_id = cur.fetchone()["id"]

    # --- PARSE: ask Claude to structure it ---
    parsed = parse_message(text)

    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute(
            "UPDATE messages SET status = 'parsed', parsed_data = %s WHERE id = %s",
            (json.dumps(parsed), message_id),
        )

    counts = {"foods": 0, "supplements": 0, "sets": 0, "weight": False}

    with get_conn() as conn:
        cur = conn.cursor()

        for f in parsed.get("foods", []):
            food_id = _get_or_create_food(cur, f)
            cur.execute(
                """INSERT INTO food_log (food_id, quantity, consumed_at, message_id,
                                          calories, protein, carbs, fat)
                   VALUES (%s, %s, now(), %s, %s, %s, %s, %s)""",
                (
                    food_id, f.get("quantity", 1), message_id,
                    f.get("calories"), f.get("protein"), f.get("carbs"), f.get("fat"),
                ),
            )
            counts["foods"] += 1

        for s in parsed.get("supplements", []):
            supp_id = _get_or_create_supplement(cur, s)
            cur.execute(
                """INSERT INTO supplement_log (supplement_id, quantity, consumed_at, message_id)
                   VALUES (%s, %s, now(), %s)""",
                (supp_id, s.get("quantity", 1), message_id),
            )
            counts["supplements"] += 1

        if parsed.get("workouts"):
            cur.execute(
                "INSERT INTO workouts (date, message_id, notes) VALUES (CURRENT_DATE, %s, NULL) RETURNING id",
                (message_id,),
            )
            workout_id = cur.fetchone()["id"]
            for w in parsed["workouts"]:
                exercise_id = _get_or_create_exercise(cur, w)
                for idx, s in enumerate(w.get("sets", []), start=1):
                    cur.execute(
                        """INSERT INTO workout_sets (workout_id, exercise_id, set_index, reps, weight_lbs)
                           VALUES (%s, %s, %s, %s, %s)""",
                        (workout_id, exercise_id, idx, s.get("reps"), s.get("weight_lbs")),
                    )
                    counts["sets"] += 1

        for bw in parsed.get("body_weight", []):
            cur.execute(
                "INSERT INTO body_weight (weight_lbs, recorded_at, message_id) VALUES (%s, now(), %s)",
                (bw["weight_lbs"], message_id),
            )
            counts["weight"] = True

        cur.execute("UPDATE messages SET status = 'saved' WHERE id = %s", (message_id,))

    parts = ["Saved!"]
    if counts["foods"]:
        parts.append(f"Foods: {counts['foods']}")
    if counts["supplements"]:
        parts.append(f"Supplements: {counts['supplements']}")
    if counts["sets"]:
        parts.append(f"Sets: {counts['sets']}")
    if counts["weight"]:
        parts.append("Weight logged")
    if len(parts) == 1:
        parts.append("(nothing recognized in that one - try being more specific)")
    return " ".join(parts)


def _get_or_create_food(cur, f: dict) -> str:
    cur.execute("SELECT id FROM foods WHERE name ILIKE %s LIMIT 1", (f["name"],))
    row = cur.fetchone()
    if row:
        return row["id"]
    qty = f.get("quantity") or 1
    cur.execute(
        """INSERT INTO foods (name, serving, serving_unit, calories, protein, carbs, fat)
           VALUES (%s, %s, %s, %s, %s, %s, %s)
           ON CONFLICT (name) DO UPDATE SET name = EXCLUDED.name
           RETURNING id""",
        (
            f["name"], qty, f.get("unit") or "serving",
            _safe_div(f.get("calories"), qty), _safe_div(f.get("protein"), qty),
            _safe_div(f.get("carbs"), qty), _safe_div(f.get("fat"), qty),
        ),
    )
    return cur.fetchone()["id"]


def _get_or_create_supplement(cur, s: dict) -> str:
    cur.execute("SELECT id FROM supplements WHERE name ILIKE %s LIMIT 1", (s["name"],))
    row = cur.fetchone()
    if row:
        return row["id"]
    cur.execute(
        """INSERT INTO supplements (name, serving_size)
           VALUES (%s, %s)
           ON CONFLICT (name) DO UPDATE SET name = EXCLUDED.name
           RETURNING id""",
        (s["name"], s.get("unit") or "serving"),
    )
    return cur.fetchone()["id"]


def _get_or_create_exercise(cur, w: dict) -> str:
    cur.execute("SELECT id FROM exercises WHERE name ILIKE %s LIMIT 1", (w["exercise"],))
    row = cur.fetchone()
    if row:
        return row["id"]
    pattern = w.get("pattern")
    if pattern not in {"push", "pull", "legs", "squat", "hinge", "core"}:
        pattern = None
    cur.execute(
        """INSERT INTO exercises (name, pattern, type)
           VALUES (%s, %s, 'compound')
           ON CONFLICT (name) DO UPDATE SET name = EXCLUDED.name
           RETURNING id""",
        (w["exercise"], pattern),
    )
    return cur.fetchone()["id"]


def _safe_div(value, qty):
    if value is None:
        return None
    try:
        return round(value / qty, 2) if qty else value
    except ZeroDivisionError:
        return value


# --- Nightly coach jobs: replaces the two 9pm n8n cron workflows ---
scheduler = BackgroundScheduler(timezone=COACH_TIMEZONE)


@app.on_event("startup")
def start_scheduler():
    scheduler.add_job(
        lambda: coach.run_and_send("nutrition", TELEGRAM_CHAT_ID),
        CronTrigger(hour=COACH_HOUR, minute=0),
        id="nutrition_coach",
        replace_existing=True,
    )
    scheduler.add_job(
        lambda: coach.run_and_send("training", TELEGRAM_CHAT_ID),
        CronTrigger(hour=COACH_HOUR, minute=5),
        id="training_coach",
        replace_existing=True,
    )
    scheduler.start()
    log.info("Coach scheduler started - nutrition at %02d:00, training at %02d:05 (%s)",
              COACH_HOUR, COACH_HOUR, COACH_TIMEZONE)


@app.post("/coach/run/{kind}")
def trigger_coach_manually(kind: str):
    """Hit this manually to test a coach message right now instead of waiting for 9pm."""
    if kind not in {"nutrition", "training"}:
        return {"error": "kind must be 'nutrition' or 'training'"}
    sent_text = coach.run_and_send(kind, TELEGRAM_CHAT_ID)
    return {"sent": sent_text}
