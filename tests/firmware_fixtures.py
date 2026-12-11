"""Generate decrypted firmware-shaped data without console files or keys."""
import hashlib
from pathlib import Path
import struct
import sys
import zipfile


def package(entries, *, hfs=False):
    names = bytearray()
    headers = bytearray()
    data = bytearray()
    for name, value in entries.items():
        headers.extend(struct.pack("<QQII", len(data), len(value), len(names), 0))
        if hfs:
            headers.extend(bytes(40))
        names.extend(name.encode("ascii") + b"\0")
        data.extend(value)
    return struct.pack("<4sIII", b"HFS0" if hfs else b"PFS0", len(entries), len(names), 0) + headers + names + data


def make_nca(content_type, title_id, payload, *, partition_fs=False):
    data = bytearray(0xC00)
    data[0x200:0x204] = b"DNCA"
    data[0x205] = content_type
    struct.pack_into("<QI", data, 0x210, title_id, 0)
    struct.pack_into("<I", data, 0x21C, 0xB0000)
    block = bytes(payload).ljust(0x200, b"\0")
    block_hash = hashlib.sha256(block).digest()
    data[0x402:0x405] = bytes((int(partition_fs), 2, 1))
    data[0x408:0x428] = hashlib.sha256(block_hash).digest()
    struct.pack_into("<iiqqqq", data, 0x428, 0x200, 2, 0, 32, 0x200, 0x200)
    struct.pack_into("<II", data, 0x240, 6, 8)
    data.extend(block_hash.ljust(0x200, b"\0") + block)
    struct.pack_into("<Q", data, 0x208, len(data))
    return data


def make_romfs():
    data = bytearray(0x200)
    struct.pack_into("<10Q", data, 0, 0x50, 0, 0, 0x50, 0x18, 0, 0, 0x68, 0x24, 0xA0)
    struct.pack_into("<6I", data, 0x50, 0xFFFFFFFF, 0xFFFFFFFF, 0xFFFFFFFF, 0, 0xFFFFFFFF, 0)
    struct.pack_into("<IIQQII", data, 0x68, 0, 0xFFFFFFFF, 0, 0x100, 0xFFFFFFFF, 4)
    data[0x88:0x8C] = b"file"
    data[0xA0:0xA3] = bytes((21, 2, 3))
    return data


def generate(root):
    root.mkdir(exist_ok=True)
    cnmt = bytearray(0x30)
    struct.pack_into("<QIBBHHH", cnmt, 0, 0x0100000000000816, 1, 3, 0, 0, 0, 1)
    struct.pack_into("<QIB", cnmt, 0x20, 0x0100000000000809, 1, 2)
    meta = make_nca(1, 0x0100000000000816,
                    package({"SystemUpdate_0100000000000816.cnmt": cnmt}), partition_fs=True)
    files = {
        "aaaa.cnmt.dnca": meta,
        "bbbb.dnca": make_nca(4, 0x0100000000000809, make_romfs()),
    }
    folder = root / "files"
    folder.mkdir(exist_ok=True)
    for name, data in files.items():
        (folder / name).write_bytes(data)
    (root / "firmware.dnsp").write_bytes(package(files))
    head = bytearray(0x200)
    head[0x100:0x104] = b"DXCI"
    struct.pack_into("<Q", head, 0x130, len(head))
    root_hfs = package({
        "update": package(files, hfs=True),
        "secure": package({}, hfs=True),
        "normal": package({}, hfs=True),
    }, hfs=True)
    (root / "firmware.dxci").write_bytes(head + root_hfs)
    with zipfile.ZipFile(root / "firmware.zip", "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in files.items():
            archive.writestr("nested/" + name, data)
    bogus = bytearray(files["bbbb.dnca"])
    bogus[0x200:0x204] = b"XXXX"
    mixed = {**files, "cccc.nca": bogus}
    (root / "mixed.dnsp").write_bytes(package(mixed))
    folder = root / "mixed"
    folder.mkdir(exist_ok=True)
    with zipfile.ZipFile(root / "mixed.zip", "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in mixed.items():
            (folder / name).write_bytes(data)
            archive.writestr(name, data)


if __name__ == "__main__":
    generate(Path(sys.argv[1]))
