# Run Eos on your Windows laptop

You need **Python 3.11 or newer** (python.org; tick "Add Python to PATH") and **Git** (git-scm.com).
The home screen needs no AI and no keys, only internet.

## First time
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

Open **http://127.0.0.1:8000**. The first forecast also downloads a 17 MB file of planet positions,
so it's slower once. Keep the PowerShell window open; **Ctrl + C** stops Eos.

## Next time
Run in the `eos` folder: `git pull`, then
`.venv\Scripts\python.exe -m astro_copilot.server`. Press **Ctrl + F5** in the browser.

## See what's missing at any time
```powershell
.venv\Scripts\python.exe -m astro_copilot.check
```
It prints OK or MISSING for each feature, with the fix, and never shows your keys.

## Turn on the AI planner (free, about 5 GB to download)
1. Install **Ollama** from ollama.com and open it.
2. Run these one at a time (the first is about 4.7 GB):
   ```powershell
   ollama pull qwen2.5
   ```
   ```powershell
   ollama pull nomic-embed-text
   ```
3. Open `.env` (`notepad .env`) and change the `MODEL` line to `MODEL=ollama:qwen2.5`
4. Build the observing notes, then restart Eos:
   ```powershell
   .venv\Scripts\python.exe -m astro_copilot.build_knowledge
   ```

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
