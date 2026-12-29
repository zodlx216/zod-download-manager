import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const require = createRequire(import.meta.url);
const helpers = require(path.join(__dirname, "shared", "helpers.js"));

// 1. Unit tests for pure helpers
assert.equal(helpers.extractExtFromUrl("https://example.com/files/archive.tar.gz?token=1", ""), "gz");
assert.equal(helpers.extractExtFromUrl("https://example.com/dl", "installer.EXE"), "exe");
assert.equal(helpers.extractExtFromUrl("https://example.com/noext", ""), "");

assert.equal(helpers.isExcludedDomain("https://dl.google.com/a.zip", "google.com, github.com"), true);
assert.equal(helpers.isExcludedDomain("https://google.com/a.zip", "google.com"), true);
assert.equal(helpers.isExcludedDomain("https://notgoogle.com/a.zip", "google.com"), false);
assert.equal(helpers.isExcludedDomain("https://example.com/a.zip", ""), false);

assert.equal(helpers.matchesExtensionFilter("https://x.io/app.zip", "", "zip, iso"), true);
assert.equal(helpers.matchesExtensionFilter("https://x.io/app.zip", "", ".ZIP"), true);
assert.equal(helpers.matchesExtensionFilter("https://x.io/app.png", "", "zip, iso"), false);
assert.equal(helpers.matchesExtensionFilter("https://x.io/app.png", "", ""), true);

assert.equal(
  helpers.formatCookieHeader([
    { name: "sid", value: "abc" },
    { name: "csrf", value: "123" },
    { name: "", value: "ignored" },
  ]),
  "sid=abc; csrf=123"
);
assert.equal(helpers.formatCookieHeader([]), "");

assert.equal(helpers.formatBytes(0), "0 B");
assert.equal(helpers.formatBytes(1536), "1.5 KB");
assert.equal(helpers.formatBytes(1024 * 1024 * 2), "2.0 MB");
assert.equal(helpers.formatBytes(-1), "?");

const grabbed = helpers.filterDownloadableLinks([
  "https://cdn.example.com/video.mp4",
  "https://cdn.example.com/video.mp4",
  "https://example.com/about.html",
  "javascript:void(0)",
  "magnet:?xt=urn:btih:ABCDEF123456",
  "ftp://mirror.example.org/ubuntu.iso",
  "https://cdn.example.com/file.zip?dl=1",
]);
assert.deepEqual(grabbed, [
  "https://cdn.example.com/video.mp4",
  "magnet:?xt=urn:btih:ABCDEF123456",
  "ftp://mirror.example.org/ubuntu.iso",
  "https://cdn.example.com/file.zip?dl=1",
]);

// 2. Validate Chrome & Firefox manifests and synced assets
const sharedFiles = ["helpers.js", "background.js", "popup.html", "popup.css", "popup.js"];
const iconFiles = ["icons/icon16.png", "icons/icon48.png", "icons/icon128.png"];

for (const browserName of ["chrome", "firefox"]) {
  const dir = path.join(__dirname, browserName);
  const manifestPath = path.join(dir, "manifest.json");
  assert.ok(fs.existsSync(manifestPath), `${browserName} manifest.json missing`);
  const m = JSON.parse(fs.readFileSync(manifestPath, "utf8"));
  assert.equal(m.manifest_version, 3, `${browserName} must be MV3`);
  assert.equal(m.action.default_popup, "popup.html");
  assert.ok(m.permissions.includes("nativeMessaging"), `${browserName} needs nativeMessaging`);
  assert.ok(m.permissions.includes("downloads"), `${browserName} needs downloads`);
  assert.ok(m.permissions.includes("cookies"), `${browserName} needs cookies`);
  assert.ok(m.permissions.includes("scripting"), `${browserName} needs scripting`);

  if (browserName === "chrome") {
    assert.equal(m.background.service_worker, "background.js");
  } else {
    assert.deepEqual(m.background.scripts, ["helpers.js", "background.js"]);
    assert.equal(m.browser_specific_settings.gecko.id, "zdm-connector@zod-software.local");
  }

  for (const rel of [...sharedFiles, ...iconFiles]) {
    const full = path.join(dir, rel);
    assert.ok(fs.existsSync(full), `${browserName} missing required file: ${rel}`);
    assert.ok(fs.statSync(full).size > 0, `${browserName} file is empty: ${rel}`);
  }
}

import crypto from "node:crypto";

// 3. Validate Chrome & Firefox native messaging manifests match exact extension IDs
const repoRoot = path.resolve(__dirname, "..");

const chromeManifest = JSON.parse(
  fs.readFileSync(path.join(__dirname, "chrome", "manifest.json"), "utf8")
);
assert.ok(chromeManifest.key, "Chrome manifest must include deterministic public key");
const digest = crypto.createHash("sha256").update(Buffer.from(chromeManifest.key, "base64")).digest();
let expectedChromeId = "";
for (let i = 0; i < 16; i++) {
  expectedChromeId += String.fromCharCode(97 + (digest[i] >> 4));
  expectedChromeId += String.fromCharCode(97 + (digest[i] & 0x0f));
}
const expectedChromeOrigin = `chrome-extension://${expectedChromeId}/`;

for (const nmRel of [
  "native-messaging/com.zod.zdm.json",
  "installer/linux/com.zod.zdm.linux.json",
]) {
  const nm = JSON.parse(fs.readFileSync(path.join(repoRoot, nmRel), "utf8"));
  assert.equal(nm.name, "com.zod.zdm");
  assert.equal(nm.type, "stdio");
  assert.ok(
    Array.isArray(nm.allowed_origins) && nm.allowed_origins.includes(expectedChromeOrigin),
    `${nmRel} must allow deterministic Chrome origin ${expectedChromeOrigin}`
  );
}

const geckoId = JSON.parse(
  fs.readFileSync(path.join(__dirname, "firefox", "manifest.json"), "utf8")
).browser_specific_settings.gecko.id;

for (const nmRel of [
  "native-messaging/com.zod.zdm.firefox.json",
  "installer/linux/com.zod.zdm.firefox.linux.json",
]) {
  const nm = JSON.parse(fs.readFileSync(path.join(repoRoot, nmRel), "utf8"));
  assert.equal(nm.name, "com.zod.zdm");
  assert.equal(nm.type, "stdio");
  assert.ok(
    Array.isArray(nm.allowed_extensions) && nm.allowed_extensions.includes(geckoId),
    `${nmRel} must allow Firefox gecko ID ${geckoId}`
  );
}

console.log(`[ZDM Extensions] All unit tests, Chrome MV3 (${expectedChromeId}) & Firefox MV3 (${geckoId}) checks PASSED!`);
