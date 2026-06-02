# HOTD G123 Automation Bot

Tool Python dùng Playwright để mở Cốc Cốc ở chế độ incognito, thao tác UI theo template/flow cấu hình, đọc key bằng DOM hoặc screenshot OCR, roll hết key và scan target bằng OpenCV.

## Cài đặt

```powershell
cd F:\untitled
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Không cần `playwright install` nếu dùng executable Cốc Cốc có sẵn. Nếu tool không tự tìm thấy Cốc Cốc, đặt đường dẫn trong `config.yaml`:

```yaml
browser:
  executable_path: "C:\\Program Files\\CocCoc\\Browser\\Application\\browser.exe"
```

## Chạy

Dry-run để kiểm tra flow điều hướng, không roll:

```powershell
.\.venv\Scripts\python.exe .\run_bot.py --once --dry-run
```

Chạy một session đầy đủ:

```powershell
.\.venv\Scripts\python.exe .\run_bot.py --once
```

Chạy loop vô hạn cho tới khi phát hiện target:

```powershell
.\.venv\Scripts\python.exe .\run_bot.py
```

## Cấu hình chính

`config.yaml` dùng tọa độ viewport page `455x810`, không phải tọa độ desktop có thanh address Cốc Cốc. Nếu resize hoặc layout khác, giữ viewport cố định hoặc chỉnh lại region/point trong config.

Flow hỗ trợ:

```yaml
flow:
  - "optional:close_popup"
  - "repeat:main_screen_click:3:2.0"
  - "shop_tab"
```

`optional:name` bỏ qua nếu template không thấy. `repeat:name:count:delay` click nhiều lần với delay giây.

## OCR key

Tool ưu tiên đọc DOM qua `key_reader.dom_selectors`. Nếu game render canvas, tool dùng screenshot crop vùng `key_reader.region` và digit-template OCR trong `assets/digit_templates`.

Hiện repo có seed template cho một số digit lấy từ ảnh tham chiếu. Nếu OCR fail hoặc thiếu digit, tạo thêm template từ screenshot thật:

```powershell
.\.venv\Scripts\python.exe .\tools\create_digit_templates.py `
  --image screenshots\your_screenshot.png `
  --region 415,10,40,22 `
  --value 62 `
  --out assets\digit_templates
```

`--region` là vùng chứa số key trong screenshot đã crop theo page viewport. Nếu dùng ảnh full desktop/browser thì phải cộng offset thanh browser tương ứng.

## Target detection

Target templates nằm trong `assets/target_templates`. Tool scan vùng `detector.result_region`, tách slot theo `detector.slot_grid`, match nhiều scale và có mask vùng trắng giống overlay ổ khóa.

Thêm template mới:

```powershell
.\.venv\Scripts\python.exe .\tools\crop_template.py `
  --image screenshots\roll_result.png `
  --region 120,260,70,78 `
  --out assets\target_templates\locked_dark_custom_01.png
```

Nên dùng crop sạch từ item thật, không có khung đỏ annotation.

## Logs và evidence

Log session nằm trong `logs/`. Khi phát hiện target, tool lưu screenshot bằng chứng trong `screenshots/`, phát beep terminal, tiếp tục roll hết key, rồi giữ browser mở sau khi hết key.

Nếu không phát hiện target sau khi hết key, tool đóng browser session hiện tại và restart session mới.
