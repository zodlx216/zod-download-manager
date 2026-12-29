// ZDM Browser Extension 2.0 — Popup Configuration Script

const autoCapture = document.getElementById("autoCapture");
const minSizeMB = document.getElementById("minSizeMB");
const excludedDomains = document.getElementById("excludedDomains");
const hostInput = document.getElementById("host");
const tokenInput = document.getElementById("token");
const nativeStatus = document.getElementById("nativeStatus");
const msg = document.getElementById("msg");

chrome.storage.local.get(
  ["autoCapture", "minSizeMB", "excludedDomains", "zdmHost", "zdmToken"],
  (cfg) => {
    autoCapture.checked = Boolean(cfg.autoCapture);
    minSizeMB.value = cfg.minSizeMB ?? 1;
    excludedDomains.value = cfg.excludedDomains || "";
    if (cfg.zdmHost) hostInput.value = cfg.zdmHost;
    if (cfg.zdmToken) tokenInput.value = cfg.zdmToken;
  }
);

chrome.runtime.sendNativeMessage("com.zod.zdm", { action: "state" }, (reply) => {
  if (chrome.runtime.lastError || !reply || !reply.ok) {
    nativeStatus.style.color = "#ffd38a";
    nativeStatus.textContent = "Native Host: not connected (using fallback token if set)";
  } else {
    nativeStatus.style.color = "#7ef2c0";
    nativeStatus.textContent = "Native Host: connected automatically ✓";
  }
});

document.getElementById("save").onclick = async () => {
  const zdmHost = hostInput.value.trim();
  if (zdmHost && !zdmHost.startsWith("127.0.0.1:")) {
    msg.style.color = "#ff8fb8";
    msg.textContent = "Fallback host must start with 127.0.0.1:";
    return;
  }
  await chrome.storage.local.set({
    autoCapture: autoCapture.checked,
    minSizeMB: Math.max(0, Number(minSizeMB.value || 0)),
    excludedDomains: excludedDomains.value.trim(),
    zdmHost,
    zdmToken: tokenInput.value.trim(),
  });
  msg.style.color = "#7ef2c0";
  msg.textContent = "Extension settings saved.";
};
