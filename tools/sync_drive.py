# -*- coding: utf-8 -*-
"""Dong bo thu vien family tu Google Drive len web (chay trong GitHub Actions).

- Quet thu muc RFA tren Drive (de quy), lay danh sach file .rfa (bo qua backup .0001.rfa).
- Family moi / da sua: tai file ve, doc anh preview (rfa_preview.py), luu thumbs/<id>.png.
- Family da xoa tren Drive: bo khoi data.js va xoa anh.
- Ghi lai data.js va links.js (link tai tu Drive).

Bien moi truong:
  GDRIVE_SA_KEY     noi dung file khoa JSON cua service account (bat buoc)
  GDRIVE_FOLDER_ID  ID thu muc RFA tren Drive (bat buoc)
  MAX_DOWNLOADS     so file toi da tai trong 1 lan chay (mac dinh 2000)
  TIME_BUDGET_MIN   so phut toi da danh cho viec tai (mac dinh 300)
"""
import datetime
import hashlib
import io
import json
import os
import re
import sys
import tempfile
import time
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rfa_preview  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_JS = os.path.join(ROOT, "data.js")
LINKS_JS = os.path.join(ROOT, "links.js")
THUMB_DIR = os.path.join(ROOT, "thumbs")
BACKUP_RE = re.compile(r"\.\d{4}\.rfa$", re.IGNORECASE)
FOLDER_MIME = "application/vnd.google-apps.folder"
VN_TZ = datetime.timezone(datetime.timedelta(hours=7))


def nfc(s):
    return unicodedata.normalize("NFC", s)


def make_id(rel):
    # giong cong thuc trong nut pyRevit -> family cu giu nguyen id va anh
    return hashlib.md5(rel.lower().encode("utf-8")).hexdigest()[:12]


def read_js(path, var):
    if not os.path.exists(path):
        return None
    with io.open(path, "r", encoding="utf-8") as f:
        txt = f.read()
    return json.loads(txt[txt.index("{"):txt.rindex("}") + 1])


def write_js(path, var, obj):
    with io.open(path, "w", encoding="utf-8") as f:
        f.write(u"window.%s = " % var + json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + u";\n")


def parse_time(s):
    # "2024-05-01T10:20:30.123Z" -> epoch giay
    return int(datetime.datetime.strptime(s[:19], "%Y-%m-%dT%H:%M:%S")
               .replace(tzinfo=datetime.timezone.utc).timestamp())


# ---------------- Google Drive ----------------
class Drive(object):
    def __init__(self, key_json):
        from google.oauth2 import service_account
        from googleapiclient.discovery import build
        info = json.loads(key_json)
        creds = service_account.Credentials.from_service_account_info(
            info, scopes=["https://www.googleapis.com/auth/drive.readonly"])
        self.svc = build("drive", "v3", credentials=creds, cache_discovery=False)
        self.email = info.get("client_email", "")

    def children(self, folder_id):
        out, token = [], None
        while True:
            res = self.svc.files().list(
                q="'%s' in parents and trashed = false" % folder_id,
                fields="nextPageToken, files(id, name, mimeType, modifiedTime, size)",
                pageSize=1000, pageToken=token,
                supportsAllDrives=True, includeItemsFromAllDrives=True).execute()
            out.extend(res.get("files", []))
            token = res.get("nextPageToken")
            if not token:
                return out

    def download(self, file_id, dest):
        from googleapiclient.http import MediaIoBaseDownload
        req = self.svc.files().get_media(fileId=file_id, supportsAllDrives=True)
        with io.open(dest, "wb") as fh:
            dl = MediaIoBaseDownload(fh, req, chunksize=8 * 1024 * 1024)
            done = False
            while not done:
                _, done = dl.next_chunk(num_retries=3)


def scan(drive, root_id):
    """Tra ve (files, folders): files = list dict, folders = {rel_lower: id}."""
    files, folders = [], {"": root_id}
    queue = [(root_id, "")]
    while queue:
        fid, path = queue.pop(0)
        for it in drive.children(fid):
            name = nfc(it["name"])
            rel = path + "/" + name if path else name
            if it["mimeType"] == FOLDER_MIME:
                folders[rel.lower()] = it["id"]
                queue.append((it["id"], rel))
            elif name.lower().endswith(".rfa") and not BACKUP_RE.search(name):
                files.append({"rel": rel, "drive_id": it["id"],
                              "drive_mtime": it.get("modifiedTime", ""),
                              "size": int(it.get("size") or 0)})
    return files, folders


# ---------------- chuong trinh chinh ----------------
def main(drive, root_id, max_dl, budget_s, out=print):
    if not os.path.isdir(THUMB_DIR):
        os.makedirs(THUMB_DIR)
    old = read_js(DATA_JS, "FAMILY_DATA") or {"families": []}
    old_by_id = dict((f["id"], f) for f in old.get("families", []))

    files, folders = scan(drive, root_id)
    out("Drive: %d file .rfa, %d thu muc" % (len(files), len(folders)))

    # an toan: neu Drive tra ve qua it file (mat quyen chia se, sai ID...) thi khong xoa gi
    if not files:
        raise SystemExit("Khong thay file .rfa nao tren Drive. Kiem tra GDRIVE_FOLDER_ID va quyen chia se cho %s." % drive.email)
    if old_by_id and len(files) < 0.5 * len(old_by_id):
        raise SystemExit("Drive chi co %d file, it hon 50%% so family dang co (%d). Dung lai de tranh xoa nham."
                         % (len(files), len(old_by_id)))

    t0 = time.time()
    fams, n_keep, n_new, n_upd, n_noimg, n_err, n_wait = [], 0, 0, 0, 0, 0, 0
    tmpdir = tempfile.mkdtemp()
    for f in sorted(files, key=lambda x: x["rel"].lower()):
        rel = f["rel"]
        fid = make_id(rel)
        prev = old_by_id.get(fid)
        thumb_abs = os.path.join(THUMB_DIR, fid + ".png")
        if prev and (prev.get("drive_mtime") in (None, "", f["drive_mtime"])) \
                and (not prev.get("thumb") or os.path.exists(thumb_abs)):
            prev["drive_mtime"] = f["drive_mtime"]   # family cu tu pyRevit: ghi nhan, khong tai lai
            fams.append(prev)
            n_keep += 1
            continue
        if n_new + n_upd >= max_dl or time.time() - t0 > budget_s:
            if prev:
                fams.append(prev)       # giu ban cu, lan sau cap nhat
            n_wait += 1
            continue
        folder = rel.rsplit("/", 1)[0] if "/" in rel else "(goc)"
        mtime = parse_time(f["drive_mtime"]) if f["drive_mtime"] else int(time.time())
        entry = {
            "id": fid, "name": rel.rsplit("/", 1)[-1][:-4], "rel": rel, "folder": folder,
            "size_kb": int(f["size"] / 1024), "mtime": mtime,
            "modified": datetime.datetime.fromtimestamp(mtime, VN_TZ).strftime("%d/%m/%Y"),
            "thumb": "", "drive_mtime": f["drive_mtime"],
        }
        tmp = os.path.join(tmpdir, "f.rfa")
        try:
            drive.download(f["drive_id"], tmp)
            png = rfa_preview.extract_png(tmp)
            if png:
                with open(thumb_abs, "wb") as fh:
                    fh.write(png)
                entry["thumb"] = "thumbs/" + fid + ".png"
            else:
                n_noimg += 1
        except Exception as ex:   # file hong / khong tai duoc: van liet ke, khong co anh
            n_err += 1
            out("  Loi %s: %s" % (rel, ex))
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
        if prev:
            n_upd += 1
        else:
            n_new += 1
        fams.append(entry)

    # xoa anh cua family khong con tren Drive
    keep = set(os.path.basename(x["thumb"]) for x in fams if x.get("thumb"))
    n_del_img = 0
    for name in os.listdir(THUMB_DIR):
        if name.endswith(".png") and name not in keep:
            os.remove(os.path.join(THUMB_DIR, name))
            n_del_img += 1
    n_removed = len(set(old_by_id) - set(x["id"] for x in fams))

    now = datetime.datetime.now(VN_TZ).strftime("%d/%m/%Y %H:%M")
    write_js(DATA_JS, "FAMILY_DATA", {"generated": now, "root_name": old.get("root_name", "RFA"), "families": fams})
    write_js(LINKS_JS, "DRIVE_LINKS", {"generated": now,
                                       "files": dict((x["rel"].lower(), x["drive_id"]) for x in files),
                                       "folders": folders})
    summary = [
        "## Cập nhật thư viện family %s" % now,
        "| Mục | Số lượng |", "|---|---|",
        "| Family trên web | %d |" % len(fams),
        "| Giữ nguyên | %d |" % n_keep,
        "| Mới thêm | %d |" % n_new,
        "| Đã sửa, đọc lại ảnh | %d |" % n_upd,
        "| Đã xóa khỏi web | %d |" % n_removed,
        "| Không có ảnh preview | %d |" % n_noimg,
        "| Lỗi tải/đọc | %d |" % n_err,
        "| Chờ lần chạy sau (vượt giới hạn) | %d |" % n_wait,
    ]
    out("\n".join(summary))
    return summary


if __name__ == "__main__":
    key = os.environ.get("GDRIVE_SA_KEY", "").strip()
    folder_id = os.environ.get("GDRIVE_FOLDER_ID", "").strip()
    if not key or not folder_id:
        raise SystemExit("Thieu secret GDRIVE_SA_KEY hoac GDRIVE_FOLDER_ID (xem HUONG-DAN-TU-DONG.md).")
    summ = main(Drive(key), folder_id,
                int(os.environ.get("MAX_DOWNLOADS") or 2000),
                int(os.environ.get("TIME_BUDGET_MIN") or 300) * 60)
    step = os.environ.get("GITHUB_STEP_SUMMARY")
    if step:
        with io.open(step, "a", encoding="utf-8") as fh:
            fh.write("\n".join(summ) + "\n")
