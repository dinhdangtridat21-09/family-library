# Tự động cập nhật thư viện family (GitHub Actions)

Sau khi cài xong, bạn chỉ cần **thả file .rfa vào `H:\My Drive\RFA\<Category>\...`**. Robot của GitHub chạy lúc **2h sáng Chủ nhật** hằng tuần. Mỗi lần chạy, robot:
- tìm family mới, đã sửa hoặc đã xóa trên Drive;
- chỉ tải các file mới về để đọc ảnh preview;
- cập nhật `data.js`, `thumbs/`, `links.js` rồi đăng lên web.

Robot không bao giờ đụng tới `index.html`, `config.js` hay `banner.jpg`.

Bạn không cần Revit, Apps Script hay GitHub Desktop nữa. Muốn cập nhật ngay thì chạy tay (xem mục 4).

Cài một lần, khoảng 15 phút.

---

## 1. Tạo tài khoản robot trên Google (service account, miễn phí)

1. Vào https://console.cloud.google.com và đăng nhập tài khoản ổ H (dinhdangtridat21).
2. Ở thanh trên cùng, bấm ô chọn dự án, chọn **New Project**, đặt tên `family-library`, rồi bấm **Create**. Chờ tạo xong và chọn dự án đó.
3. Ô tìm kiếm trên cùng gõ **Google Drive API**, mở ra rồi bấm **Enable**.
4. Vào menu ☰, chọn **IAM & Admin › Service Accounts**, rồi bấm **+ Create service account**.
   - Ô Name gõ `thu-vien-bot`. Bấm **Create and continue**, bỏ qua phần Role, rồi bấm **Done**.
5. Bấm vào tài khoản vừa tạo, mở tab **Keys**, chọn **Add key › Create new key › JSON**, rồi bấm **Create**.
   - Máy tải về một file `.json`. **Đây là chìa khóa, không gửi cho ai.**
6. Copy **email** của tài khoản (dạng `thu-vien-bot@family-library-xxxx.iam.gserviceaccount.com`).

## 2. Cho robot xem thư mục RFA trên Drive

1. Vào https://drive.google.com, chuột phải thư mục **RFA**, chọn **Chia sẻ**.
2. Dán email robot ở bước 1.6 và chọn quyền **Người xem**. Bỏ tick *Thông báo*, rồi bấm **Chia sẻ**.
3. Lấy **ID thư mục RFA**: mở thư mục trên trình duyệt, ID là phần sau `/folders/` trên thanh địa chỉ. Đây là ID đã dán vào Apps Script trước đây.

## 3. Dán chìa khóa vào GitHub

1. Mở repo https://github.com/dinhdangtridat21-09/family-library, vào **Settings › Secrets and variables › Actions**, rồi bấm **New repository secret**.
2. Tạo secret thứ nhất:
   - Name: `GDRIVE_SA_KEY`.
   - Secret: mở file `.json` bằng Notepad, bấm Ctrl + A, Ctrl + C, rồi dán vào. Bấm **Add secret**.
3. Tạo secret thứ hai:
   - Name: `GDRIVE_FOLDER_ID`.
   - Secret: ID thư mục ở bước 2.3. Bấm **Add secret**.
4. Vào **Settings › Actions › General**, kéo xuống *Workflow permissions*, chọn **Read and write permissions**, rồi bấm **Save**.

## 4. Chạy thử lần đầu

1. Vào tab **Actions** của repo, chọn **Cap nhat thu vien family** ở cột trái.
2. Bấm **Run workflow**, rồi bấm **Run workflow** lần nữa.
3. Chờ khoảng 5–10 phút. Bấm vào lần chạy để xem bảng tóm tắt: số family mới thêm, đã sửa, đã xóa, file lỗi.
4. Mở trang web và bấm Ctrl + F5.

Lần đầu, các family đã có trên web được giữ nguyên, robot chỉ tải những file chưa có.

---

## Cách dùng hằng ngày

| Việc | Làm gì |
|---|---|
| Thêm family | Chép file vào `H:\My Drive\RFA\<Category>\...` |
| Sửa family | Lưu đè file trên Drive. Lần chạy sau robot đọc lại ảnh. |
| Xóa family | Xóa file trên Drive. Lần chạy sau robot gỡ khỏi web. |
| Muốn lên web ngay | Vào tab Actions, chọn **Run workflow** |
| Đổi lịch chạy | Sửa dòng `cron` trong `.github/workflows/cap-nhat-thu-vien.yml` |

**Lưu ý:**
- Từ giờ Google Drive là nguồn chính. File chỉ có ở ổ J: mà không có trên Drive sẽ **không** hiện trên web.
- Nếu Drive trả về quá ít file, robot sẽ dừng mà không xóa gì, để tránh xóa nhầm cả thư viện. Trường hợp "quá ít" là: Drive không có file nào, hoặc chỉ còn dưới 50% số family đang có. Nguyên nhân thường là mất quyền chia sẻ hoặc sai ID.
- Mỗi lần chạy tải tối đa 2000 file mới. Nếu nhiều hơn, phần còn lại sẽ lên web ở lần chạy sau.
- GitHub tạm tắt lịch chạy của repo public nếu repo không có commit nào trong 60 ngày, và sẽ gửi email báo. Khi đó vào tab Actions, bấm **Enable workflow** để bật lại.
- Không cần chạy nút pyRevit, Apps Script hay GitHub Desktop nữa. Nếu vẫn dùng GitHub Desktop, nhớ bấm **Fetch origin** rồi **Pull** trước, vì robot đã đẩy bản mới lên.

## Lỗi thường gặp (xem trong tab Actions, lần chạy có dấu ❌)

| Thông báo | Cách sửa |
|---|---|
| `Thieu secret GDRIVE_SA_KEY hoac GDRIVE_FOLDER_ID` | Chưa tạo đủ 2 secret ở bước 3, hoặc gõ sai tên |
| `Khong thay file .rfa nao tren Drive` | Chưa chia sẻ thư mục RFA cho email robot (bước 2), hoặc sai ID |
| `Google Drive API has not been used in project` | Chưa bấm Enable Drive API (bước 1.3) |
| `invalid_grant` / `Invalid JWT` | File JSON dán vào bị thiếu. Mở lại file, copy toàn bộ và dán lại |
| `Permission ... denied to github-actions[bot]` khi push | Chưa chọn *Read and write permissions* (bước 3.4) |
