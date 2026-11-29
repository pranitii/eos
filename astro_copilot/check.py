"""What works on this laptop, and what's missing?   python -m astro_copilot.check

Prints OK or MISSING for each feature, with the fix. It never prints your keys.
"""
import os
import sys

import requests
from dotenv import load_dotenv

load_dotenv()
missing = 0


def report(ok: bool, what: str, fix: str = "") -> bool:
    global missing
    print(("  OK       " if ok else "  MISSING  ") + what)
    if not ok:
        missing += 1
        if fix:
            print("           -> " + fix)
    return ok


def reachable(url: str, **kwargs):
    try:
        return requests.get(url, timeout=15, **kwargs)
    except requests.RequestException:
        return None


def main() -> None:
    print("\nBasics")
    report(sys.version_info >= (3, 11), "Python 3.11 or newer", "Install it from python.org")
    report(os.path.exists(".env"), ".env file", "Copy .env.example to .env (see SETUP.md)")
    forecast = reachable("https://api.open-meteo.com/v1/forecast",
                         params={"latitude": 30.3, "longitude": 76.4, "hourly": "cloud_cover"})
    report(bool(forecast is not None and forecast.ok), "Internet and weather service", "Check your connection")

    print("\nGoogle login")
    from . import google_login as g
    if report(g.configured(), "Google keys in .env", "Follow GOOGLE_LOGIN_SETUP.md"):
        # A made-up code: Google answers invalid_grant if the keys are right, invalid_client if not
        try:
            answer = requests.post(g.TOKEN_URL, timeout=15, data={
                "code": "not-a-real-code", "client_id": os.getenv("GOOGLE_CLIENT_ID", "").strip(),
                "client_secret": os.getenv("GOOGLE_CLIENT_SECRET", "").strip(),
                "redirect_uri": f"{g._site()}{g.PATH}/callback", "grant_type": "authorization_code"}).json().get("error")
        except (requests.RequestException, ValueError):
            answer = "unreachable"
        report(answer == "invalid_grant", "Google accepts the keys", {
            "invalid_client": "The ID or secret is wrong, or the secret was deleted. Make a new secret and update .env",
            "redirect_uri_mismatch": f"Register this address with Google: {g._site()}{g.PATH}/callback",
            "unreachable": "Google couldn't be reached. Check your connection"}.get(answer, f"Google said: {answer}"))
        print("           Each person must also be added as a test user in Google Cloud (Audience).")

    print("\nAI planner")
    model = os.getenv("MODEL", "anthropic:claude-haiku-5-5")
    installed: list[str] = []
    ollama = reachable("http://127.0.0.1:11434/api/tags")
    if report(ollama is not None and ollama.ok, "Ollama is running", "Install it from ollama.com and open it"):
        installed = [m["name"] for m in ollama.json().get("models", [])]
    if model.startswith("ollama:"):
        name = model.split(":", 1)[1]
        report(any(m == name or m.split(":")[0] == name for m in installed), f"AI model {name}", f"ollama pull {name}")
    else:
        report(False, f"MODEL is {model}, not a local model", "Put MODEL=ollama:qwen2.5 in .env (free, runs on your laptop)")
    embed = os.getenv("EMBED_MODEL", "nomic-embed-text")
    report(any(m.split(":")[0] == embed.split(":")[0] for m in installed), f"Note-search model {embed}", f"ollama pull {embed}")
    from . import knowledge
    report(knowledge.library_ready(), "Observing notes built", "python -m astro_copilot.build_knowledge")

    print("\nOptional extras")
    from .darkness import sky_brightness_from_map
    report(sky_brightness_from_map(30.34, 76.39) is not None, "Light-pollution map", "See README, 'Light pollution'")
    report(bool(os.getenv("WAQI_TOKEN")), "WAQI token for live smog", "aqicn.org/data-platform/token")

    print("\nEverything is ready." if not missing else f"\n{missing} item(s) missing. The home screen works without keys or AI.")


if __name__ == "__main__":
    main()
