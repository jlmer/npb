"use strict";

const UPSTREAM = "https://github.com/N3xoX1/nxemu/commit/";
const ORDER = ["windows", "macos", "linux", "android", "source"];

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

function fileCard(file) {
  const fourFiles = file.links.find(link => link.host === "4files");
  const mirrors = file.links.filter(link => link !== fourFiles);
  const primary = fourFiles || mirrors.shift();
  const note = file.download_name && file.download_name !== file.name
    ? `Zipped as ${file.download_name}; unzip to get ${file.name}.`
    : "";
  const actions = el("div", { class: "actions" });
  if (primary) actions.append(el("a", { class: "button primary", href: primary.url, text: `Download · ${primary.label}` }));
  for (const mirror of mirrors) actions.append(el("a", { class: "button", href: mirror.url, text: `${mirror.label} (backup)` }));
  if (file.torrent) actions.append(el("a", { class: "button", href: file.torrent, text: "Torrent" }));
  const sha = el("details", { class: "sha" }, el("summary", { text: "SHA-256" }), el("code", { text: file.sha256 }));
  return el("li", { class: "file" },
    el("strong", { text: file.label }),
    el("small", { text: [formatSize(file.size), note].filter(Boolean).join(" · ") }),
    actions,
    sha);
}

function renderEntry(entry, { featured = false, badge = "", warn = false } = {}) {
  const head = el("div", { class: "card-head" });
  const title = el("h3");
  if (badge) title.append(el("span", { class: warn ? "badge warn" : "badge", text: badge }));
  title.append(entry.title || entry.version);
  const meta = el("span", { class: "meta" }, `Built ${formatDate(entry.built_at)} · upstream `);
  meta.append(el("a", { href: UPSTREAM + entry.upstream_commit, text: entry.upstream_commit.slice(0, 7) }));
  head.append(title, meta);
  const list = el("ul", { class: "files" });
  const files = [...entry.files].sort((a, b) => ORDER.indexOf(a.platform) - ORDER.indexOf(b.platform));
  for (const file of files) if (file.links.length) list.append(fileCard(file));
  return el("div", { class: featured ? "card featured" : "card" }, head, list);
}

async function load() {
  const response = await fetch("data.json", { cache: "no-cache" });
  if (!response.ok) throw new Error("Release data unavailable");
  const data = await response.json();
  const status = document.getElementById("status");
  let shown = false;

  if (data.release) {
    document.getElementById("release-card").replaceChildren(
      renderEntry(data.release, { featured: true, badge: "Latest release" }));
    document.getElementById("release").hidden = false;
    shown = true;
  }
  if (data.daily) {
    document.getElementById("daily-card").replaceChildren(
      renderEntry(data.daily, { badge: "Daily", warn: true }));
    document.getElementById("daily").hidden = false;
    shown = true;
  }
  if (data.history.length) {
    const history = document.getElementById("history");
    for (const entry of data.history) {
      const details = el("details", {}, el("summary", { text: `${entry.title || entry.version} · ${formatDate(entry.built_at)}` }));
      details.append(renderEntry(entry));
      history.append(details);
    }
    document.getElementById("previous").hidden = false;
  }
  if (shown) status.hidden = true;
  else status.textContent = "The first build is being prepared.";
}

load().catch(() => {
  document.getElementById("status").textContent = "Release information is temporarily unavailable.";
});
