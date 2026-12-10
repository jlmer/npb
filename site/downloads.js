"use strict";

const latest = document.getElementById("latest");
const status = document.getElementById("status");
const history = document.getElementById("history");

function element(tag, value) {
  const node = document.createElement(tag);
  node.textContent = value;
  return node;
}

function downloadLink(label, url) {
  const link = element("a", label);
  const target = new URL(url);
  if (target.origin !== "https://pixeldrain.com") throw new Error("Unexpected download host");
  link.href = target.href;
  return link;
}

function renderRelease(release, container) {
  const meta = element("p", `${release.built_at} UTC · Upstream `);
  meta.className = "release-meta";
  if (!/^[a-f0-9]{40}$/.test(release.upstream_commit)) throw new Error("Invalid upstream commit");
  const upstream = element("a", release.upstream_commit.slice(0, 12));
  upstream.href = `https://github.com/N3xoX1/nxemu/commit/${release.upstream_commit}`;
  meta.append(upstream);
  container.append(meta);
  const files = document.createElement("ul");
  files.className = "files";
  for (const file of release.files) {
    const item = document.createElement("li");
    item.append(downloadLink(file.label, file.url));
    if (file.sha256) item.append(element("code", file.sha256));
    files.append(item);
  }
  container.append(files, downloadLink("Browse all release files on Pixeldrain", release.list_url));
}

async function readJson(path) {
  const response = await fetch(path, { cache: "no-cache" });
  if (!response.ok) throw new Error("Release data unavailable");
  return response.json();
}

async function load() {
  const release = await readJson("latest.json");
  if (release.version === null) {
    status.textContent = "The first release is being prepared.";
    return;
  }
  const current = document.createDocumentFragment();
  current.append(element("h3", release.version));
  renderRelease(release, current);
  latest.replaceChildren(current);
  status.hidden = true;
  try {
    const { releases } = await readJson("history.json");
    for (const entry of releases.filter(item => item.version !== release.version)) {
      const details = document.createElement("details");
      details.append(element("summary", entry.version));
      renderRelease(entry, details);
      history.append(details);
    }
    document.getElementById("previous").hidden = !history.children.length;
  } catch {
    // Latest downloads remain available if the history request fails.
  }
}

load().catch(() => { status.textContent = "Release information is temporarily unavailable."; });
