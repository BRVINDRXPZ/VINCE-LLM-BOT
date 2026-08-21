import json

from anthropic import Anthropic

from config import ANTHROPIC_API_KEY, CLAUDE_MODEL

client = Anthropic(api_key=ANTHROPIC_API_KEY)

PARSE_SYSTEM_PROMPT = """You are a fitness/nutrition log parser. The user will send you a \
casual text message (already transcribed if it was voice) about food they ate, \
supplements they took, a workout they did, and/or their body weight.

Return ONLY valid JSON, no other text, in this exact shape:
{
  "foods": [{"name": "string", "quantity": number, "unit": "string or null", \
"calories": number or null, "protein": number or null, "carbs": number or null, \
"fat": number or null}],
  "supplements": [{"name": "string", "quantity": number, "unit": "string or null"}],
  "workouts": [{"exercise": "string", "pattern": "push|pull|legs|squat|hinge|core or null", \
"sets": [{"reps": number or null, "weight_lbs": number or null}]}],
  "body_weight": [{"weight_lbs": number}]
}

Rules:
- If a category has nothing, return an empty array for it.
- Normalize names to a clean canonical form (e.g. "tandoori chicken", "goblet squat", \
"magnesium") so the same item matches across messages.
- calories/protein/carbs/fat on a food entry are your best estimate for the TOTAL \
macros of that food at the quantity given (not per-serving). Use your general food \
knowledge; give your best estimate rather than nulling it out unless it's truly unknowable.
- If quantity for a food isn't specified, use 1.
- Never include commentary, markdown fences, or explanation. JSON only.
"""


def parse_message(text: str) -> dict:
    resp = client.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=1024,
        system=PARSE_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": text}],
    )
    raw = "".join(block.text for block in resp.content if block.type == "text").strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    return json.loads(raw.strip())


def coach_message(system_prompt: str, context: dict) -> str:
    resp = client.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=600,
        system=system_prompt,
        messages=[{"role": "user", "content": json.dumps(context, default=str)}],
    )
    return "".join(block.text for block in resp.content if block.type == "text").strip()
