// The details form: asks for the location once, when the citizen taps Continue. The form is sent with or without it.
(function () {
  const $ = (id) => document.getElementById(id);
  const form = $("details");
  form.addEventListener("submit", (e) => {
    if (!navigator.geolocation) return;
    e.preventDefault();
    $("continue").disabled = true;
    $("location-status").textContent = "Asking for your location…";
    let sent = false;
    const go = () => { if (!sent) { sent = true; form.submit(); } };
    setTimeout(go, 20000);  // the browser's own timeout does not run while its question is unanswered (or never shown, in a WebView)
    navigator.geolocation.getCurrentPosition((p) => {
      $("lat").value = p.coords.latitude; $("lng").value = p.coords.longitude;
      $("accuracy").value = p.coords.accuracy; $("captured").value = p.timestamp;
      go();
    }, go, { enableHighAccuracy: true, timeout: 10000, maximumAge: 60000 });
  });
  window.addEventListener("pageshow", () => { $("continue").disabled = false; $("location-status").textContent = ""; });
})();
