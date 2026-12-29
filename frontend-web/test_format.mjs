import assert from "node:assert/strict";
import { categoryOf, extractExt, formatEta, formatSize, isRiskyFile } from "./js/format.js";
import { TRANSLATIONS, t } from "./js/i18n.js";

assert.equal(extractExt("exe"), "");
assert.equal(extractExt("pdf"), "");
assert.equal(extractExt("setup.EXE"), "exe");
assert.equal(extractExt(".hidden"), "");
assert.equal(isRiskyFile("exe"), false);
assert.equal(isRiskyFile("installer.msi"), true);
assert.equal(isRiskyFile("archive.iso"), true);
assert.equal(categoryOf({ Name: "movie.mkv" }), "Videos");
assert.equal(categoryOf({ Name: "pdf" }), "Other");
assert.equal(formatSize(-1), "?");
assert.equal(formatSize(1536), "1.5 KB");
assert.equal(formatEta(0), "1 s");
assert.equal(formatEta(125), "3 min");

// Verify Arabic RTL and English LTR localization
assert.equal(TRANSLATIONS.ar.dir, "rtl");
assert.equal(TRANSLATIONS.en.dir, "ltr");
assert.equal(t("ar", "addUrl"), "إضافة رابط");
assert.equal(t("en", "addUrl"), "Add URL");

console.log("JavaScript unit tests (format + i18n) passed.");
