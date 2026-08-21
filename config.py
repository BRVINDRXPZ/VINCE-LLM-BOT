import os

from dotenv import load_dotenv

load_dotenv()

TELEGRAM_BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]

# Optional but required for the nightly coach jobs to have somewhere to send to.
# Get this by messaging your bot once, then hitting:
# https://api.telegram.org/bot<TOKEN>/getUpdates
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")

DATABASE_URL = os.environ["DATABASE_URL"]
ANTHROPIC_API_KEY = os.environ["ANTHROPIC_API_KEY"]

# 24h local server time. Nutrition coach runs at :00, training coach at :05.
COACH_HOUR = int(os.environ.get("COACH_HOUR", "21"))
COACH_TIMEZONE = os.environ.get("COACH_TIMEZONE", "America/Chicago")

PROTEIN_G_PER_LB = float(os.environ.get("PROTEIN_G_PER_LB", "0.8"))
CLAUDE_MODEL = os.environ.get("CLAUDE_MODEL", "claude-sonnet-4-6")
