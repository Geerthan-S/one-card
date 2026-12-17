// Citizen sign-in with Firebase (SMS code, invisible reCAPTCHA), and the location the citizen allows.
// The code goes from the phone to Firebase; this server only gets Firebase's signed ID token and checks it itself.
import { initializeApp } from "https://www.gstatic.com/firebasejs/13.5.1/firebase-app.js";
import { initializeAuth, inMemoryPersistence, RecaptchaVerifier, signInWithPhoneNumber }
  from "https://www.gstatic.com/firebasejs/13.5.1/firebase-auth.js";

const box = document.getElementById("otp");
const config = JSON.parse(box.dataset.config);
// Nothing of the Firebase sign-in is kept in the browser: our own session cookie is the only login.
const auth = initializeAuth(initializeApp(config), { persistence: inMemoryPersistence });
auth.useDeviceLanguage();

const $ = (id) => document.getElementById(id);
const csrf = document.querySelector('meta[name="csrf"]').content;
const RESEND_AFTER = 30;
let confirmation = null, verifier = null, phone = null, timer = null, place = null;

const MESSAGES = {
  "auth/invalid-verification-code": "That code is not right. Please check the SMS and try again.",
  "auth/code-expired": "That code has expired. Please ask for a new one.",
  "auth/too-many-requests": "Too many tries from this phone. Please wait and try again later.",
  "auth/invalid-phone-number": "Please check the number: 10 digits, or + and the country code.",
  "auth/quota-exceeded": "We cannot send more codes right now. Please try again later.",
  "auth/network-request-failed": "No connection. Please check your internet and try again.",
  "auth/captcha-check-failed": "The security check failed. Please reload the page and try again.",
};

function say(text) { $("otp-error").textContent = text || ""; }
// Our server's messages are shown as they are; Firebase's own are put in plain words.
function explain(e) {
  if (MESSAGES[e.code]) return MESSAGES[e.code];
  if (String(e.code || "").startsWith("auth/api-key") || e.code === "auth/invalid-app-credential")
    return "Sign-in is not set up correctly on this server. Please tell the municipal office.";
  return e.code ? "We could not send or check the code. Please try again." : e.message;
}
function busy(button, on) { button.disabled = on; button.setAttribute("aria-busy", on ? "true" : "false"); }

async function post(url, body) {
  const r = await fetch(url, { method: "POST", credentials: "same-origin",
    headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf }, body: JSON.stringify(body) });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || data.detail || "Something went wrong. Please try again.");
  return data;
}

function freshVerifier() {
  if (verifier) verifier.clear();
  const holder = $("recaptcha");
  holder.replaceChildren(document.createElement("div"));
  verifier = new RecaptchaVerifier(auth, holder.firstChild, { size: "invisible" });
}

function countdown() {
  let left = RESEND_AFTER;
  const resend = $("resend");
  resend.disabled = true;
  clearInterval(timer);
  const tick = () => {
    resend.textContent = left > 0 ? `Resend code in ${left} s` : "Resend code";
    if (left-- <= 0) { resend.disabled = false; clearInterval(timer); }
  };
  tick();
  timer = setInterval(tick, 1000);
}

function askLocation() {  // asked once, when the citizen taps Send OTP; signing in never waits for it or needs it
  if (place !== null || !navigator.geolocation) return;
  place = undefined;
  navigator.geolocation.getCurrentPosition(
    (p) => { place = { lat: p.coords.latitude, lng: p.coords.longitude, accuracy_m: p.coords.accuracy, captured: p.timestamp }; },
    () => {}, { enableHighAccuracy: true, timeout: 10000, maximumAge: 60000 });
}

async function send(button) {
  say("");
  askLocation();
  busy(button, true);
  try {
    phone = (await post("/api/auth/start", { phone: $("phone").value })).phone;
    freshVerifier();
    confirmation = await signInWithPhoneNumber(auth, phone, verifier);
    $("step-phone").hidden = true;
    $("step-code").hidden = false;
    $("sent-to").textContent = phone.slice(0, -8) + "xxxxxx" + phone.slice(-2);
    $("code").value = "";
    $("code").focus();
    countdown();
  } catch (e) {
    say(explain(e));
  } finally {
    busy(button, false);
  }
}

$("step-phone").addEventListener("submit", (e) => { e.preventDefault(); send($("send")); });
$("resend").addEventListener("click", () => send($("resend")));
$("change").addEventListener("click", () => {
  clearInterval(timer);
  $("step-code").hidden = true;
  $("step-phone").hidden = false;
  $("phone").focus();
});

$("step-code").addEventListener("submit", async (e) => {
  e.preventDefault();
  say("");
  const code = $("code").value.trim();
  if (!/^\d{6}$/.test(code)) { say("Please enter the 6-digit code from the SMS."); return; }
  const button = $("verify");
  busy(button, true);
  try {
    const result = await confirmation.confirm(code);
    const token = await result.user.getIdToken();
    const done = await post(box.dataset.verify, { id_token: token, next: box.dataset.next, location: place || null });
    await auth.signOut();
    location.assign(done.next);
  } catch (err) {
    say(explain(err));
    busy(button, false);
  }
});
