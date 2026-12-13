// node --test tools/test_play_redirect.mjs   The /play page's store links (backlog 1212 item 11): ?src= becomes the
// Play referrer and the App Store ct; the App Store pt is added only once PT is filled in (empty until the owner sends it).
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const html = readFileSync(new URL("../play/index.html", import.meta.url), "utf8");
const script = /<script>\s*(\(function \(\) \{[\s\S]*?\}\)\(\);)\s*<\/script>/.exec(html)[1];

function run(search, ua, pt) {
  const code = pt === undefined ? script : script.replace('var PT = "";', `var PT = ${JSON.stringify(pt)};`);
  assert.ok(pt === undefined || code !== script, "PT line found");
  const ctx = { location: { search, replace(u) { ctx.went = u; } }, navigator: { userAgent: ua, maxTouchPoints: 5 }, window: {} };
  vm.runInNewContext(code, ctx);
  return ctx;
}
const IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X)";
const ANDROID = "Mozilla/5.0 (Linux; Android 14; Pixel 7)";

test("PT is empty today: the App Store link carries ct only", () => {
  assert.match(html, /var PT = "";/);
  assert.equal(run("?src=yt", IPHONE).went, "https://apps.apple.com/app/id6821619320?ct=youtube&mt=8");
});

test("with a pt, the App Store link carries pt then ct", () => {
  assert.equal(run("?src=ig", IPHONE, "123456").went, "https://apps.apple.com/app/id6821619320?pt=123456&ct=instagram&mt=8");
});

test("no source: plain store links, pt or not", () => {
  assert.equal(run("", IPHONE, "123456").went, "https://apps.apple.com/app/id6821619320");
  assert.equal(run("", ANDROID).went, "https://play.google.com/store/apps/details?id=com.datasight.boomworld");
});

test("Android gets the Play referrer and never the pt", () => {
  const go = run("?src=tt", ANDROID, "123456").went;
  assert.equal(go, "https://play.google.com/store/apps/details?id=com.datasight.boomworld&referrer=" +
    encodeURIComponent("utm_source=tiktok&utm_medium=social&utm_campaign=profile"));
});
