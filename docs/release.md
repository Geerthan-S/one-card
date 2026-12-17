# Releasing One Card for the judges

One Card is a **web application**. Judges open it in a browser; nothing has to be installed:

- Citizen app: https://one-card-inky.vercel.app/app
- Admin console: https://one-card-inky.vercel.app/console

The **Android app (APK) is optional**. It is a thin wrapper that opens the same web app at `/app`. It contains no
copy of the app, no keys and no extra features, so whatever is live on the site is what the APK shows.

Nothing below has been run yet. Each step says who does it.

## 1. Put v2 on the live site (Vercel)

The site deploys itself from `main`. The v2 work is on branch `ui-bharatgen-style`.

1. Vercel > the one-card project > **Settings** > **Environment Variables**: set the v2 values listed in
   [firebase-setup.md](firebase-setup.md) in step 8, "Vercel settings" (`FIREBASE_API_KEY`, `FIREBASE_AUTH_DOMAIN`,
   `FIREBASE_PROJECT_ID`, `SESSION_SECRET`, `OFFICER_USERNAME`, `OFFICER_PASSWORD`, and the existing ones).
2. Merge and push (from the repo, on your Mac):

   ```bash
   git switch main
   git merge --no-ff ui-bharatgen-style
   git push origin main
   ```

3. Wait for the Vercel deployment to finish, then open https://one-card-inky.vercel.app. Check that the front page
   says "One Card is a web application", that `/app/login` shows the phone form and that `/console` asks for the
   admin username and password.

## 2. Firebase (citizen sign-in), in the Firebase console

The APK opens the site at its normal address, so the page inside the app is on the same domain as in a browser.
No new domain is needed for the APK.

1. **Authentication** > **Settings** > **Authorized domains**: check that `one-card-inky.vercel.app` is listed
   (step 4 of [firebase-setup.md](firebase-setup.md)).
2. Sign in once in a phone browser with a test number to confirm the reCAPTCHA check loads, before testing the APK.

## 3. Build the APK and publish it as a GitHub Release

The workflow `.github/workflows/apk.yml` builds the APK on GitHub's computers. You need no Android tools.

1. Push the branch first (step 1), so the workflow file is on GitHub.
2. GitHub > **Releases** > **Draft a new release**.
   - **Choose a tag**: type `v2.0.0` > **Create new tag on publish**. **Target**: `main`.
   - Title: `One Card v2.0.0`. Text: "One Card is a web app: open https://one-card-inky.vercel.app/app. The APK is
     optional and opens the same web app."
   - Click **Publish release**.
3. GitHub > **Actions** > **Android APK**: a run starts for the release. When it is green (about 5 to 10 minutes),
   the release has the file **one-card.apk**.
4. The download link on the front page and in the README is
   https://github.com/Geerthan-S/one-card/releases/latest/download/one-card.apk. It always points at the newest
   release that is not a draft or pre-release, so it works from step 3 on.

If the run fails: open it, read the red step, fix, then on the release page click **Edit** > **Update release**,
or run **Actions** > **Android APK** > **Run workflow** (that keeps the APK as a run artifact for 30 days but does
not attach it to a release).

## 4. Install and test on an Android phone

1. On the phone, open the download link. Android asks to allow installs from this source (Chrome or Files):
   allow it once, then tap **Install**. Play Protect may say the app is unknown; choose to install anyway.
2. Open **One Card**. It should show the citizen app sign-in page.
3. Check, in this order:
   - **Sign-in**: enter a phone number and tap Send OTP. Android asks for location (allow or deny, both must work),
     the reCAPTCHA check runs, an SMS code arrives, and the code signs you in.
   - **Location**: on Report a problem, tap Use my location. Android asks once; the area is filled in.
   - **Links out**: a link to another site (for example the map credits) opens in the phone's browser, not inside
     the app.

## How the wrapper is set up

- `apk/capacitor.config.json`: the page the app opens (`server.url`, `https://one-card-inky.vercel.app/app`) and
  the hosts that stay inside the app. Those are only the reCAPTCHA and Firebase sign-in hosts
  (`www.google.com`, `recaptcha.google.com`, `*.firebaseapp.com`, `*.web.app`). Capacitor opens every other host
  in the phone's browser.
- `.github/workflows/apk.yml`: makes the Android project fresh in each run (`npx cap add android`), adds the two
  location permissions to `AndroidManifest.xml`, builds it and attaches `one-card.apk` to the release.
  Capacitor's WebView shows Android's own location prompt when the page asks for location.
- `apk/www/index.html`: shown only if the phone cannot reach the site.

## Limits

- Debug build: GitHub signs it with a new throwaway key each run. To install a newer APK over an older one,
  uninstall the old one first. Fine for judging; not for the Play Store.
- It needs the internet, because it shows the live site.
- A link to `www.google.com` opens inside the app (that host must stay inside for reCAPTCHA). Every other site
  opens in the browser.
