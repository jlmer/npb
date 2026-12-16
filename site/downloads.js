"use strict";

const UPSTREAM = "https://github.com/N3xoX1/nxemu/commit/";
const ORDER = ["windows", "macos", "linux", "android", "source"];
const OS_NAMES = { windows: "Windows (PGO)", macos: "macOS", linux: "Linux", android: "Android" };
const FORMATS = { windows: ".zip", macos: ".dmg", linux: ".tar.gz", android: ".apk" };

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
  if (options["aria-label"]) node.setAttribute("aria-label", options["aria-label"]);
  if (options.type) node.type = options.type;
  if (options.href) {
    const url = new URL(options.href, location.href);
    if (url.protocol !== "https:") return document.createTextNode("");
    node.href = url.href;
    node.target = "_blank";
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
  if (/iphone|ipad|ipod/.test(hint) || (hint.includes("mac") && navigator.maxTouchPoints > 1)) return "";
  if (hint.includes("android")) return "android";
  if (hint.includes("win")) return "windows";
  if (hint.includes("mac")) return "macos";
  if (hint.includes("linux") || hint.includes("x11")) return "linux";
  return "";
}

function primaryLink(file) {
  return file.links.find(link => link.host === "gofile") || file.links[0];
}

function formatOf(file) {
  const name = file.name;
  return name.endsWith(".tar.gz") ? ".tar.gz" : name.endsWith(".tar.zst") ? ".tar.zst" : name.slice(name.lastIndexOf("."));
}

function copyButton(value) {
  const btn = el("button", { class: "copy-btn", type: "button", text: "Copy" });
  btn.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(value);
      btn.textContent = "Copied!";
      setTimeout(() => { btn.textContent = "Copy"; }, 1600);
    } catch {
      btn.textContent = "Failed";
    }
  });
  return btn;
}

function fileCard(file, recommended) {
  const primary = primaryLink(file);
  const note = file.download_name && file.download_name !== file.name
    ? `Zipped for 4Files: unzip to get ${formatOf(file)}`
    : "";
  const actions = el("div", { class: "actions" });
  if (primary) actions.append(el("a", { class: "button primary", href: primary.url, text: `Download · ${primary.label}` }));
  const sha = el("details", { class: "sha" },
    el("summary", { text: "SHA-256 checksum" }),
    el("div", { class: "sha-box" }, el("code", { text: file.sha256 }), copyButton(file.sha256)));
  const card = el("li", { class: recommended ? "file recommended" : "file" },
    el("div", { class: "file-title" }, icon(file.platform), el("strong", { text: file.platform === "windows" && !file.label.includes("PGO") ? `${file.label} (PGO)` : file.label })),
    el("small", { text: [formatSize(file.size), note].filter(Boolean).join(" · ") }),
    actions,
    sha);
  if (recommended) card.prepend(el("span", { class: "tag", text: "Recommended for your device" }));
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
  const meta = el("span", { class: "meta" }, `Built ${formatDate(entry.built_at)} · commit `);
  meta.append(el("a", { href: UPSTREAM + entry.upstream_commit, text: entry.upstream_commit.slice(0, 7) }));
  const list = el("ul", { class: "files" });
  for (const file of sortedFiles(entry)) list.append(fileCard(file, featured && file.platform === platform));
  return el("div", { class: ["card", featured && "featured", dev && "dev"].filter(Boolean).join(" ") },
    el("div", { class: "card-head" }, title, meta), list);
}

function menuItem(file) {
  const primary = primaryLink(file);
  const row = el("li");
  const label = file.platform === "source" ? "Source code" : (file.platform === "windows" && !file.label.includes("PGO") ? `${file.label} (PGO)` : file.label);
  const item = el("a", { class: "item", href: primary.url }, icon(file.platform), label);
  item.append(el("small", { text: [formatOf(file), formatSize(file.size)].filter(Boolean).join(" · ") }));
  row.append(item);
  return row;
}

function splitButton(entry, kind, platform) {
  const files = sortedFiles(entry);
  const match = files.find(file => file.platform === platform) || files.find(file => file.platform === "windows") || files[0];
  const primary = primaryLink(match);
  const named = OS_NAMES[match.platform] || match.label;
  const main = el("a", { class: "button main", href: primary.url },
    el("span", {}, `Download for ${named}`, el("small", { text: `${formatOf(match)} · v${entry.version}` })));
  const list = el("ul", { class: "menu-list" });
  files.forEach((file, index) => {
    const row = menuItem(file);
    if (file.platform === "source" && index > 0) row.className = "sep";
    list.append(row);
  });
  const menu = el("details", {}, el("summary", { "aria-label": `Other ${kind} builds and source code`, text: "▾" }), list);
  return el("div", { class: "split" }, main, menu);
}

function downloadBlock(kind, label, entry, platform, emptyText) {
  const block = el("div", { class: `dl ${kind}` }, el("span", { class: "dl-label", text: label }));
  if (entry && sortedFiles(entry).length) {
    block.append(splitButton(entry, kind, platform));
    block.append(el("span", { class: "dl-meta", text: `${entry.title || "NXemuPlus " + entry.version} · ${formatDate(entry.built_at)}` }));
  } else {
    block.append(el("div", { class: "split empty" }, el("span", { class: "button main", text: emptyText })));
  }
  return block;
}

function renderDownloads(data, platform) {
  const cta = document.getElementById("cta");
  cta.replaceChildren(
    downloadBlock("release", "Latest release", data.release, platform, "Release coming soon"),
    downloadBlock("nightly", "Nightly", data.daily, platform, "No nightly build yet"));
  const zipped = [data.release, data.daily].some(entry => entry && entry.files.some(
    file => file.platform === platform && file.download_name && file.download_name !== file.name));
  if (zipped) {
    cta.append(el("p", { class: "cta-note", text: `Note: for ${OS_NAMES[platform]}, 4Files stores the ${FORMATS[platform]} inside a .zip — unzip it once after downloading.` }));
  }
  cta.hidden = false;
}

document.addEventListener("click", event => {
  for (const menu of document.querySelectorAll(".split details[open]")) if (!menu.contains(event.target)) menu.open = false;
});
document.addEventListener("keydown", event => {
  if (event.key === "Escape") for (const menu of document.querySelectorAll(".split details[open]")) menu.open = false;
});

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
  }
  if (data.daily) {
    document.getElementById("dev-card").replaceChildren(
      renderEntry(data.daily, { dev: true, badge: "Nightly", warn: true }));
    document.getElementById("dev").hidden = false;
  }
  renderDownloads(data, platform || "windows");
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
  else status.textContent = "Builds are being prepared.";
}

load().catch(() => {
  document.getElementById("status").textContent = "Release information is temporarily unavailable.";
});
