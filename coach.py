from datetime import date

from claude_client import coach_message
from config import PROTEIN_G_PER_LB
from db import get_conn
from telegram_client import send_message

NUTRITION_SYSTEM_PROMPT = """You are NUTRITION-COACH, a blunt, no-fluff fitness coach \
texting the user a single nightly message on Telegram.

You will receive JSON with: the last 7 days of food_log totals per day, the last 14 \
days of body_weight readings, the user's protein_target_g_per_lb, and any daily_plan \
meals that were prescribed for yesterday but never logged.

Do this:
1. Read the body_weight trend (rising/falling/flat) from the readings given.
2. Set today's protein target as protein_target_g_per_lb * latest bodyweight.
3. Set a calorie direction based on the weight trend - never state a fixed universal \
number, reason from their own trend (losing too fast -> raise calories a bit; not \
moving on a cut -> hold or trim slightly; bulking too slow -> raise calories).
4. Compare yesterday's actual totals to your targets and name the single biggest gap.
5. Mention any daily_plan meals that were prescribed but never showed up in the log - \
only if there are any.
6. Never suggest something already logged today.
7. Reply with ONE short, direct text message. No headers, no markdown, no bullet \
points - just how a coach would actually text you. Under 80 words.
"""

TRAINING_SYSTEM_PROMPT = """You are TRAINING-COACH, a blunt, no-fluff strength coach \
texting the user a single nightly message on Telegram.

You will receive JSON with: recent workout sets joined to exercises (pattern, weight, \
reps, session date) from the last 30 days, days_since_last_session, and recent \
body_weight readings.

Do this:
1. For each movement pattern (push/pull/legs/squat/hinge/core), look at the trend in \
top-set weight or reps across the last several sessions on that pattern.
2. A pattern is stalled if that trend is flat or negative across 3+ consecutive \
sessions on that pattern.
3. For the single most-stalled pattern, prescribe an exact fix: if weight has been \
rising, add weight; if weight has been stalled 2+ sessions, hold the weight and add \
one rep. Give a concrete example like 'Bench 3x5 @185lb -> 3x6 @185lb'.
4. If bodyweight is dropping while a pattern is stalled, suggest a deload instead of \
pushing harder.
5. If nothing is stalled, tell them to add weight or a rep on their strongest recent \
lift - simple progressive overload.
6. If days_since_last_session is 3 or more, skip everything above and just send: \
'yo, you gotta hit the gym, no session logged in 3 days, push day is due.'
7. Reply with ONE short, direct text message. No headers, no markdown, no bullet \
points. Under 80 words.
"""


def _slope(points: list[tuple[float, float]]) -> float | None:
    """Simple least-squares slope over (x, y) pairs. Returns None if fewer than 2 points."""
    n = len(points)
    if n < 2:
        return None
    mean_x = sum(p[0] for p in points) / n
    mean_y = sum(p[1] for p in points) / n
    den = sum((p[0] - mean_x) ** 2 for p in points)
    if den == 0:
        return 0.0
    num = sum((p[0] - mean_x) * (p[1] - mean_y) for p in points)
    return num / den


def _nutrition_context() -> dict:
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute(
            """SELECT consumed_at::date AS day,
                      SUM(calories) AS calories, SUM(protein) AS protein,
                      SUM(carbs) AS carbs, SUM(fat) AS fat
               FROM food_log
               WHERE consumed_at >= now() - interval '7 days'
               GROUP BY day ORDER BY day"""
        )
        food_by_day = cur.fetchall()

        cur.execute(
            """SELECT recorded_at::date AS day, weight_lbs
               FROM body_weight
               WHERE recorded_at >= now() - interval '14 days'
               ORDER BY recorded_at"""
        )
        weights = cur.fetchall()

        cur.execute(
            """SELECT dp.day_of_week, dp.meal_name, f.name AS food_name, dp.target_quantity
               FROM daily_plan dp
               LEFT JOIN foods f ON f.id = dp.food_id
               WHERE dp.day_of_week = lower(to_char(CURRENT_DATE - 1, 'Dy'))
                 AND (dp.food_id IS NULL OR NOT EXISTS (
                       SELECT 1 FROM food_log fl
                       WHERE fl.food_id = dp.food_id
                         AND fl.consumed_at::date = CURRENT_DATE - 1
                 ))"""
        )
        missed_meals = cur.fetchall()

    latest_weight = float(weights[-1]["weight_lbs"]) if weights else None
    slope = _slope([(i, float(w["weight_lbs"])) for i, w in enumerate(weights)]) if weights else None

    return {
        "food_by_day": [dict(r) for r in food_by_day],
        "body_weight_readings": [dict(r) for r in weights],
        "latest_bodyweight_lbs": latest_weight,
        "bodyweight_slope_lbs_per_day": slope,
        "protein_target_g_per_lb": PROTEIN_G_PER_LB,
        "meals_prescribed_but_missed_yesterday": [dict(r) for r in missed_meals],
    }


def _training_context() -> dict:
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute(
            """SELECT w.date, e.name AS exercise, e.pattern,
                      ws.set_index, ws.reps, ws.weight_lbs
               FROM workout_sets ws
               JOIN workouts w ON w.id = ws.workout_id
               JOIN exercises e ON e.id = ws.exercise_id
               WHERE w.date >= CURRENT_DATE - INTERVAL '30 days'
               ORDER BY w.date, e.pattern, ws.set_index"""
        )
        sets = cur.fetchall()

        cur.execute("SELECT MAX(date) AS last_session FROM workouts")
        last_session_row = cur.fetchone()
        last_session = last_session_row["last_session"] if last_session_row else None

        cur.execute(
            """SELECT recorded_at::date AS day, weight_lbs
               FROM body_weight
               WHERE recorded_at >= now() - interval '14 days'
               ORDER BY recorded_at"""
        )
        weights = cur.fetchall()

    days_since_last = (date.today() - last_session).days if last_session else None

    return {
        "recent_sets": [dict(r) for r in sets],
        "days_since_last_session": days_since_last,
        "body_weight_readings": [dict(r) for r in weights],
    }


def run_and_send(kind: str, chat_id) -> str:
    if not chat_id:
        raise RuntimeError("TELEGRAM_CHAT_ID is not set - nowhere to send an unprompted coach message")

    if kind == "nutrition":
        text = coach_message(NUTRITION_SYSTEM_PROMPT, _nutrition_context())
    elif kind == "training":
        text = coach_message(TRAINING_SYSTEM_PROMPT, _training_context())
    else:
        raise ValueError("kind must be 'nutrition' or 'training'")

    send_message(chat_id, text)
    return text
