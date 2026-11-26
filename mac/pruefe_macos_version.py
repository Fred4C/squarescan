"""Prüft, dass keine Programmdatei in der gebauten App ein neueres macOS verlangt als erlaubt.

Aufruf: python3 mac/pruefe_macos_version.py dist/SquareScan.app 12.0
Liest aus jeder Mach-O-Datei die Mindestversion (LC_BUILD_VERSION / LC_VERSION_MIN_MACOSX).
"""
import os
import struct
import sys

LC_BUILD_VERSION, LC_VERSION_MIN_MACOSX = 0x32, 0x24
MH_MAGIC_64, FAT_MAGIC = 0xFEEDFACF, 0xCAFEBABE


def _mindestversionen(daten, start=0):
    magic = struct.unpack_from("<I", daten, start)[0]
    if struct.unpack_from(">I", daten, start)[0] == FAT_MAGIC:       # universal binary
        n = struct.unpack_from(">I", daten, start + 4)[0]
        for i in range(n):
            offset = struct.unpack_from(">I", daten, start + 8 + i * 20 + 8)[0]
            yield from _mindestversionen(daten, offset)
        return
    if magic != MH_MAGIC_64:
        return
    ncmds = struct.unpack_from("<I", daten, start + 16)[0]
    off = start + 32
    for _ in range(ncmds):
        cmd, size = struct.unpack_from("<II", daten, off)
        if cmd == LC_BUILD_VERSION:
            v = struct.unpack_from("<I", daten, off + 12)[0]
            yield (v >> 16, (v >> 8) & 255)
        elif cmd == LC_VERSION_MIN_MACOSX:
            v = struct.unpack_from("<I", daten, off + 8)[0]
            yield (v >> 16, (v >> 8) & 255)
        off += size


def main():
    app, grenze = sys.argv[1], tuple(int(x) for x in sys.argv[2].split("."))
    zu_neu, geprueft = [], 0
    for wurzel, _, dateien in os.walk(app):
        for d in dateien:
            p = os.path.join(wurzel, d)
            if os.path.islink(p):
                continue
            with open(p, "rb") as f:
                kopf = f.read(4)
                if kopf not in (b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe"):
                    continue
                daten = kopf + f.read()
            for v in _mindestversionen(daten):
                geprueft += 1
                if v > grenze:
                    zu_neu.append((v, os.path.relpath(p, app)))
    print(f"{geprueft} Programmteile geprüft, erlaubt bis macOS {sys.argv[2]}")
    for v, p in sorted(set(zu_neu)):
        print(f"  ZU NEU (macOS {v[0]}.{v[1]}): {p}")
    sys.exit(1 if zu_neu or geprueft == 0 else 0)


if __name__ == "__main__":
    main()
