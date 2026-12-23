# Local TikTok LIVE bridge (read-only)

This optional Python service receives public LIVE events and exposes them to the panel.
It does not log into TikTok, does not ask for a password/cookie, and cannot send chat messages.

## First test plan: the same Android phone

The first live test is on the user's **personal TikTok account**, using the same Android phone that opens TikTok LIVE. Do not start with the Duaların Fazileti channel.

### Android / Termux

1. Install **Termux from F-Droid or the official Termux GitHub releases** (do not use the outdated Play Store build).
2. Open Termux and run:

```sh
pkg update -y && pkg upgrade -y
pkg install -y python git
git clone -b feature/live-bridge-mvp https://github.com/erhande27/dualarin-fazileti-live-ai.git
cd dualarin-fazileti-live-ai/backend
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

3. Create a persistent private key file and start the local bridge (the app reads backend/.env automatically):

```sh
python -c "import secrets,pathlib; p=pathlib.Path('.env'); p.write_text('LIVE_AI_API_KEY='+secrets.token_urlsafe(48)+'\\nLIVE_AI_ALLOWED_ORIGINS=http://127.0.0.1:8000,http://localhost:8000\\n'); p.chmod(0o600)"
python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

Keep `backend/.env` private. It is excluded from Git by the repository `.gitignore`. Do not paste its contents into chat.

4. In a second Termux session, verify the service:

```sh
curl http://127.0.0.1:8000/health
```

The expected response contains `"ok":true`. Keep the bridge session running. Android may stop background processes to save battery; set Termux battery usage to unrestricted and keep Termux in the foreground during the first test.

5. Open TikTok on the same phone and start a short test LIVE on the **personal account**. Use a second viewer/account to post a harmless test comment and, if desired, send a low-value test gift. The bridge should be connected to the exact LIVE username. Do not test with the channel account yet.

**Important Android limitation:** TikTok and Termux can run on the same phone, but Android may pause one app in the background. Also, this local bridge is not yet wired into the GitHub Pages panel. First verify the service and event connection locally; panel integration is a separate next step. If TikTok/Termux cannot stay active together, move only the bridge process to a PC or second Android phone while keeping the first phone as the LIVE device.

## Computer alternative (later / fallback)

Requirements: Python 3.11+, Git, and a TikTok account currently LIVE for event testing.

```bash
git clone -b feature/live-bridge-mvp https://github.com/erhande27/dualarin-fazileti-live-ai.git
cd dualarin-fazileti-live-ai/backend
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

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

## Security and scope

- Read-only comments, follows and gifts.
- Up to 500 recent events are held in memory; restarting clears them.
- No viewer-count event, automatic replies, moderation actions, AI inference, or cloud synchronization in this MVP.
- TikTokLive is an unofficial community library. It can break when TikTok changes its private Webcast protocol, and connection availability is not guaranteed.
- Keep the service bound to `127.0.0.1` initially. Do not expose port 8787 to the public internet.
- Never share your TikTok password, session cookie, verification code, or the bridge API key.
