# NXEmu+ distribution

This private repository applies two independent patches to NXEmu `master`,
runs upstream-derived builds, and publishes versioned files and checksums to
Pixeldrain. The public download page maintains `latest.json` and a 30-day
release history. Each platform and the corresponding source have separate
Pixeldrain viewer links, and a list contains them all.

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

The plan checks both patches before starting builds. It also checks for
upstream workflow drift. To adopt a changed upstream build recipe, review
the recipe and regenerate the private workflow.

```sh
python3 -m pip install -r tools/requirements.txt
python3 tools/generate-workflow.py /path/to/clean-nxemu
actionlint .github/workflows/distribution.yml
```

## Secrets and permissions

- `PIXELDRAIN` needs file upload and deletion, and list creation. Keep the token restricted to those operations. Downloads use public viewer URLs and respect Pixeldrain's download limits.
- `PAGES_DEPLOY_KEY` is a private SSH key whose public half has write access to the public Pages repository only. Publish the Pages site from the root of `main`. The runner checks GitHub's published SSH host key.
- `NXEMUP_ANDROID_SIGNING` is JSON containing a base64-encoded PKCS#12 `keystore` with alias `nxemup` and its `password`. Back up the signing key securely. Updates for an installed APK require the same certificate.
- The private workflow token has `contents: read`. Build jobs receive no publishing or signing secrets.

## Retention and maintenance

The workflow checks uploaded file sizes and SHA-256 digests, verifies the
Pixeldrain list, then publishes metadata in a single Git commit. A failed
build or upload leaves the previous public metadata in place. Old release
files are deleted after 30 days once Pages has deployed a history that omits
them. The current release is excluded. Pixeldrain documents file deletion
rather than a list deletion API, so old viewer lists can remain without their
files. The free host may independently expire inactive files. A future
scheduled run detects missing current files and rebuilds them. The pipeline
respects takedowns and does not refresh expiry through synthetic downloads.

Official dependency and compiler caches are retained. Windows also caches
PGO counters for exactly the same source, patch set, and toolchain. GitHub-hosted private
runner time counts against the owner’s quota. Set a GitHub Actions budget
with **Stop usage when the budget limit is reached** if paid overages are
unwanted. A quota stop delays publication and keeps the previous release
available. No paid Pixeldrain storage or runner is configured.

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
`patches_sha256`, and the DMG's `sha256`. Compute the patch digest from the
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
