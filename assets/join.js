/* Multiplayer invites: https://www.boombaland.com/join/CODE (a friends room) and /f/CODE (a friend link, the game's
   INVITE FROM PHONE). With the game installed the phone opens it straight away (iOS associated domains, Android App Links).
   Without it, GitHub Pages serves 404.html for those paths: this script sends them to /join/?code=CODE or /f/?code=CODE,
   where the page shows the store badges and an Open button (boombaland://join/CODE, boombaland://f/CODE).
   A room code is 6 letters or digits (RoomCode.Normalize in the game); a friend code 8 of 23456789BCDFGHJKLMNPQRSTVWXZ
   (FriendCode in the game). */
(function () {
  var room = location.pathname.match(/^\/join\/([A-Za-z0-9]{6})\/?$/);
  if (room) { location.replace("/join/?code=" + room[1].toUpperCase()); return; }
  var friend = location.pathname.match(/^\/f\/([2-9B-DF-HJ-NP-TV-Zb-df-hj-np-tv-z]{8})\/?$/);
  if (friend) { location.replace("/f/?code=" + friend[1].toUpperCase()); return; }
  var code = (new URLSearchParams(location.search).get("code") || "").toUpperCase();
  var box = document.getElementById("join-code");
  if (box && /^[A-Z0-9]{6}$/.test(code)) {
    box.textContent = code;
    document.getElementById("join-with-code").hidden = false;
    document.getElementById("join-no-code").hidden = true;
    document.getElementById("join-open").href = "boombaland://join/" + code;
  }
  var open = document.getElementById("friend-open");
  if (open && /^[2-9BCDFGHJKLMNPQRSTVWXZ]{8}$/.test(code)) {
    open.href = "boombaland://f/" + code;
    document.getElementById("friend-with-code").hidden = false;
  }
})();
