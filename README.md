# NXEmu+ distribution

This private repository applies two independent patches to NXEmu `master`,
runs upstream-derived builds, and publishes versioned files to
[GitHub Releases](https://github.com/jlmer/npb/releases) in this private
repository. Each release has separate links for Windows PGO, Android, Linux,
macOS, corresponding source, checksums and machine-readable `latest.json`.
Downloads require a signed-in account with repository access.

## Operation

GitHub Actions runs every Monday at 04:23 UTC. The **NXEmu+ distribution**
workflow can also be run manually with **Run workflow**. The optional
`force` input rebuilds an already published input. Normal runs skip
compilation when the upstream commit and both patches match the published
release and its files still exist. Windows and Android run first. Linux,
macOS, and source packaging start only after both pass. Publication requires
all packages and the corresponding source.

The Windows package uses MSVC PGO only. Its synthetic training covers
startup and command-line parsing. The Android APK is re-signed after build
with a stable release key. macOS uses the upstream Apple Silicon DMG recipe.
Linux uses the upstream x64 tar.gz.

The plan checks both patches before starting builds. Git first tries to
apply each patch directly, then attempts a three-way merge using the original
Git blobs if context changed. Conflicts stop the run and name the patch that
needs review. When refreshing a patch, generate it with
`git diff --full-index` against the upstream revision.

The plan also checks for upstream workflow drift. To adopt a changed upstream
build recipe, review the recipe and regenerate the private workflow.

```sh
python3 -m pip install -r tools/requirements.txt
python3 tools/generate-workflow.py /path/to/clean-nxemu
actionlint .github/workflows/distribution.yml
```

## Secrets and permissions

- `NXEMUP_ANDROID_SIGNING` is JSON containing a base64-encoded PKCS#12 `keystore` with alias `nxemup` and its `password`. Back up the signing key securely. Updates for an installed APK require the same certificate.
- The built-in GitHub Actions token has `contents: read` by default. Only the release job receives `contents: write`. The workflow checks repository visibility before planning or publishing.
- Give invited recipients access only to a repository whose contents you are willing to share. GitHub grants collaborators write access on a personal private repository. Use a private organization repository with the **Read** role for download-only collaborators.

## Retention and maintenance

The workflow uploads to a draft release and compares asset names, sizes
and SHA-256 digests with GitHub's report before publishing the draft. A
failed build or upload leaves the previous published release available.
Private release history is retained. The stable URL is
[Latest release](https://github.com/jlmer/npb/releases/latest).
Previously issued Pixeldrain and Pages URLs are independent of this
workflow and require separate retirement.

Official dependency and compiler caches are retained. Windows also caches
PGO counters for exactly the same source, patch set, and toolchain. GitHub-hosted private
runner time counts against the owner’s quota. Set a GitHub Actions budget
with **Stop usage when the budget limit is reached** if paid overages are
unwanted. A quota stop delays publication and keeps the previous release
available.

The archive is staged from the patched Git index and pinned dependencies.
See [source notes](SOURCE.md). Before adopting a new binary-only dependency,
verify its licenses and add its corresponding source to the archive recipe.
Keep the build repository private and retain the GPL notices and source links
with every release.

## macOS recovery

The scheduled build uses a GitHub-hosted Apple Silicon runner. If it fails,
the workflow looks for an optional fallback DMG in the private repository.
Build and smoke-test the exact planned upstream commit with both patches
applied. Create a private pre-release tag named
`macos-<first 12 upstream hex>-<first 12 patch digest hex>`. Attach
`NxEmu-macos-arm64.dmg` and `macos.json` with `upstream_commit`,
`patches_sha256`, `app_version` (the planned version) and the DMG's `sha256`. Compute the patch digest from the
repository root with `sha256sum patches/*.patch | sha256sum`. The workflow
checks all three values before accepting the bundle. You can also pass the
tag to the manual workflow to skip the hosted macOS job.

## Local loader checks

Configure a macOS Release build with `-DCMAKE_EXPORT_COMPILE_COMMANDS=ON`
and build `nxemu-loader`. With Python's `cryptography` package installed,
run `python3 tests/check_macos_loader.py /path/to/build`. The inputs are
synthetic. The test checks encrypted game-content reads and staging of
decrypted firmware from a folder, ZIP, DNSP, and DXCI, including rejection
of packages that mix decrypted and encrypted NCAs.

## Identity and version numbers

`tools/brand.sh` runs after the patches (from `prepare.sh`) and turns the
NXEmu tree into **NXemuPlus**: the display name, the macOS bundle
(`NXemuPlus.app`, `org.nxemu.plus`), the Android application id
(`org.nxemu.plus`, so the APK installs next to the original app), the Linux
desktop id, the Windows file metadata, the user data folder (`nxemuplus`
instead of `nxemu` in %APPDATA% and the XDG directories) and every icon. Icons are generated
from `branding/logo-1024.jpg` with `branding/generate.py` into
`branding/assets/`, which mirrors the NXEmu source tree. Each edit has to
match: when upstream renames something the build stops instead of shipping
the original identity.

The version is NXEmu's own. A build of an upstream release tag keeps that
number (`0.8.0`); a build of `master` is `<source version>-dev-<commit>`
(`0.9.0-dev-881959d`), which matches what the app reports
(`Dev-0.9.0.<n>-<commit>`). Rebuilding the same commit with new patches adds
`-r2`, `-r3`, …. A dev build promoted to a release keeps its number. A manual
macOS fallback bundle lists the planned version as `app_version` in
`macos.json`.

## Public distribution

Builds stay in this private repository. **Publish NXEmu+ downloads**
(`public.yml`) copies them to the public hosts and deploys the Tuqo site
(`site/`; its state is `site/data.json`).

- **Nightly.** The distribution workflow runs every day and only builds
  when the upstream commit or our patches changed. After a build it starts
  the publishing workflow, which uploads the build to 4Files (hidden from the
  4Files list), mirrors it on SourceForge and shows it as *Nightly* on the
  site. A 6-hourly schedule is the safety net.
- **Release.** Run **Publish NXEmu+ downloads** manually and give it a private
  build tag. The files are verified against GitHub's digests, uploaded to
  4Files and to SourceForge, and the build becomes the highlighted
  *Latest release*. SourceForge is the backup: torrents use its direct URLs
  as web seeds. The previous release moves to *Previous releases*.
- **Outages and expiry.** If 4Files is down, the build is published with its
  SourceForge links and 4Files is retried every 6 hours. 4Files keeps files at
  most 180 days; links closer than 14 days to their expiry are renewed from
  the private release.
- **Formats.** 4Files only accepts a fixed list of extensions, so `.dmg` and
  `.tar.gz` files are stored inside a `.zip`. The site says so on the file.

Secrets: `TUQO` (Tuqo project API key) and `SOURCEFORGE_SSH_KEY` (private key
of the dedicated SourceForge connection; the workflow pins SourceForge's host
key). If the Tuqo project has more than one site, set the repository variable
`TUQO_SITE_ID`. 4Files needs no account.
