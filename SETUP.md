# Run Eos on your laptop (Windows or Mac)

You need **Python 3.11 or newer** (python.org; on Windows tick "Add Python to PATH") and **Git** (git-scm.com).
The home screen needs no AI and no keys, only internet.

## First time: Windows
Run these one at a time in PowerShell:

```powershell
git clone https://github.com/pranitii/eos.git eos
```
```powershell
cd eos
```
```powershell
python -m venv .venv
```
```powershell
.venv\Scripts\python.exe -m pip install -r requirements.txt
```
```powershell
Copy-Item .env.example .env
```
```powershell
.venv\Scripts\python.exe -m astro_copilot.server
```

## First time: Mac
Run these one at a time in Terminal. (Linux: the same commands should work. Neither has been tested yet.)

```bash
git clone https://github.com/pranitii/eos.git eos
```
```bash
cd eos
```
```bash
python3 -m venv .venv
```
```bash
.venv/bin/python -m pip install -r requirements.txt
```
```bash
cp .env.example .env
```
```bash
.venv/bin/python -m astro_copilot.server
```

- **Asked to install "command line developer tools"?** Accept: that's what provides Git. Then run the command again.
- **`python3 --version` is below 3.11?** Install a newer one from python.org and use its name in step 3, e.g. `python3.12`.
- **Certificate error when Eos fetches data?** Open Applications → your Python folder → **Install Certificates.command**.
- **Linux says venv is missing?** `sudo apt install python3-venv` (Ubuntu/Debian).

## Then, on both
Open **http://127.0.0.1:8000**. The first forecast also downloads a 17 MB file of planet positions,
so it's slower once. Keep the window open; **Ctrl + C** stops Eos (also on a Mac).

## Next time
In the `eos` folder, run `git pull`, then:

| | Windows | Mac |
|---|---|---|
| Start Eos | `.venv\Scripts\python.exe -m astro_copilot.server` | `.venv/bin/python -m astro_copilot.server` |
| Refresh the browser fully | Ctrl + F5 | Cmd + Shift + R |
| See what's missing | `.venv\Scripts\python.exe -m astro_copilot.check` | `.venv/bin/python -m astro_copilot.check` |
| Edit your settings | `notepad .env` | `nano .env` (save: Ctrl + O, Enter; leave: Ctrl + X) |

"See what's missing" prints OK or MISSING for each feature, with the fix, and never shows your keys.

## Turn on the AI planner (free, about 5 GB to download)
1. Install **Ollama** from ollama.com and open it.
2. Run these one at a time (the first is about 4.7 GB):
   ```
   ollama pull qwen2.5
   ```
   ```
   ollama pull nomic-embed-text
   ```
3. Open `.env` (see the table above) and change the `MODEL` line to `MODEL=ollama:qwen2.5`
4. Build the observing notes, then restart Eos:
   - Windows: `.venv\Scripts\python.exe -m astro_copilot.build_knowledge`
   - Mac: `.venv/bin/python -m astro_copilot.build_knowledge`

Without Ollama, "Plan with the form" still gives the full plan, only without AI tips.

## Turn on Google login
Follow `GOOGLE_LOGIN_SETUP.md` (your own free keys, about 10 minutes). A teammate can also share their
Client ID and secret with you **privately** (in person or a password manager; never in chat, email or git) and
add your Gmail as a test user. Always open Eos at `http://127.0.0.1:8000`, not `localhost`.

## Optional extras
- **Live smog readings:** your own free token from aqicn.org/data-platform/token, as `WAQI_TOKEN=...` in `.env`.
- **Measured city lights:** the light-pollution map in the README. Without it, Eos guesses from the town's
  population, or shows "Unknown" and assumes a fairly dark sky, so verdicts can differ between laptops.

**Never commit or share `.env`.** Accounts and saved places stay on each laptop and are not shared through git.
