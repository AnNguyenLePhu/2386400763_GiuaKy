# Hệ thống thi TOEIC Reading — Bài giữa kỳ Lập trình thiết bị di động

Nguyễn Lê Phú An · MSSV **2386400763** · Lớp 23DKHA1

| Thư mục | Thành phần | Công nghệ |
|---|---|---|
| `backend/api` | REST API `/api/v1`, import Word, chấm điểm, thống kê, tự thu bài | FastAPI, SQLModel, Alembic, **SQL Server** (ODBC Driver 18) |
| `backend/web` | Website giảng viên: upload đề, sửa, xuất bản, ca thi, thống kê | React 19, Vite, TanStack Router/Query, client OpenAPI sinh tự động |
| `frontend` | Ứng dụng sinh viên: chọn đề, làm bài 75 phút, xem kết quả | Flutter 3.50 (Android Emulator / Genymotion / web) |

Dựa trên template full-stack-fastapi-template 0.12.0 (đã bỏ Items, đổi PostgreSQL → SQL Server).

## 1. Cài đặt trên máy mới (Windows, PowerShell)

Cần có: Python ≥ 3.12 + [uv](https://docs.astral.sh/uv/), SQL Server (Express được) + **ODBC Driver 18 for SQL Server**, Node.js ≥ 20, Flutter SDK + Android SDK (cho app).

```powershell
cd 2386400763_GiuaKy\backend
Copy-Item .env.example .env      # rồi sửa SECRET_KEY, mật khẩu, DATABASE_URL
uv sync                           # tạo backend\.venv
```

Tạo database trống `ToeicExam` (SSMS hoặc sqlcmd):

```powershell
sqlcmd -S localhost\SQLEXPRESS -E -C -Q "CREATE DATABASE ToeicExam"
```

`DATABASE_URL` mẫu (Windows Authentication):
`mssql+pyodbc://@localhost\SQLEXPRESS/ToeicExam?driver=ODBC+Driver+18+for+SQL+Server&trusted_connection=yes&TrustServerCertificate=yes`.
Dùng tài khoản SQL: xem dòng "Cach 2" trong `.env.example` (ký tự đặc biệt trong mật khẩu phải URL-encode).

Tạo bảng (migration) và 2 tài khoản demo (giảng viên = `FIRST_SUPERUSER` trong `.env`, sinh viên `sv01@toeic.edu.vn`):

```powershell
cd 2386400763_GiuaKy\backend\api
..\.venv\Scripts\alembic.exe upgrade head
$env:DEMO_STUDENT_PASSWORD = Read-Host "Mật khẩu mới cho sinh viên demo" -MaskInput  # PowerShell 7
$env:PYTHONPATH='.'; ..\.venv\Scripts\python.exe scripts\seed_demo_users.py
```

Đề thi KHÔNG được nạp sẵn: giảng viên upload file Word qua website (mục 3).

## 2. Chạy

API (cổng 8000; tài liệu Swagger: http://localhost:8000/docs):

```powershell
cd 2386400763_GiuaKy\backend\api; ..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

`--host 0.0.0.0` để máy ảo Android gọi được. Vòng lặp nền tự thu bài hết giờ mỗi 15 giây (`AUTO_SUBMIT_ENABLED=true`).

Website giảng viên (http://localhost:5173):

```powershell
cd 2386400763_GiuaKy\backend\web; npm install; $env:VITE_API_URL='http://localhost:8000'; npm run dev
```

Build web: `npm run build` (kết quả vào `backend/api/app/frontend`, API phục vụ luôn tại http://localhost:8000).
Sinh lại client OpenAPI khi API đổi: `..\scripts\generate-client.ps1`.

Ứng dụng sinh viên:

```powershell
cd 2386400763_GiuaKy\frontend; flutter pub get; flutter run        # chọn emulator
flutter build apk --debug                                         # build\app\outputs\flutter-apk\app-debug.apk
```

### Chạy trên Genymotion Desktop (đã kiểm chứng)

Máy ảo dùng khi làm bài: `TOEIC_2386400763` — Android 13 (API 33) x86_64, 768×1280, 2 CPU, 2 GB RAM, Genymotion Desktop 3.11 (Personal Use), hypervisor **QEMU** (máy có Hyper-V), ADB dùng chung `D:\Android\Sdk`.

```powershell
& 'D:\LTTBDD\Genymotion\gmtool.exe' admin start TOEIC_2386400763
$adb = 'D:\Android\Sdk\platform-tools\adb.exe'; & $adb devices -l          # serial, ví dụ 127.0.0.1:6555
& $adb -s 127.0.0.1:6555 install -r frontend\build\app\outputs\flutter-apk\app-debug.apk
& $adb -s 127.0.0.1:6555 reverse tcp:8000 tcp:8000                          # làm lại sau MỖI lần khởi động máy ảo
```

Trong app chọn máy chủ **Genymotion (adb reverse) – `http://127.0.0.1:8000`** (mặc định). Trên máy này 10.0.3.2 / 10.0.2.2 không vào được API vì Genymotion chạy QEMU, nên dùng `adb reverse`.

Build APK cho máy ảo x86_64 (tắt máy ảo trong lúc build nếu RAM < 8 GB; dùng pub cache riêng để tránh file bị khóa trong `jni`):

```powershell
cd 2386400763_GiuaKy\frontend; $env:PUB_CACHE='D:\Android\pub-cache-toeic'; flutter pub get --enforce-lockfile; flutter build apk --debug --target-platform android-x64
```

Địa chỉ máy chủ trong app (màn hình đăng nhập → biểu tượng ‹···›; app tự bỏ `/` và `/api/v1` ở cuối):

| Thiết bị | URL |
|---|---|
| Genymotion / Emulator + `adb reverse` (mặc định) | `http://127.0.0.1:8000` |
| Genymotion VirtualBox (không reverse) | `http://10.0.3.2:8000` |
| Android Emulator (không reverse) | `http://10.0.2.2:8000` |
| Chrome / máy tính | `http://localhost:8000` |
| Điện thoại thật cùng Wi-Fi | `http://<IP máy tính>:8000` (mở cổng 8000 trên tường lửa) |

Có thể đặt sẵn khi build: `flutter build apk --dart-define=API_BASE_URL=http://192.168.1.10:8000`.

## 3. Luồng demo

1. Web: đăng nhập giảng viên → **Upload đề Word** → chọn `2386400763_TOEIC_Reading_v10.docx` → "Kiểm tra và lưu bản nháp" (100 câu, 400 lựa chọn, 19 nhóm).
   File lỗi mẫu (thư mục `loi_mau` trong hồ sơ nộp) hiện bảng lỗi: vị trí, Part, nhóm, câu, nguyên nhân, cách sửa — không lưu gì.
2. Chi tiết đề → sửa câu/bài đọc/đáp án/gợi ý/cờ đảo → **Xuất bản** → tab **Ca thi** → tạo ca (thời gian, số lượt/SV).
3. App: đăng nhập sinh viên → chọn đề → làm bài (đồng hồ theo giờ server, cảnh báo 10/5/1 phút, lưới câu, bỏ chọn, trạng thái lưu) → nộp → kết quả + gợi ý.
4. Web: tab **Thống kê** → lượt thi, điểm trung bình, Top 10 câu nhiều sinh viên sai.

Quy tắc chính:
- Điểm = số câu đúng / 100 (không quy đổi thang TOEIC); đúng + sai + bỏ qua = 100.
- Đề chỉ thi được khi **đã xuất bản và có ca đang mở**. Đề đã có lượt thi không sửa trực tiếp: "Tạo phiên bản mới" (bản nháp) rồi xuất bản; bài và kết quả cũ giữ nguyên.
- Mỗi lượt lưu thứ tự đảo riêng (`layout_json`), chấm theo ID lựa chọn gốc. API không trả đáp án/gợi ý trước khi nộp.
- Lưu đáp án dùng `client_seq` tăng dần: phản hồi cũ không ghi đè lựa chọn mới. Mất mạng: đáp án nằm trong hàng đợi trên máy (SharedPreferences), tự gửi lại mỗi 5 s, còn nguyên khi tắt/mở app. Khi nộp mà vẫn còn đáp án chưa lưu, app cảnh báo; server chỉ chấm các đáp án đã nhận.
- Hết giờ: app khóa ngay; server tự thu bài kể cả khi app đã đóng; sửa sau hạn bị từ chối (409); nộp nhiều lần chỉ ra một kết quả.

## 4. Kiểm thử

API (chạy trên database **riêng** `ToeicExam_Test`, tự xóa/tạo lại và `alembic upgrade head` từ DB sạch; không đụng `ToeicExam`):

```powershell
cd 2386400763_GiuaKy\backend\api; ..\.venv\Scripts\python.exe -m pytest tests -q
```

Phạm vi: import đúng/sai (đếm bản ghi trước/sau, lỗi giữa transaction), phân quyền, sửa đề + phiên bản, ca thi, đảo câu/đáp án, không lộ key, `client_seq`, chấm 73/17/10 + thống kê, nộp kép, tự thu bằng đồng hồ giả.

App: `cd frontend; flutter analyze; flutter test`. Web: `cd backend\web; npx tsc -p tsconfig.build.json --noEmit; npm run build`.

## 5. Xử lý lỗi kết nối thường gặp

| Hiện tượng | Cách xử lý |
|---|---|
| `Data source name not found` / `Can't open lib 'ODBC Driver 18'` | Cài ODBC Driver 18, hoặc đổi `driver=ODBC+Driver+17+for+SQL+Server` |
| `SSL Provider: certificate chain` | Giữ `TrustServerCertificate=yes` trong URL |
| `Login failed` | Kiểm tra Windows Auth/SQL Auth, mật khẩu đã URL-encode |
| App báo "Không kết nối được tới máy chủ" | API chạy với `--host 0.0.0.0`; emulator dùng `10.0.2.2`, Genymotion `10.0.3.2`; tắt VPN; mở cổng 8000 |
| Web lỗi CORS | `FRONTEND_HOST` trong `.env` đúng địa chỉ web; ở chế độ dev, mọi `localhost:*` được phép |
| Upload Word báo lỗi MSSV | Thẻ phải dùng tiền tố `[2386400763_...]` trùng `STUDENT_ID` trong `.env` |
