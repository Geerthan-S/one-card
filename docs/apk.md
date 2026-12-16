# One Card Android app (debug APK)

The Android app is a thin Capacitor wrapper. It opens the deployed One Card site
(`https://one-card-inky.vercel.app` by default), so every page, the officer login
and the Param 2 calls all run on the site, not in the app. The app adds no model
call and holds no keys.

## Where the files are

- `apk/package.json`: Capacitor packages.
- `apk/capacitor.config.json`: app name, app id and the site address (`server.url`).
- `apk/www/index.html`: a fallback page shown only if the site can't be reached.
- `.github/workflows/apk.yml`: builds the APK on GitHub's computers.

The Android project folder is made fresh in each build (`npx cap add android`), so it is not kept in git.

## How it is built

Every push to branch `cloud-apk` runs the **Android APK** workflow. It installs
Capacitor, makes the Android project, and runs `./gradlew assembleDebug`.
The APK is saved on the run page as the artifact **one-card-debug-apk** for 30 days.

To point the app at another address without changing files: Actions >
Android APK > Run workflow, choose branch `cloud-apk`, and type the new
`https://` address in `site_url`.

## Installing it on an Android phone

1. Open the latest **Android APK** run on GitHub (Actions tab) and download
   **one-card-debug-apk** at the bottom. It comes as a zip.
2. Unzip it and move `one-card-debug.apk` to the phone.
3. Open the file on the phone. Android asks to allow installs from that app
   (Files or Chrome); allow it once, then tap Install.
4. Play Protect may warn that the app is unknown. That is expected for a debug
   build; choose to install anyway.

## Limits

- Debug build, signed with a throwaway debug key. Fine for the demo, not for the Play Store.
- The app needs the internet, because it shows the live site.
- If the site isn't live, the app shows the site's error page.
