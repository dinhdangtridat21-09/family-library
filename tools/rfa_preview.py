# -*- coding: utf-8 -*-
"""Doc anh preview (PNG) luu san ben trong file Revit (.rfa/.rvt) ma KHONG can mo Revit.

File Revit la file OLE Compound (giong .doc cu). Anh preview nam trong stream
"RevitPreview4.0". Module nay tu doc cau truc OLE, chay duoc tren IronPython 2.7
(pyRevit) va Python 3.
"""
import struct

SIG = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
PNG_SIG = b"\x89PNG\r\n\x1a\n"
END = 0xFFFFFFFE
FREE = 0xFFFFFFFF
MAXREG = 0xFFFFFFFA


class _Cfb(object):
    def __init__(self, f):
        self.f = f
        h = f.read(512)
        if len(h) < 512 or h[:8] != SIG:
            raise ValueError("Khong phai file Revit/OLE")
        self.ssz = 1 << struct.unpack_from("<H", h, 0x1E)[0]
        self.mssz = 1 << struct.unpack_from("<H", h, 0x20)[0]
        n_fat, first_dir = struct.unpack_from("<II", h, 0x2C)
        self.cutoff, first_mfat, n_mfat, first_difat, n_difat = struct.unpack_from("<IIIII", h, 0x38)

        # danh sach sector chua bang FAT (DIFAT)
        fat_secs = [x for x in struct.unpack_from("<109I", h, 0x4C) if x <= MAXREG]
        sec, guard = first_difat, 0
        per = self.ssz // 4
        while sec <= MAXREG and guard < n_difat + 1:
            ids = struct.unpack_from("<%dI" % per, self._sector(sec))
            fat_secs.extend(x for x in ids[:-1] if x <= MAXREG)
            sec, guard = ids[-1], guard + 1
        fat_secs = fat_secs[:n_fat]

        self.fat = []
        for s in fat_secs:
            self.fat.extend(struct.unpack_from("<%dI" % per, self._sector(s)))

        self.dirs = self._parse_dirs(self._chain_data(first_dir))
        root = self.dirs[0]
        self._mini = None
        self._root_start, self._root_size = root[2], root[3]
        self._first_mfat = first_mfat

    def _sector(self, n):
        self.f.seek((n + 1) * self.ssz)
        return self.f.read(self.ssz)

    def _chain(self, start, table):
        out, s, guard = [], start, len(table) + 1
        while s <= MAXREG and s < len(table) and guard > 0:
            out.append(s)
            s = table[s]
            guard -= 1
        return out

    def _chain_data(self, start):
        return b"".join(self._sector(s) for s in self._chain(start, self.fat))

    def _parse_dirs(self, data):
        res = []
        for off in range(0, len(data) - 127, 128):
            nlen = struct.unpack_from("<H", data, off + 0x40)[0]
            etype = struct.unpack_from("<B", data, off + 0x42)[0]
            start, size = struct.unpack_from("<II", data, off + 0x74)
            name = data[off:off + max(nlen - 2, 0)].decode("utf-16-le", "ignore")
            res.append((name, etype, start, size))
        return res

    def read_stream(self, name):
        for n, etype, start, size in self.dirs:
            if etype == 2 and n == name:
                if size < self.cutoff:
                    return self._read_mini(start, size)
                return self._chain_data(start)[:size]
        return None

    def _read_mini(self, start, size):
        if self._mini is None:
            self._mini = self._chain_data(self._root_start)[:self._root_size]
            raw = self._chain_data(self._first_mfat)
            self._mfat = list(struct.unpack_from("<%dI" % (len(raw) // 4), raw))
        parts = [self._mini[s * self.mssz:(s + 1) * self.mssz] for s in self._chain(start, self._mfat)]
        return b"".join(parts)[:size]


def extract_png(path):
    """Tra ve bytes PNG cua anh preview, hoac None neu file khong co anh."""
    f = open(path, "rb")
    try:
        cfb = _Cfb(f)
        names = ["RevitPreview4.0"] + [d[0] for d in cfb.dirs if d[1] == 2 and "preview" in d[0].lower()]
        for nm in names:
            data = cfb.read_stream(nm)
            if not data:
                continue
            i = data.find(PNG_SIG)
            if i < 0:
                continue
            j = data.find(b"IEND", i)
            return data[i:j + 8] if j > 0 else data[i:]
        return None
    finally:
        f.close()
