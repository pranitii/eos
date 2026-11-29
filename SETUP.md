# Run Eos on your Windows laptop

You need **Python 3.11 or newer** (python.org; tick "Add Python to PATH") and **Git** (git-scm.com).
The home screen needs no AI and no keys, only internet.

## First time
Run these one at a time in PowerShell (replace the address with this repo's):

```powershell
git clone https://github.com/OWNER/REPO.git eos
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

## Works straight away / needs extra setup
| Feature | Needs |
|---|---|
| Verdict, 7 nights, Find-it card, places, night mode, username sign-in, alerts | Nothing |
| Sign in with Google | Your own keys: `GOOGLE_LOGIN_SETUP.md` |
| Live smog readings | Your own free WAQI token in `.env`: aqicn.org/data-platform/token |
| AI planner (`/planner`) | Ollama (ollama.com): `ollama pull qwen2.5`, then `MODEL=ollama:qwen2.5` in `.env`. Notes: see README |
| Measured city lights | The light-pollution map: see README. Without it, Eos guesses from the town's population, or shows "Unknown" and assumes a fairly dark sky, so verdicts and targets can differ between laptops |

**Never commit or share `.env`.** Accounts and saved places stay on each laptop and are not shared through git.
