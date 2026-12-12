"use strict";

const UPSTREAM = "https://github.com/N3xoX1/nxemu/commit/";
const ORDER = ["windows", "macos", "linux", "android", "source"];
const OS_NAMES = { windows: "Windows", macos: "macOS", linux: "Linux", android: "Android" };
const FORMATS = { windows: ".zip", macos: ".dmg", linux: ".tar.gz", android: ".apk" };

// Constant, trusted markup: simple outline icons, one per platform.
const ICONS = {
  windows: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/></svg>',
  macos: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><rect x="5" y="5" width="14" height="10" rx="1.5"/><path d="M2.5 19h19l-1.6-4H4.1z"/></svg>',
  linux: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="16" rx="2"/><path d="m7 9 3 3-3 3M12.5 15H17"/></svg>',
  android: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><rect x="7" y="2.5" width="10" height="19" rx="2.2"/><path d="M11 18.5h2"/></svg>',
  source: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="m8.5 7-5 5 5 5M15.5 7l5 5-5 5M13.5 5l-3 14"/></svg>',
};

function el(tag, options = {}, ...children) {
  const node = document.createElement(tag);
  if (options.class) node.className = options.class;
  if (options.text) node.textContent = options.text;
  if (options.href) {
    // Only ever link to https targets from the data file.
    const url = new URL(options.href, location.href);
    if (url.protocol !== "https:") return document.createTextNode("");
    node.href = url.href;
    node.rel = "noopener noreferrer";
  }
  node.append(...children);
  return node;
}

function icon(platform) {
  const holder = el("span");
  holder.innerHTML = ICONS[platform] || ICONS.source;
  return holder.firstChild;
}

function formatSize(bytes) {
  if (!bytes) return "";
  const units = ["B", "KB", "MB", "GB"];
  let value = bytes, unit = 0;
  while (value >= 1024 && unit < units.length - 1) { value /= 1024; unit += 1; }
  return `${value.toFixed(unit > 1 ? 1 : 0)} ${units[unit]}`;
}

function formatDate(text) {
  const date = new Date(text);
  return Number.isNaN(date.getTime())
    ? ""
    : date.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

function detectPlatform() {
  const hint = `${navigator.userAgentData?.platform || ""} ${navigator.userAgent}`.toLowerCase();
  if (hint.includes("android")) return "android";
  if (hint.includes("win")) return "windows";
  if (hint.includes("mac")) return "macos";
  if (hint.includes("linux") || hint.includes("x11")) return "linux";
  return "";
}

function primaryLink(file) {
  return file.links.find(link => link.host === "4files") || file.links[0];
}

function fileCard(file, recommended) {
  const primary = primaryLink(file);
  const mirrors = file.links.filter(link => link !== primary);
  const note = file.download_name && file.download_name !== file.name
    ? `Zipped: unzip it to get ${file.name}`
    : "";
  const actions = el("div", { class: "actions" });
  if (primary) actions.append(el("a", { class: "button primary", href: primary.url, text: `Download · ${primary.label}` }));
  for (const mirror of mirrors) actions.append(el("a", { class: "button small", href: mirror.url, text: `${mirror.label} (backup)` }));
  if (file.torrent) actions.append(el("a", { class: "button small", href: file.torrent, text: "Torrent" }));
  const card = el("li", { class: recommended ? "file recommended" : "file" },
    el("div", { class: "file-title" }, icon(file.platform), el("strong", { text: file.label })),
    el("small", { text: [formatSize(file.size), note].filter(Boolean).join(" · ") }),
    actions,
    el("details", { class: "sha" }, el("summary", { text: "SHA-256" }), el("code", { text: file.sha256 })));
  if (recommended) card.prepend(el("span", { class: "tag", text: "For your device" }));
  return card;
}

function sortedFiles(entry) {
  return [...entry.files]
    .filter(file => file.links.length)
    .sort((a, b) => ORDER.indexOf(a.platform) - ORDER.indexOf(b.platform));
}

function renderEntry(entry, { featured = false, dev = false, badge = "", warn = false, platform = "" } = {}) {
  const title = el("h3");
  title.append(entry.title || `NXemuPlus ${entry.version}`);
  if (badge) title.append(el("span", { class: warn ? "pill warn" : "pill", text: badge }));
  const meta = el("span", { class: "meta" }, `Built ${formatDate(entry.built_at)} · upstream `);
  meta.append(el("a", { href: UPSTREAM + entry.upstream_commit, text: entry.upstream_commit.slice(0, 7) }));
  const list = el("ul", { class: "files" });
  for (const file of sortedFiles(entry)) list.append(fileCard(file, featured && file.platform === platform));
  return el("div", { class: ["card", featured && "featured", dev && "dev"].filter(Boolean).join(" ") },
    el("div", { class: "card-head" }, title, meta), list);
}

function renderCta(entry, label, platform) {
  const cta = document.getElementById("cta");
  const files = sortedFiles(entry);
  const match = files.find(file => file.platform === platform);
  cta.replaceChildren();
  if (match && primaryLink(match)) {
    cta.append(el("a", { class: "button primary big", href: primaryLink(match).url,
      text: `Download for ${OS_NAMES[platform]} (${FORMATS[platform]}) · v${entry.version}` }));
    cta.append(el("a", { class: "button big", href: "#release", text: "All platforms" }));
    const raw = match.links.find(link => link.host !== "4files");
    if (match.download_name && match.download_name !== match.name) {
      cta.append(el("p", { class: "cta-note", text: raw
        ? `4Files stores it inside a .zip: unzip it to get the ${FORMATS[platform]} file. The ${raw.label} backup serves the ${FORMATS[platform]} directly.`
        : `4Files stores it inside a .zip: unzip it to get the ${FORMATS[platform]} file.` }));
    }
  } else if (files.length) {
    cta.append(el("a", { class: "button primary big", href: "#release", text: `Download v${entry.version}` }));
  }
  cta.append(el("span", { class: "pill", text: label }));
  cta.hidden = false;
}

async function load() {
  const response = await fetch("data.json", { cache: "no-cache" });
  if (!response.ok) throw new Error("Release data unavailable");
  const data = await response.json();
  const status = document.getElementById("status");
  const platform = detectPlatform();

  if (data.release) {
    document.getElementById("release-card").replaceChildren(
      renderEntry(data.release, { featured: true, badge: "Release", platform }));
    document.getElementById("release").hidden = false;
    renderCta(data.release, "Latest release", platform);
  }
  if (data.daily) {
    document.getElementById("dev-card").replaceChildren(
      renderEntry(data.daily, { dev: true, badge: "Dev build", warn: true }));
    document.getElementById("dev").hidden = false;
    if (!data.release) renderCta(data.daily, "Dev build", platform);
  }
  if (data.history.length) {
    const history = document.getElementById("history");
    for (const entry of data.history) {
      const details = el("details", {}, el("summary", { text: `v${entry.version} · ${formatDate(entry.built_at)}` }));
      details.append(renderEntry(entry));
      history.append(details);
    }
    document.getElementById("previous").hidden = false;
  }
  if (data.release || data.daily) status.hidden = true;
  else status.textContent = "The first build is being prepared.";
}

load().catch(() => {
  document.getElementById("status").textContent = "Release information is temporarily unavailable.";
});
