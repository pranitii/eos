# Turn on "Sign in with Google" (about 10 minutes, free)

Google needs to know which app is asking, so you register Eos once. Until you do, the
Google button stays hidden and username sign-in works as before. Google sometimes renames
its buttons, so yours may look slightly different.

## 1. Register Eos with Google
1. Open **https://console.cloud.google.com** and sign in. Accept the terms if you agree to them. You don't need billing.
2. At the top, click the **project box → New project**. Name it `Eos Stargazing` (4 letters or more) → **Create**, then select it.
3. Open **https://console.cloud.google.com/auth/overview** → **Get started**:
   - App name: `Eos`. Support email: yours.
   - Audience: **External**.
   - Contact email: yours. Agree to the policy if you're happy with it → **Create**.
4. Go to **Audience → Test users → Add users**. Add your own Gmail, and any teammate who will sign in (ask them first).
5. Go to **Clients → Create client**:
   - Application type: **Web application**. Name: `Eos`.
   - Leave "Authorized JavaScript origins" empty.
   - Under **Authorized redirect URIs**, click **Add URI** and paste exactly this:
     ```
     http://127.0.0.1:8000/api/account/google/callback
     ```
   - Click **Create**. Keep the window open: it shows a **Client ID** and a **Client secret**.

## 2. Give the two keys to Eos
1. In the Eos folder, open `.env`: `notepad .env` on Windows, `nano .env` on a Mac.
2. Add these two lines at the end, with your own values and no quotes:
   ```
   GOOGLE_CLIENT_ID=paste the client ID
   GOOGLE_CLIENT_SECRET=paste the client secret
   ```
3. Save with **Ctrl + S** (nano: **Ctrl + O**, Enter, then **Ctrl + X**). **Never share the secret**: not in chat, a screenshot, the report or GitHub. (`.env` is already kept out of git.)

## 3. Try it
1. Restart Eos (**Ctrl + C**, then run it again) and open **http://127.0.0.1:8000**.
2. **Settings → Sign in or create an account → Sign in with Google.**
3. Choose your account. Eos asks only for your name and profile, never your email or password. If Google says the app isn't verified, that's your own test app: continue.

## If something goes wrong
| You see | Fix |
|---|---|
| No Google button | One of the two lines in `.env` is missing, or Eos wasn't restarted |
| `redirect_uri_mismatch` | The address in step 1.5 must match exactly (http, 127.0.0.1, no slash at the end) |
| `access_denied`, "has not completed verification" | Add that Gmail under Test users |
| "Google sign-in didn't work" | Look in the window Eos runs in. `invalid_client` means the ID or secret was pasted wrong |

If you ever put Eos online, add `EOS_URL=https://your-address` to `.env` and register that address's callback too.
