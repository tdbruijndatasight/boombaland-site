/* Multiplayer invites: https://www.boombaland.com/join/CODE. With the game installed the phone opens it straight away (iOS
   associated domains, Android App Links). Without it, GitHub Pages serves 404.html for /join/CODE: this script sends that
   to /join/?code=CODE, where the page shows the code, an Open button (boombaland://join/CODE) and the store links.
   A room code is 6 letters or digits (RoomCode.Normalize in the game). */
(function () {
  var m = location.pathname.match(/^\/join\/([A-Za-z0-9]{6})\/?$/);
  if (m) { location.replace("/join/?code=" + m[1].toUpperCase()); return; }
  var box = document.getElementById("join-code");
  if (!box) return;
  var code = (new URLSearchParams(location.search).get("code") || "").toUpperCase();
  if (!/^[A-Z0-9]{6}$/.test(code)) return;
  box.textContent = code;
  document.getElementById("join-with-code").hidden = false;
  document.getElementById("join-no-code").hidden = true;
  var open = document.getElementById("join-open");
  open.href = "boombaland://join/" + code;
})();
