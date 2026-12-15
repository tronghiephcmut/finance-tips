# Trạng thái công việc

Bàn giao giữa các máy và các công cụ AI. Chỉ giữ điều còn đúng và còn cần; xong hẳn thì xoá, lịch sử đã có trong Git.
Không ghi key hay thông tin riêng tư vào đây.

Cập nhật lần cuối: 2026-12-15

## Đang làm

Không có.

## Việc tiếp theo

- (Ý tưởng, chưa chốt) Tách dữ liệu khỏi `index.html` sang `data.json` để đỡ tốn token và bớt xung đột. Ảnh hưởng
  `fetch_data.py`, `summarize.py`, hai workflow ghi trang và chế độ mở file trực tiếp.

## Vấn đề đã biết

- Nguồn TCBS và Vietcap cho VN-Index đang lỗi (12/2026), để cuối thứ tự dự phòng.
- Nguồn vàng vang.today, PNJ, CafeF, chogia.vn và nguồn USD tự do tygiausd.org mới thử từ mạng Việt Nam (15/12/2026); chưa rõ có chặn IP của GitHub Actions không.
  Sau khi push, xem ⚙ của card Hàng hóa để biết nguồn nào chạy.

## Quyết định và lý do

- 2026-12-15: Quy tắc cho AI chỉ nằm ở `AGENTS.md`, kiểm tra chung bằng `check.py`, để đổi công cụ không đổi chất lượng.
- `check.py` chỉ dùng thư viện chuẩn và không gọi mạng, để máy nào cũng chạy được và không lỗi vì nguồn ngoài hỏng.
- Nút Git trong app Claude: hàng dưới ô nhập chỉ giữ chữ và nút thường (app bỏ `Select`), nên danh sách việc phải mở ở
  dải phía trên ô nhập. Logic Git chỉ nằm ở `git_menu.py`, nút chỉ gọi nó.

## Mẫu cho mục "Đang làm"

    ### Tên việc (nhánh: ...)
    - Mục tiêu / đạt khi:
    - Đã xong:
    - Còn lại, bước kế tiếp:
    - Đã kiểm tra gì, chưa kiểm tra gì:
