# Hệ thống thi TOEIC Reading

**Bài giữa kỳ môn Lập trình thiết bị di động**

Nguyễn Lê Phú An · MSSV 2386400763 · Lớp 23DKHA1

Trong bài giữa kỳ này, em xây dựng hệ thống thi TOEIC Reading gồm website dành cho giảng viên và ứng dụng Android dành cho sinh viên. Từ một file Word, giảng viên có thể tạo đề, xem lại nội dung, chỉnh sửa câu hỏi và mở ca thi. Sinh viên chọn ca trên điện thoại, làm bài và xem kết quả sau khi nộp. Giảng viên có thể quay lại website để xem thống kê của chính lượt thi đó.

Khi phân tích đề Reading, em thấy các câu ở Part 5 có thể đứng độc lập, còn ở Part 6 và Part 7, nhiều câu cùng sử dụng một đoạn văn hoặc hình ảnh. Vì vậy, em lưu phần bài đọc riêng và liên kết các câu hỏi với nhóm tương ứng. Cách tổ chức này giúp ứng dụng hiển thị đúng ngữ cảnh khi đảo đề. Em giao việc tính giờ và chấm điểm cho máy chủ để thời gian làm bài vẫn được tính khi sinh viên đóng ứng dụng.

## 1. Cách chạy thử và cấu trúc thư mục

Em đã đưa bản website biên dịch sẵn vào mã nguồn. Để chạy thử, thầy/cô chỉ cần khởi động **FastAPI ở cửa sổ PowerShell thứ nhất** và **Flutter ở cửa sổ thứ hai**. Website giảng viên dùng chung cổng 8000 với API. Phần 6 hướng dẫn chạy React riêng nếu thầy/cô muốn sửa giao diện.

| Thư mục | Nội dung |
| --- | --- |
| [backend/api](backend/api) | Em phát triển API từ bộ mã nguồn FastAPI được cung cấp. SQLModel làm việc với SQL Server, Alembic quản lý cấu trúc bảng. |
| [backend/web](backend/web) | Mã nguồn website giảng viên viết bằng React, TypeScript và Vite. |
| [backend/api/app/frontend](backend/api/app/frontend) | Bản website mà FastAPI phục vụ khi mở trang chủ. |
| [frontend](frontend) | Mã nguồn Flutter của ứng dụng sinh viên. Phần kết nối máy chủ nằm trong [session.dart](frontend/lib/services/session.dart). |

**Tài liệu đi kèm.** Trong gói bài nộp, thầy/cô vui lòng giữ lại file `2386400763_TOEIC_Reading_v10.docx` để nhập đề ở bước 4. File này nằm cùng cấp với báo cáo và file ZIP mã nguồn. Các liên kết video demo, thiết kế Figma Web và Mobile nằm trong báo cáo và `LINKS.txt`. Khi chỉ tải mã nguồn từ GitHub, cơ sở dữ liệu ban đầu chưa có đề thi.

### Môi trường em dùng

Em thực hiện trên Windows 64-bit với PowerShell 7. Thầy/cô có thể cài từng nhóm công cụ theo phần cần chạy.

| Phần cần chạy | Công cụ cần chuẩn bị |
| --- | --- |
| API | Git nếu tải bằng lệnh clone, uv và Python **3.14**. Phiên bản Python được khai báo trong [pyproject.toml](backend/api/pyproject.toml). |
| Cơ sở dữ liệu | SQL Server Express đang chạy, Microsoft ODBC Driver 18 for SQL Server bản 64-bit và SSMS hoặc sqlcmd. Em dùng SQL Server 2025 Express với SSMS 22. |
| Ứng dụng Android | Flutter 3.50.1 đi kèm Dart 3.14.0, Android Studio, Android SDK Platform 36, Build-Tools 36.1.0, Platform-Tools có ADB và JDK 21. Em dùng Genymotion Desktop với Android 13, API 33, x86_64. |
| Sửa hoặc biên dịch lại website | Node.js và npm. Em đã dùng Node.js 26.15.1 với npm 11.21.3. Có thể bỏ qua phần này khi dùng Web có sẵn. |

## 2. Chuẩn bị backend và SQL Server

### 2.1. Lấy mã nguồn và cài thư viện

Trong cửa sổ PowerShell thứ nhất, thầy/cô mở thư mục muốn lưu bài rồi chạy lần lượt các lệnh sau. Nên chọn đường dẫn ngắn, ví dụ `D:\Projects`, để thuận tiện khi biên dịch Android.

```powershell
git clone https://github.com/AnNguyenLePhu/2386400763_GiuaKy.git
Set-Location .\2386400763_GiuaKy
```

Nếu dùng ZIP, thầy/cô giải nén rồi mở PowerShell ngay tại thư mục chứa `README.md`, `backend` và `frontend`. Từ đây, cả hai cách tải đều dùng chung các bước sau. Nếu một lệnh báo lỗi, thầy/cô dừng ở bước đó để kiểm tra trước khi chạy tiếp.

```powershell
$project = (Get-Location).Path
Set-Location .\backend
uv --version
uv python install 3.14
uv sync --locked --all-packages --python 3.14
.\.venv\Scripts\python.exe --version
.\.venv\Scripts\python.exe -c "import pyodbc; print(pyodbc.drivers())"
```

Kết quả cần có Python 3.14.x và `ODBC Driver 18 for SQL Server`. Em gọi trực tiếp Python trong `backend\.venv` để tránh dùng nhầm thư viện của một dự án khác.

### 2.2. Tạo cơ sở dữ liệu trống

Em dùng Windows Authentication với máy chủ `localhost\SQLEXPRESS`. Thầy/cô mở SSMS, kết nối đến máy chủ, chọn **New Query** và chạy đoạn SQL dưới đây bằng tài khoản có quyền tạo cơ sở dữ liệu. Nếu máy đã có một cơ sở dữ liệu của dự án khác mang tên `ToeicExam`, thầy/cô nên chọn tên mới cho bài này và thay `ToeicExam` trong cả lệnh SQL lẫn `DATABASE_URL` ở bước 2.3.

```sql
IF DB_ID(N'ToeicExam') IS NULL
    CREATE DATABASE [ToeicExam];
GO
SELECT name, state_desc FROM sys.databases WHERE name = N'ToeicExam';
```

Kết quả mong đợi là `ToeicExam` ở trạng thái `ONLINE`. Nếu dùng sqlcmd thay cho SSMS, thầy/cô có thể thực hiện cùng thao tác trong PowerShell bằng một lệnh.

```powershell
sqlcmd -S localhost\SQLEXPRESS -E -C -b -Q "IF DB_ID(N'ToeicExam') IS NULL CREATE DATABASE [ToeicExam]"
```

### 2.3. Khai báo cấu hình

Vẫn ở thư mục `backend`, thầy/cô tạo file cấu hình cho lần cài đầu. Lệnh dưới đây giữ nguyên file nếu máy đã có `.env`.

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"
notepad .env
```

Trong file vừa mở, thầy/cô thay giá trị ở các dòng có sẵn rồi lưu lại. Em không đưa mật khẩu vào GitHub nên người cài sẽ tự đặt mật khẩu trên máy của mình.

| Biến trong `backend/.env` | Giá trị cần đặt |
| --- | --- |
| `SECRET_KEY` | Dán chuỗi ngẫu nhiên vừa tạo thay cho `changethis`. |
| `FIRST_SUPERUSER` | Giữ `admin@toeic.edu.vn` để đăng nhập website theo hướng dẫn bên dưới. |
| `FIRST_SUPERUSER_PASSWORD` | Đặt mật khẩu riêng cho giảng viên, từ 8 đến 128 ký tự. Ghi nhớ để đăng nhập ở bước 4. |
| `STUDENT_ID` | Giữ `2386400763` vì đây là tiền tố của các thẻ trong đề Word. |
| `FRONTEND_HOST` | Giữ `http://localhost:5173` cho trường hợp chạy Vite riêng. |
| `DATABASE_URL` | Kiểm tra tên máy chủ, tên cơ sở dữ liệu và tên driver. Chỉ để một dòng kết nối có hiệu lực. |

Với cấu hình SQL Server Express trên máy em, dòng kết nối trong [file mẫu](backend/.env.example) được giữ nguyên như sau.

```dotenv
DATABASE_URL=mssql+pyodbc://@localhost\SQLEXPRESS/ToeicExam?driver=ODBC+Driver+18+for+SQL+Server&trusted_connection=yes&TrustServerCertificate=yes
```

Nếu SSMS kết nối bằng tên máy chủ khác, thầy/cô thay phần `localhost\SQLEXPRESS` cho khớp. Với SQL Server dùng tài khoản SQL, thầy/cô có thể tham khảo cách thứ hai trong file mẫu và mã hóa URL các ký tự đặc biệt trong mật khẩu. Tài khoản kết nối phải có quyền tạo bảng trong cơ sở dữ liệu của bài. Các thông số trên dùng cho môi trường thực hành cục bộ.

### 2.4. Tạo bảng và hai tài khoản

Thầy/cô chuyển vào `backend\api` để ứng dụng đọc đúng file `../.env`. Alembic sẽ tạo bảng, khóa chính và khóa ngoại từ các phiên bản cấu trúc đã có trong mã nguồn.

```powershell
Set-Location "$project\backend\api"
..\.venv\Scripts\alembic.exe upgrade head
..\.venv\Scripts\alembic.exe current
```

Khi thấy `6291849a9eca (head)`, thầy/cô tiếp tục tạo tài khoản. Mật khẩu nhập ở lệnh sau dành riêng cho **sinh viên**, từ 8 đến 128 ký tự.

```powershell
$env:PYTHONPATH = '.'
$env:DEMO_STUDENT_PASSWORD = Read-Host 'Mật khẩu sinh viên' -MaskInput
try {
    ..\.venv\Scripts\python.exe scripts\seed_demo_users.py
} finally {
    Remove-Item Env:DEMO_STUDENT_PASSWORD -ErrorAction SilentlyContinue
}
```

| Vai trò | Email mặc định | Mật khẩu |
| --- | --- | --- |
| Giảng viên trên Web | `admin@toeic.edu.vn` | Giá trị đã đặt ở `FIRST_SUPERUSER_PASSWORD` |
| Sinh viên trên Android | `sv01@toeic.edu.vn` | Giá trị vừa nhập trong PowerShell |

Cuối bước này, chương trình in tên tài khoản và tên database. Có thể mở **Databases → ToeicExam → Tables** trong SSMS và chọn **Refresh**. Em chia 10 bảng nghiệp vụ thành ba nhóm để thầy/cô dễ kiểm tra.

- `user` lưu tài khoản và vai trò người dùng.
- `exam`, `exampart`, `questiongroup`, `question`, `questionoption` và `examasset` lưu đề, các phần thi, bài đọc, câu hỏi, lựa chọn và hình ảnh.
- `examsession`, `attempt` và `attemptanswer` lưu ca thi, từng lượt làm bài và đáp án sinh viên chọn.

Sơ đồ trong báo cáo mô tả các quan hệ giữa 10 bảng. Alembic tạo cấu trúc bảng và khóa ngoại trên máy mới. Sơ đồ hiển thị trong Database Diagrams của SSMS được lưu riêng trên máy em.

Script chỉ tạo tài khoản chưa tồn tại. Chạy lại script hoặc đổi mật khẩu trong `.env` sẽ không đổi mật khẩu của tài khoản đã lưu.

## 3. Khởi động máy chủ và mở website

Trong cửa sổ thứ nhất, thầy/cô giữ nguyên thư mục `backend\api` và chạy lệnh sau. Em dùng cổng 8000 vì bản Web có sẵn gọi API tại `http://localhost:8000`. Máy ảo sẽ kết nối qua ADB ở bước 5.

```powershell
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Khi màn hình hiện `Application startup complete`, thầy/cô giữ cửa sổ này mở và kiểm tra trên trình duyệt của máy tính.

| Địa chỉ cục bộ | Kết quả mong đợi |
| --- | --- |
| [Kiểm tra API](http://localhost:8000/api/v1/utils/health-check/) | Trang trả về `true`. |
| [Website giảng viên](http://localhost:8000/) | Màn hình đăng nhập TOEIC Reading. |
| [Swagger UI](http://localhost:8000/docs) | Danh sách API để kiểm tra từng chức năng. |

Các địa chỉ trên chỉ hoạt động sau khi máy chủ khởi động. Để kiểm tra thêm kết nối SQL Server, thầy/cô đăng nhập website bằng tài khoản giảng viên. Lần đầu đăng nhập, danh sách đề trống vì bước tạo tài khoản chưa nhập dữ liệu đề thi.

## 4. Nhập đề Word và mở ca thi

Em đề xuất tạo một ca thi trước khi mở ứng dụng sinh viên. Như vậy, sau khi đăng nhập trên máy ảo, thầy/cô sẽ thấy ngay đề vừa tạo.

1. Trên website, chọn **Upload đề Word → Chọn file** và mở `2386400763_TOEIC_Reading_v10.docx` trong gói bài nộp. Chọn **Kiểm tra (không lưu)** nếu muốn kiểm tra định dạng trước.
2. Chọn **Kiểm tra và lưu bản nháp**. Với file em nộp, hệ thống đọc được đề **ETS TOEIC Reading - Test 10**, gồm 100 câu từ 101 đến 200, 400 lựa chọn và 19 nhóm bài đọc. Nếu thiếu thẻ hoặc đáp án, hệ thống báo vị trí lỗi và hủy lần nhập đó.
3. Vào **Danh sách đề thi**, mở bản nháp và xem trước nội dung. Thầy/cô có thể sửa câu hỏi, đoạn văn, đáp án, gợi ý và tùy chọn đảo thứ tự trước khi chọn **Xuất bản**.
4. Trong thẻ **Ca thi**, nhập tên ca, thời điểm bắt đầu, thời điểm kết thúc và số lượt cho mỗi sinh viên, sau đó chọn **Tạo ca**. Để thử ngay, chọn giờ bắt đầu trước giờ hiện tại vài phút và giờ kết thúc sau giờ hiện tại. Có thể đặt 2 lượt để thử nộp lần thứ hai.

Khung giờ của ca quy định khi nào sinh viên được bắt đầu. Thời gian làm bài của đề mẫu là **75 phút** tính từ lúc bắt đầu lượt thi. Khi đề đã có người làm, em dùng chức năng tạo phiên bản mới để giữ lại nội dung và kết quả của lượt cũ.

## 5. Chạy ứng dụng sinh viên trên Genymotion

### 5.1. Kết nối máy ảo với máy tính

Em dùng Genymotion Desktop với máy ảo x86_64 chạy QEMU. Trong Android Studio, em cài SDK Platform 36 để biên dịch, còn trên Genymotion em tạo thiết bị Android 13 (API 33) với 2 CPU và 2 GB RAM. Trong phần cài đặt ADB của Genymotion, thầy/cô chọn cùng thư mục Android SDK mà Flutter đang dùng. Có thể xem đường dẫn này bằng `flutter doctor -v`. Nếu Flutter báo thiếu giấy phép Android SDK, thầy/cô chạy `flutter doctor --android-licenses` để đọc và xác nhận các điều khoản phù hợp. Sau đó, khởi động máy ảo và chờ đến khi vào màn hình chính Android.

Mở **cửa sổ PowerShell thứ hai** tại thư mục gốc dự án. Nếu SDK được cài ở vị trí khác, thầy/cô thay giá trị của `$sdk` bằng đường dẫn thực tế.

```powershell
Set-Location .\frontend
flutter doctor -v
flutter pub get --enforce-lockfile
$sdk = "$env:LOCALAPPDATA\Android\Sdk"
$adb = Join-Path $sdk 'platform-tools\adb.exe'
& $adb devices -l
flutter devices
```

Dòng máy ảo trong danh sách ADB phải có trạng thái `device`. Trên máy em, mã thiết bị là `127.0.0.1:6555`. Khi được hỏi ở lệnh tiếp theo, thầy/cô nhập mã ở cột đầu tiên của kết quả `adb devices -l` trên máy mình.

```powershell
$serial = Read-Host 'Nhập mã thiết bị Android'
& $adb -s $serial reverse tcp:8000 tcp:8000
& $adb -s $serial reverse --list
flutter run -d $serial
```

Lệnh `adb reverse` chuyển yêu cầu từ cổng 8000 trên máy ảo đến cổng 8000 trên máy tính. Nhờ vậy, ứng dụng có thể dùng địa chỉ `http://127.0.0.1:8000`. Sau mỗi lần khởi động lại máy ảo, thầy/cô kiểm tra lại mã thiết bị và chạy lại lệnh chuyển tiếp cổng. Lần chạy Flutter đầu tiên có thể mất thêm thời gian để Gradle tải thư viện.

### 5.2. Làm bài và đối chiếu kết quả

1. Tại màn hình đăng nhập, mở **Cài đặt máy chủ**, chọn **Genymotion (adb reverse)** và nhấn **Kiểm tra**. Khi thấy **Kết nối thành công**, nhấn **Lưu**. Địa chỉ chỉ cần đến cổng 8000, ứng dụng tự ghép đường dẫn API.
2. Đăng nhập bằng `sv01@toeic.edu.vn` và mật khẩu sinh viên đã nhập ở bước 2.4. Chọn đề vừa xuất bản và bắt đầu làm bài.
3. Thầy/cô có thể thử chọn, đổi và bỏ một đáp án, sau đó mở lưới câu hỏi để chuyển qua Part 6 và Part 7. Ứng dụng lưu lựa chọn theo từng câu. Nếu mạng bị ngắt, ứng dụng giữ các thay đổi chưa gửi và thử gửi lại khi có kết nối.
4. Để thử nhanh, trả lời 2 câu, chờ lưu xong rồi nhấn **Nộp bài**. Nếu còn đúng 2 câu đã chọn, thông báo xác nhận phải ghi **98 câu chưa làm**. Sau khi xác nhận, tổng số câu đúng, sai và bỏ trống phải bằng 100. Điểm hiển thị là số câu đúng trên 100.
5. Quay lại website, mở cùng đề và chọn **Thống kê**. Thầy/cô có thể đối chiếu số lượt đã chấm, điểm trung bình và 10 câu có nhiều sinh viên trả lời sai nhất. Với một đề mới chỉ có một lượt đã nộp, điểm trung bình bằng điểm của lượt đó.

Trong lúc làm bài, ứng dụng cảnh báo khi còn 10, 5 và 1 phút. Khi hết giờ, ứng dụng khóa lựa chọn. Máy chủ kiểm tra các lượt quá hạn mỗi 15 giây và tự thu bài kể cả khi sinh viên đã đóng ứng dụng. Nếu vẫn còn đáp án chưa đồng bộ, máy chủ chỉ chấm những đáp án đã nhận.

## 6. Biên dịch lại giao diện khi cần

### Website giảng viên

Nếu muốn chỉnh sửa mã React, thầy/cô giữ API ở cổng 8000 và mở một cửa sổ PowerShell khác từ thư mục gốc. Em dùng `npm ci` để cài theo `package-lock.json`.

```powershell
Set-Location .\backend\web
node --version
npm.cmd --version
npm.cmd ci
$env:VITE_API_URL = 'http://localhost:8000'
npm.cmd run dev
```

Mở địa chỉ Vite in ra, mặc định là [http://localhost:5173](http://localhost:5173). Khi muốn cập nhật bản Web do FastAPI phục vụ, thầy/cô dừng Vite bằng **Ctrl+C** rồi chạy `npm.cmd run build` trong cùng cửa sổ. Vite sẽ tạo lại nội dung thư mục `backend/api/app/frontend`. Sau đó mở lại trang chủ ở cổng 8000 và tải lại trang.

### Tạo APK cho máy ảo x86_64

Nếu muốn cài APK thay cho `flutter run`, thầy/cô dùng cửa sổ thứ hai ở thư mục `frontend` sau khi đã khai báo `$adb` và `$serial` ở bước 5.1. Nếu Flutter đang chạy, nhấn **q** để kết thúc phiên chạy trước.

```powershell
flutter build apk --debug --target-platform android-x64
& $adb -s $serial install -r .\build\app\outputs\flutter-apk\app-debug.apk
& $adb -s $serial reverse tcp:8000 tcp:8000
```

Khi ADB báo `Success`, thầy/cô mở **TOEIC Reading** trên máy ảo. Bản APK này dành cho kiến trúc x86_64.

## 7. Kiểm thử và chạy lại dự án

Em dùng các bài kiểm thử API để kiểm tra việc nhập đề, hoàn tác khi có lỗi, phân quyền, đảo câu, lưu đáp án, tự thu bài và thống kê. Trong một trường hợp kiểm thử, em đặt trước 73 câu đúng, 17 câu sai và 10 câu bỏ trống để đối chiếu kết quả chấm với điểm mong đợi là 73/100.

**Lưu ý về dữ liệu kiểm thử.** Bộ kiểm thử API xóa và tạo lại database được chỉ định. Vì vậy, em dùng tên mới có hậu tố `_Test` cho mỗi lần chạy. Tài khoản SQL cần quyền tạo database. Các lệnh sau bắt đầu từ thư mục gốc, trong một cửa sổ PowerShell riêng.

```powershell
Set-Location .\backend\api
$env:TEST_DATABASE_NAME = 'Toeic_' + (New-Guid).ToString('N') + '_Test'
Write-Host $env:TEST_DATABASE_NAME
..\.venv\Scripts\python.exe -m pytest tests -q
```

Bộ kiểm thử giữ lại database tạm sau khi chạy. Với ứng dụng sinh viên, thầy/cô mở PowerShell tại thư mục gốc rồi chạy các lệnh sau.

```powershell
Set-Location .\frontend
flutter analyze
flutter test
```

Khi kiểm tra bài, em ghi nhận **70 kiểm thử API** và **10 kiểm thử Flutter** đều đạt. Flutter Analyze không phát hiện lỗi. Các bài kiểm thử này chạy độc lập với lượt thi minh họa trong báo cáo.

**Chạy lại vào lần sau.** Thầy/cô giữ nguyên database và file `backend/.env`. Từ thư mục gốc, mở PowerShell, chạy `Set-Location .\backend\api` rồi thực hiện bước 3. Trong cửa sổ còn lại, khởi động máy ảo và thực hiện bước 5.1. Nếu ca trước đã đóng hoặc hết lượt, thầy/cô tạo ca mới trên website.

## 8. Các lỗi em thường kiểm tra khi cài trên máy khác

| Hiện tượng | Cách kiểm tra |
| --- | --- |
| uv báo phiên bản Python không phù hợp | Kiểm tra `backend/.python-version` và chạy lại bước 2.1 với Python 3.14. |
| API báo thiếu cấu hình hoặc Alembic không tìm được file | Đặt `.env` cạnh `backend/.env.example`, kiểm tra đuôi file và chạy lệnh từ `backend\api`. Nếu PowerShell đã có biến `DATABASE_URL` của dự án khác, mở phiên mới với đúng cấu hình. |
| ODBC báo `IM002` | Kiểm tra danh sách driver ở bước 2.1 và tên driver trong chuỗi kết nối. Cài SSMS riêng chưa đủ để Python kết nối qua ODBC. |
| SQL Server báo không tìm thấy máy chủ hoặc `Login failed` | Dùng SSMS thử kết nối bằng đúng tên máy chủ và tài khoản đã cấu hình. Kiểm tra dịch vụ SQL Server, quyền truy cập database và tên instance. |
| Web mở được nhưng đăng nhập thất bại | Kiểm tra API ở cổng 8000, tên database in ra sau khi tạo tài khoản và mật khẩu của đúng vai trò. |
| Upload báo sai thẻ hoặc mã sinh viên | Chọn đúng file đề Word, giữ `STUDENT_ID=2386400763`. Có thể xem quy ước trong **Upload đề Word → Đặc tả thẻ**. |
| Flutter chưa nhận máy ảo | Kiểm tra Android toolchain bằng `flutter doctor -v`, đối chiếu SDK của Genymotion với Flutter và chạy lại `adb devices -l`. |
| Máy tính vào Web được nhưng Android không kết nối | Kiểm tra `adb reverse --list` cho đúng thiết bị. Chạy lại bước 5.1 và chọn đúng địa chỉ trong **Cài đặt máy chủ**. |
| Sinh viên đăng nhập được nhưng không thấy đề | Kiểm tra đề đã xuất bản, ca đang mở, thời gian hiện tại nằm trong ca và sinh viên còn lượt thi. |
