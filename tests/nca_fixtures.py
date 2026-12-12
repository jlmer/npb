"""Generate deterministic encrypted input using invented keys and data."""
from pathlib import Path
import struct
import sys

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes


HEADER = bytes(range(1, 33))
AREA = bytes(range(33, 49))
BODY = bytes(range(49, 81))
RIGHTS = bytes(range(81, 97))
UPPER = 0x1234567801234567
GEN_NEXT = 0x1234567800234567
BEGIN = 0xc00


def enc(key, mode, plaintext):
    cipher = Cipher(algorithms.AES(key), mode).encryptor()
    return cipher.update(plaintext) + cipher.finalize()


def xts(key, plain, sector):
    return b"".join(
        enc(key, modes.XTS((sector + offset // 0x200).to_bytes(16, "big")), plain[offset:offset + 0x200])
        for offset in range(0, len(plain), 0x200)
    )


def ctr(plain, offset, upper=UPPER, key=BODY[:16]):
    return enc(key, modes.CTR(struct.pack(">QQ", upper, offset // 16)), plain)


def write(root, name, encryption, plain, ciphertext, *, rights=False, sparse=False, bktr=False, nca2=False):
    headers = bytearray(BEGIN)
    headers[0x200:0x204] = b"NCA2" if nca2 else b"NCA3"
    struct.pack_into("<Q", headers, 0x208, BEGIN + len(ciphertext))
    struct.pack_into("<I", headers, 0x21c, 0x000B0000)
    if rights:
        headers[0x230:0x240] = RIGHTS
    struct.pack_into("<II", headers, 0x240, BEGIN // 0x200, (BEGIN + len(plain)) // 0x200)
    headers[0x300:0x330] = enc(AREA, modes.ECB(), BODY + BODY[:16])
    headers[0x404] = encryption
    struct.pack_into("<Q", headers, 0x540, UPPER)
    if sparse:
        struct.pack_into("<qq4siiiQH", headers, 0x548, 0x400, 0x8000, b"BKTR", 1, 1, 0, BEGIN, 1)
    if bktr:
        struct.pack_into("<qq", headers, 0x520, 0x400, 0x8000)
        struct.pack_into("<4siii", headers, 0x530, b"BKTR", 1, 2, 0)
    encrypted_headers = xts(HEADER, headers[:0x400], 0) + (
        xts(HEADER, headers[0x400:0x600], 0) + bytes(0x600) if nca2 else xts(HEADER, headers[0x400:], 2)
    )
    (root / f"{name}.nca").write_bytes(encrypted_headers + ciphertext)
    (root / f"{name}.raw").write_bytes(plain)


def generate_unordered(root, data):
    headers = bytearray(BEGIN)
    headers[0x200:0x204] = b"NCA3"
    struct.pack_into("<Q", headers, 0x208, BEGIN + len(data) * 2)
    struct.pack_into("<I", headers, 0x21c, 0x000B0000)
    headers[0x230:0x240] = RIGHTS
    headers[0x300:0x330] = enc(AREA, modes.ECB(), BODY + BODY[:16])
    for index, position in enumerate((BEGIN + len(data), BEGIN)):
        struct.pack_into("<II", headers, 0x240 + index * 16, position // 0x200, (position + len(data)) // 0x200)
        headers[0x404 + index * 0x200] = 3
        struct.pack_into("<Q", headers, 0x540 + index * 0x200, UPPER)
    payload = data + data[::-1]
    ciphertext = ctr(payload, BEGIN)
    (root / "unordered.nca").write_bytes(xts(HEADER, headers, 0) + ciphertext)
    (root / "unordered.raw").write_bytes(payload)
    ticket = bytearray(0x2b0)
    struct.pack_into("<I", ticket, 0, 0x10004)
    ticket[0x180:0x190] = enc(AREA, modes.ECB(), BODY[:16])
    ticket[0x2a0:0x2b0] = RIGHTS
    (root / (RIGHTS.hex() + ".tik")).write_bytes(ticket)


def bucket_tree(entries, end):
    return (
        struct.pack("<iiqq", 0, 1, end, 0).ljust(0x4000, b"\0")
        + (struct.pack("<iiq", 0, len(entries), end) + b"".join(entries)).ljust(0x4000, b"\0")
    )


def generate(root):
    root.mkdir(exist_ok=True)
    (root / "keys").mkdir(exist_ok=True)
    (root / "keys/prod.keys").write_text(f"header_key = {HEADER.hex()}\nkey_area_key_application_00 = {AREA.hex()}\ntitlekek_00 = {AREA.hex()}\n")
    (root / "keys/title.keys").write_text(f"{RIGHTS.hex()} = {BODY[:16].hex()}\n")
    data = bytes((offset * 37 + offset // 7) % 256 for offset in range(0x400))
    generate_unordered(root, data)
    write(root, "ctr", 3, data, ctr(data, BEGIN))
    write(root, "xts", 2, data, xts(BODY, data, BEGIN // 0x200))
    write(root, "title", 3, data, ctr(data, BEGIN), rights=True)
    write(root, "nca2", 3, data, ctr(data, BEGIN), nca2=True)
    sparse_table = bucket_tree([struct.pack("<qqi", 0, 0, 0)], len(data))
    sparse_upper = (UPPER & 0xFFFFFFFF00000000) | 0x10000
    write(root, "sparse", 3, data, ctr(data, BEGIN) + ctr(sparse_table, BEGIN + 0x400, sparse_upper), sparse=True)
    bktr_table = bucket_tree([struct.pack("<q4si", 0, bytes(4), GEN_NEXT & 0xffffffff),
                             struct.pack("<q4si", 0x200, bytes(4), UPPER & 0xffffffff)], len(data))
    write(root, "ctr-ex", 4, data + bktr_table,
          ctr(data[:0x200], BEGIN, GEN_NEXT) + ctr(data[0x200:], BEGIN + 0x200) +
          ctr(bktr_table, BEGIN + 0x400), bktr=True)


generate(Path(sys.argv[1]))
