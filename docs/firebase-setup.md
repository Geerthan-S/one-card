# Firebase phone sign-in for the citizen app

Citizens sign in with a mobile number and a 6-digit SMS code. Firebase (Google) sends the SMS and confirms the code; the
One Card server then checks Firebase's signed token against Google's public certificates (`onecard/firebase.py`).
Neither is an AI model. The admin console does not use Firebase: it is username and password only.

Without the three Firebase settings below, `/app/login` shows an error page listing what is missing, and nobody can
sign in. There is no demo mode and no fixed code.

## 1. Create the project

1. Open https://console.firebase.google.com and sign in with the Google account that should own the project.
2. Click **Create a project** (or **Add project**). Name it, for example `one-card`.
3. Google Analytics: turn it **off** (One Card does not use it). Click **Create project**, then **Continue**.

## 2. Add a Web app

1. On the project's home page, click the **Web** icon (`</>`) under "Get started by adding Firebase to your app".
2. App nickname: `one-card-web`. Leave **Firebase Hosting** unticked. Click **Register app**.
3. Firebase shows a `firebaseConfig` block. You need three of its values:
   - `apiKey` → `FIREBASE_API_KEY`
   - `authDomain` → `FIREBASE_AUTH_DOMAIN` (looks like `one-card-xxxxx.firebaseapp.com`)
   - `projectId` → `FIREBASE_PROJECT_ID`
   You can find them again later under **Project settings** (gear icon) > **General** > **Your apps**.
   The web API key is not a secret (every visitor's browser receives it); what protects it are the authorised domains,
   the SMS region policy and the quotas below.
4. Click **Continue to console**. Ignore the npm instructions: One Card loads the Firebase SDK itself.

## 3. Turn on phone sign-in

1. Left menu: **Build** > **Authentication** > **Get started**.
2. Tab **Sign-in method** > **Add new provider** > **Phone** > switch **Enable** on > **Save**.
3. Phone sign-in needs the project on the **Blaze** (pay as you go) plan to send real SMS. Click **Upgrade** at the bottom
   of the left menu and attach a billing account. Set the budget alert in step 7 straight after.

## 4. Authorised domains

**Authentication** > **Settings** > **Authorized domains**:

- Click **Add domain** and add `one-card-inky.vercel.app`.
- `localhost` is there by default. Keep it only on a development project; **remove it** from the project the live site uses.
- Remove any other domain you do not serve the app from. Vercel preview addresses are not added, so sign-in only works on
  the live address.

## 5. SMS region policy

**Authentication** > **Settings** > **SMS region policy**:

- The app accepts a number from any country (10 digits alone are taken as India). Firebase still sends SMS only to the
  regions this policy allows.
- To serve citizens in India only, choose **Allow** and select **India**. To accept numbers from other countries too,
  allow those countries as well. Each country allowed is a country where SMS can be sent at your cost, so allow only the
  ones you serve; this is the main protection against SMS-pumping fraud.

## 6. Test numbers for judges

**Authentication** > **Sign-in method** > **Phone** > **Phone numbers for testing** (expand it):

- Add a fictional number and a fixed code, for example `+91 99999 00001` with code `123456`. Firebase never sends an SMS
  to it and accepts only that code, for that number. It works on every authorised domain.
- Give judges that number and code privately; do not put them in the code, the README or a public page.
- Delete the test numbers when judging ends.

## 7. Budget alert and quotas

1. https://console.cloud.google.com/billing > your billing account > **Budgets & alerts** > **Create budget**.
2. Scope: the Firebase project. Amount: for example ₹500 a month. Alerts at 50%, 90% and 100%, emailed to the billing admins.
3. **Authentication** > **Settings** > **SMS quota** (or Usage): note the daily limit. One Card also limits sign-in calls to
   5 per 10 minutes per network address and per phone number.

## 8. Vercel settings

Vercel > the `one-card` project > **Settings** > **Environment Variables**, environment **Production**:

| Name | Value |
|---|---|
| `FIREBASE_API_KEY` | `apiKey` from step 2 |
| `FIREBASE_AUTH_DOMAIN` | `authDomain` from step 2 |
| `FIREBASE_PROJECT_ID` | `projectId` from step 2 |
| `SESSION_SECRET` | 32 or more random characters: `python3 -c "import secrets; print(secrets.token_urlsafe(48))"`. Changing it signs everyone out |
| `OFFICER_USERNAME` | The admin console username |
| `OFFICER_PASSWORD` | The admin console password, 12 or more characters |
| `PARAM_API_KEY` | The Param 2 key (unchanged) |
| `PARAM_DAILY_CAP` | `300` |
| `GROUPING_RULE` | `old` |
| `DATABASE_URL` | The Neon Postgres address (unchanged) |
| `CARTO_API_KEY` | The map tiles key (unchanged) |

Redeploy after saving. The tables and columns v2 needs are added on the first request; existing reports are kept and
marked `source = city_portal`.

## Check it

1. Open https://one-card-inky.vercel.app/app/login. It should show the phone form, not an error page.
2. Sign in with a test number from step 6. The app asks for your name once, then opens the report form.
3. If the page says sign-in is not set up, it names the missing setting.
