# AI Coach Bot

Your Ashton Hall replacement. One FastAPI service, no n8n, no Make.com scenario
to babysit. Text your Telegram bot like a human, it parses and saves to your
Supabase Postgres (already live), and it texts you back a coach message every
night.

This replaces both of Meta AI's "workflows" (ingest + parse) with one
`/webhook/telegram` endpoint, and replaces the two nightly cron workflows with
an in-process scheduler (APScheduler) that fires the nutrition and training
coach prompts automatically.

## What's already done

Your Supabase project **AI Coach** (`nvpjpovzmyppeafeapvx`) already has all 10
tables live, RLS enabled, and 20 seed exercises. You don't need to run any SQL.

## What you need to do (10 min)

### 1. Telegram bot (2 min)
- Telegram app -> search **@BotFather** -> `/newbot` -> name it -> copy the token
- Text your new bot literally anything (e.g. "hi")
- In a browser, open `https://api.telegram.org/bot<YOUR_TOKEN>/getUpdates`
- Find `"chat":{"id": ...}` in the response - that number is your `TELEGRAM_CHAT_ID`

### 2. Get your Supabase connection string (1 min)
Supabase dashboard -> your **AI Coach** project -> Project Settings -> Database
-> Connection string -> URI. Use the direct connection (not the pgbouncer
transaction pooler) since this app holds normal persistent connections.

### 3. Fill in your env file (1 min)
```bash
cp .env.example .env
# then fill in TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, DATABASE_URL, ANTHROPIC_API_KEY
```

### 4. Run it (2 min)

Locally, for testing:
```bash
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

Then, in a second terminal, expose it publicly so Telegram can reach it
(Telegram webhooks require a public HTTPS URL - it won't POST to localhost):
```bash
# using ngrok, or any tunnel tool you like
ngrok http 8000
```

Take the `https://....ngrok-free.app` URL ngrok gives you and register it
with Telegram (one-time, run from a Python shell or curl):
```bash
curl -X POST "https://api.telegram.org/bot<YOUR_TOKEN>/setWebhook" \
  -d "url=https://YOUR_NGROK_URL/webhook/telegram"
```

### 5. Deploy it for real (so it's not tied to your laptop)
Any container host works - Render, Railway, Fly.io, a Digital Ocean droplet.
General shape:
- Push this folder to a GitHub repo (or deploy directly)
- Set the same env vars from `.env.example` in the host's dashboard
- Start command: `uvicorn main:app --host 0.0.0.0 --port $PORT`
- Once deployed, re-run the `setWebhook` curl above with your real deployed URL

## Using it

Just text your bot like a human:

- "yo I ate some tandoori chicken, dude - like three decent pieces"
- "weighed in 184.2 this morning"
- "leg day: 2 sets goblet squat 35lb x10, leg press 180 x12"
- "took melatonin and magnesium"

You'll get back `Saved! Foods: 1 Sets: 2` instantly. At 9pm (configurable via
`COACH_HOUR`), you'll get two texts: one nutrition coach message, one training
coach message - each generated fresh from your actual logged data, never
canned.

Want to test a coach message right now instead of waiting for 9pm?
```bash
curl -X POST http://localhost:8000/coach/run/nutrition
curl -X POST http://localhost:8000/coach/run/training
```

## Known limitation

Voice notes aren't wired up yet - the bot will tell you to text instead if you
send a voice note. Adding Whisper transcription is a small addition (download
the file via the Telegram `getFile` API, send the bytes to an STT endpoint,
then feed the transcript into the same `handle_incoming_text()` function) but
needs its own decision on which STT provider, so it's left out for now.

## Files

| File | What it does |
|---|---|
| `main.py` | FastAPI app: Telegram webhook, ingest+parse pipeline, scheduler |
| `coach.py` | Nutrition & training coach prompts, SQL context queries |
| `claude_client.py` | Anthropic API calls (message parsing + coach messages) |
| `telegram_client.py` | Telegram Bot API send/webhook helpers |
| `db.py` | Postgres connection helper |
| `config.py` | Env var loading |
