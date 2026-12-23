# Local TikTok LIVE bridge (read-only)

This optional Python service receives public LIVE events and exposes them to the panel.
It does not log into TikTok, does not ask for a password/cookie, and cannot send chat messages.

## Requirements

- Python 3.11+
- A TikTok account that is currently LIVE for event testing
- A private local network for the first test

## Start on a computer

```bash
cd backend
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

Copy `.env.example` to `.env`, set a long random `LIVE_AI_API_KEY`, then export the variables in your terminal (the app does not automatically load .env).

Windows PowerShell:
```powershell
$env:LIVE_AI_API_KEY="your-long-random-secret"
$env:LIVE_AI_ALLOWED_ORIGINS="http://localhost:8000,http://127.0.0.1:8000"
uvicorn app:app --host 127.0.0.1 --port 8787
```

macOS/Linux:
```bash
export LIVE_AI_API_KEY="your-long-random-secret"
export LIVE_AI_ALLOWED_ORIGINS="http://localhost:8000,http://127.0.0.1:8000"
uvicorn app:app --host 127.0.0.1 --port 8787
```

Check `http://127.0.0.1:8787/health`. The health route is intentionally public; control and event routes require the API key in `X-API-Key`. WebSocket clients use `/ws?token=...`.

## Current scope and limitations

- Read-only comments, follows and gifts.
- Up to 500 recent events are held in memory; restarting clears them.
- No viewer-count event is exposed in this first bridge revision.
- No automatic replies, moderation actions, AI inference, or cloud synchronization.
- TikTokLive is an unofficial community library. It can break when TikTok changes its private Webcast protocol, and connection availability is not guaranteed.
- Keep the service bound to `127.0.0.1` initially. Do not expose port 8787 to the public internet. Android/LAN access requires a later authenticated HTTPS deployment or a carefully configured private network; do not disable authentication or CORS to make it work.
