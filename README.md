# MONEYVERSE Games – Render test build

A simple Telegram games/economy test bot. AI chat and social chat are not included.

## Features
- `/start`, `/help`, `/ping`
- `/balance`, `/profile`, `/daily`
- `/coinflip <bet>`, `/dice <bet>`, `/slots <bet>`, `/mines`
- `/top`
- Owner-only `/stats`
- Inline premium-style menu
- SQLite fallback; Mongo URI is optional (Mongo is not yet used by this starter build)

## Render setup
Create a **Web Service** from this folder/repository. Render reads `render.yaml`, or set:
- Build command: `pip install -r requirements.txt`
- Start command: `python main.py`

Add environment variables:
- `BOT_TOKEN` – token from BotFather
- `OWNER_ID` – your numeric Telegram user ID
- `MONGO_URI` – optional, leave blank for SQLite fallback

Free Render services can sleep after inactivity and are not guaranteed 24/7. SQLite on the free instance is suitable only for testing; its local filesystem may reset on redeploy/restart. Use a persistent database for production.
