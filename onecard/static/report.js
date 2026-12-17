// The report form: location only when the citizen asks, a pin they can move, a check for the same problem, smaller photos.
(function () {
  const $ = (id) => document.getElementById(id);
  const form = $("report"), mapBox = $("pin-map");
  const centres = JSON.parse(mapBox.dataset.centres);
  const csrf = document.querySelector('meta[name="csrf"]').content;
  let map = null, pin = null, checked = false;

  function status(text) { $("location-status").textContent = text; }

  function nearestWard(lat, lng) {  // the ward whose centre is closest, if within 5 km
    let best = null, bestKm = 5;
    for (const [name, [a, b]] of Object.entries(centres)) {
      const km = Math.hypot((a - lat) * 111, (b - lng) * 111 * Math.cos(lat * Math.PI / 180));
      if (km < bestKm) { best = name; bestKm = km; }
    }
    return best;
  }

  function place(lat, lng, accuracy, at) {
    $("lat").value = lat.toFixed(6); $("lng").value = lng.toFixed(6);
    $("accuracy").value = accuracy == null ? "" : Math.round(accuracy);
    $("captured").value = at || Date.now();
    const ward = nearestWard(lat, lng);
    if (ward) $("area").value = ward;
    showMap(lat, lng);
  }

  function showMap(lat, lng) {
    mapBox.hidden = false;
    if (!map) {
      map = L.map(mapBox).setView([lat, lng], 16);
      L.tileLayer("https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png?key={key}",
        { key: encodeURIComponent(mapBox.dataset.carto), subdomains: "abcd", maxZoom: 19,
          attribution: "&copy; OpenStreetMap contributors &copy; CARTO" }).addTo(map);
      const icon = L.divIcon({ className: "pin", html: "<span></span>", iconSize: [30, 30], iconAnchor: [15, 30] });
      pin = L.marker([lat, lng], { icon, draggable: true, keyboard: true, title: "Drag to the exact spot" }).addTo(map);
      pin.on("dragend", () => {  // a moved pin is the citizen's own correction: no GPS accuracy any more
        const p = pin.getLatLng();
        place(p.lat, p.lng, null);
        status("Pin moved. Thank you.");
      });
      map.on("click", (e) => { pin.setLatLng(e.latlng); place(e.latlng.lat, e.latlng.lng, null); });
    } else {
      pin.setLatLng([lat, lng]);
      map.setView([lat, lng]);
    }
  }

  $("locate").addEventListener("click", () => {
    if (!navigator.geolocation) { status("This phone cannot share its location. Drop a pin or choose your area."); return; }
    status("Finding you…");
    navigator.geolocation.getCurrentPosition(
      (p) => { place(p.coords.latitude, p.coords.longitude, p.coords.accuracy, p.timestamp);
               status(`Found, within about ${Math.round(p.coords.accuracy)} m. Drag the pin if it is not exact.`); },
      () => status("No location. That is fine: drop a pin on the map or choose your area below."),
      { enableHighAccuracy: true, timeout: 10000, maximumAge: 0 });
  });

  $("drop").addEventListener("click", () => {
    const ward = centres[$("area").value] || [12.9716, 77.5946];
    place(ward[0], ward[1], null);
    status("Drag the pin, or tap the map, to the exact spot.");
  });

  async function shrinkPhoto() {  // phones take large photos; the server takes up to 4 MB
    const input = $("photo"), file = input.files[0];
    if (!file || file.size < 1500000 || !window.DataTransfer) return;
    try {
      const img = await createImageBitmap(file);
      const scale = Math.min(1, 1600 / Math.max(img.width, img.height));
      const canvas = document.createElement("canvas");
      canvas.width = Math.round(img.width * scale); canvas.height = Math.round(img.height * scale);
      canvas.getContext("2d").drawImage(img, 0, 0, canvas.width, canvas.height);
      const blob = await new Promise((ok) => canvas.toBlob(ok, "image/jpeg", 0.85));
      const list = new DataTransfer();
      list.items.add(new File([blob], "photo.jpg", { type: "image/jpeg" }));
      input.files = list.files;
    } catch (e) { /* send the original; the server checks its size */ }
  }

  async function send() {
    $("send").disabled = true;
    await shrinkPhoto();
    form.submit();
  }

  form.addEventListener("submit", async (e) => {
    if (checked) return;
    e.preventDefault();
    if (!form.reportValidity()) return;
    $("send").disabled = true;
    try {
      const r = await fetch("/app/report/check", { method: "POST", credentials: "same-origin",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
        body: JSON.stringify({ text: $("text").value, area: $("area").value }) });
      const data = await r.json();
      if (r.ok && data.match) {
        const m = data.match;
        const others = m.supporters - m.backed;
        $("match-text").textContent = `${m.reports} ${m.reports === 1 ? "report" : "reports"} in ${m.area}` +
          (others ? `, and ${others} more ${others === 1 ? "person" : "people"} added their voice` : "") +
          `. Status: ${m.status}. ${m.department ? "Sent to " + m.department : "An admin will check this"}.` +
          (m.backed ? " You have already added your voice to it." : "");
        $("match-card").value = m.id;
        $("match").hidden = false;
        $("match").focus();
        $("send").disabled = false;
        return;
      }
    } catch (err) { /* the check is a help, not a gate: send anyway */ }
    checked = true;
    send();
  });

  $("separate").addEventListener("click", () => { checked = true; $("match").hidden = true; send(); });
})();
