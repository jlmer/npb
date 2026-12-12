# NXEmu+ corresponding source

NXEmu+ is an unofficial modified distribution of NXEmu. The upstream GPL
license and copyright notices are included. Distribution changes are
licensed under GPL-3.0-or-later.

The source tree contains the applied patches and pinned dependency
snapshots. The patches are also available under `distribution/patches`.
The original upstream build scripts are under `src/script` and the
upstream job recipes are in `.github/workflows`. The two-phase Windows x64
MSVC PGO recipe in `distribution/tools` trains the executable on startup
and command-line parsing. It does not collect gameplay profiles.

The NCA adapter is an independent implementation using FFmpeg's AES API,
the existing NXEmu/yuzu bucket tree and VFS, and Eden's layout as a reference.
See [Eden's source](https://git.eden-emu.dev/eden-emu/eden/src/commit/f12e69d9668947934a034d8ad469e2a4e38b2886/src/core).
No Eden code or embedded key material was imported.

The upstream renderer watermark is disabled before allocation and
composition. Upstream About dialog credits, copyright, and license are
retained.

On desktop, use **File → Manage Keys** to import or replace your own
`prod.keys` and `title.keys` files. NXEmu+ offers key setup at startup when
`prod.keys` is missing and refreshes the game library after import.
The production keys must include `header_key` and the relevant
`key_area_key_*_NN` entries. When an NSP supplies a matching common ticket,
the loader can use it with the relevant `titlekek_NN`. Other rights-managed
content requires a decrypted title key in `title.keys`, indexed by rights ID.
On Android, place the files in the `keys` subdirectory of the app's external
files directory. No keys, firmware, or commercial game files are included.

Add the base game, updates, and DLC to the same folder or to scanned game
directories. NXEmu pairs the packages by title ID. Firmware installation still
expects a decrypted firmware dump, such as a ZIP or folder of decrypted NCAs.

FFmpeg 7.0.3, the configure lines from the linked archives, and the pinned
MoltenVK sources and their dependencies are in `distribution/dependency-source`.
The Mac build applies the patches in `external/moltenvk-patches`.
