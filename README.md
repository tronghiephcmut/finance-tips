# Bản tin sáng thị trường tài chính

Trang HTML tĩnh + script Python. Không cần server, không cần Claude API.

```
index.html          giao diện, chứa khối JSON dữ liệu (được script ghi đè)
fetch_data.py       lấy dữ liệu từ các nguồn, ghi vào index.html
sources.json        chọn nguồn (provider) cho từng khối
manual_macro.json   CPI, GDP, vùng hỗ trợ/kháng cự – số liệu không có API, nhập tay
sample_data.json    dữ liệu mẫu (theo ảnh tham khảo) để xem thử giao diện
```

## Chạy

```bash
pip install yfinance feedparser requests
python fetch_data.py            # lấy dữ liệu thật
python fetch_data.py --sample   # chỉ xem giao diện với dữ liệu mẫu
```

Mở `index.html` bằng trình duyệt. Muốn tự chạy mỗi sáng 7h30 (Linux/Mac):
`30 7 * * 1-5 cd /duong/dan/bangtin && python fetch_data.py`
Windows: Task Scheduler gọi `python fetch_data.py`.

Muốn chia sẻ: đẩy `index.html` lên GitHub Pages / Netlify (kéo-thả) hoặc gửi file.

## Nguồn dữ liệu miễn phí (gợi ý)

| Khối | Nguồn chính | Thay thế |
|---|---|---|
| Chỉ số Mỹ, châu Á, dầu, vàng thế giới, DXY, EUR/USD | Yahoo Finance qua `yfinance` (miễn phí, không cần key) | Stooq (`stooq.com/q/d/l/?s=^spx&i=d` trả CSV), FRED (key miễn phí, chính thống cho lãi suất Fed/lợi suất) |
| Lợi suất TPCP Mỹ | Yahoo `^TNX`, `^TYX` | FRED `DGS10`, `DGS2`; US Treasury Fiscal Data API |
| VN-Index, VN30, HNX-Index | `"provider": "auto"` thử lần lượt SSI → VNDirect → TCBS → Vietcap (TCBS/Vietcap đang lỗi 12/2026); chỉ số phụ trong `"extra"` | `vnstock` (đã rời PyPI, cài theo hướng dẫn tại vnstock.vn rồi đổi provider), Fireant, SSI iBoard |
| Khối ngoại, độ rộng, giá trị khớp lệnh | SSI iBoard (tự động) → số lần cập nhật trước → nhập tay `foreign` trong `manual_macro.json` | Fireant, FiinTrade (cần tài khoản) |
| Tỷ giá USD/VND | Vietcombank XML công khai | NHNN (tỷ giá trung tâm, trang web), `exchangerate.host` |
| Vàng SJC | sjc.com.vn | DOJI, PNJ (trang công khai, cần parse HTML) |
| CPI, GDP, tiền tệ | GSO (gso.gov.vn), NHNN – công bố định kỳ | World Bank API (chậm hơn) |
| Tin tức | RSS CafeF, VnExpress Kinh doanh, Google News RSS (Reuters, Bloomberg) | Vietstock RSS, Tinnhanhchungkhoan RSS |

Nguồn uy tín nhưng **không có API** (dùng để đối chiếu): CafeF, Vietstock, FiinTrade, SSI iBoard, Bloomberg, Reuters.

## Dùng trên máy (không cần GitHub)

```bash
python3 fetch_data.py --serve
```
Trang tự mở tại `http://localhost:8000/index.html`. Ở chế độ này nút **⚙ → Lưu & cập nhật** ghi thẳng
`sources.json` trên máy và lấy dữ liệu lại (30–60 giây), nút **⟳ Cập nhật ngay** cũng chạy ngay. Ctrl+C để dừng.
Mở file `index.html` trực tiếp (double-click) thì chỉ xem được, không lưu được.

## Đổi nguồn ngay trên trang

Mỗi card có nút **⚙ Nguồn**: đổi provider, thêm/bớt mã (Yahoo), thêm/bớt RSS, bật/tắt và đổi
thứ tự nguồn dự phòng (VN-Index: SSI → VNDirect → …; khối ngoại: SSI → lần cập nhật trước → nhập tay).
Dòng **Nguồn:** cuối mỗi card cho biết số liệu thực sự lấy từ đâu; ⚠ vàng = số cũ (có ghi ngày), ⚠ đỏ = lỗi.

### Nguồn riêng cho từng mã (Yahoo / CNBC / URL bất kỳ)

Trong ⚙ của các card thế giới, hàng hoá, tỷ giá: mỗi dòng mã chọn nguồn riêng.

- **Yahoo**: `^GSPC`, `GC=F`, `EURUSD=X`…  **CNBC**: `.SPX`, `.DJI`, `@GC.1`, `@LCO.1`, `EUR=`… (tra tại cnbc.com/quotes)
- **URL tuỳ chỉnh**: dán link trang/API, rồi khai báo cách lấy số:
  - API trả JSON: đường dẫn JSON, vd `$.data.price`, `$.items[0].last`
  - Trang HTML: regex có 1 nhóm, vd `"last":"([\d,.]+)"`
  - Ô "% thay đổi" tuỳ chọn (không có thì chỉ hiện giá).

Trong `sources.json` dòng này có dạng:
```json
"S&P 500": {"src": "url", "url": "https://...", "price": "$.data.last", "pct": "$.data.change_pct"}
```
Thử trước trên máy: `python fetch_data.py --test-url "https://..." --price '$.data.last'`

**Lưu ý:** investing.com, MarketWatch… chặn truy cập tự động (HTTP 403), nên không lấy được dù nhập đúng URL;
dòng đó sẽ báo lỗi trong ⚠ cuối card, các dòng khác vẫn chạy.

Nút **⟳ Cập nhật ngay** gọi workflow `update.yml` trên GitHub Actions, chờ chạy xong (1–2 phút)
rồi tự tải lại trang. Cần một lần vào **⚙ Cài đặt** nhập:

- Repo: `tronghiephcmut/finance-tips` (đã điền sẵn từ `sources.json` → `repo`)
- Token: GitHub → Settings → Developer settings → **Fine-grained tokens** → chỉ chọn repo này,
  quyền **Actions: Read and write** và **Contents: Read and write**.
  Token chỉ lưu trong trình duyệt đó (localStorage); không nhập trên máy dùng chung.

Không có token: trong hộp ⚙ Nguồn bấm **Tải sources.json**, chép đè vào repo, rồi chạy workflow.

**Ngưỡng highlight** (mặc định 3%) đổi trong ⚙ Cài đặt hoặc `alert_pct` trong `sources.json`.

Thêm loại nguồn mới (cần code): viết hàm `ten_nguon(cfg)` trong `fetch_data.py`, đăng ký vào
`PROVIDERS` và thêm tên vào `providers` của khối tương ứng trong `CATALOG`; nút ⚙ sẽ tự hiện lựa chọn mới.

## Cổ phiếu nổi bật

- **Tăng liên tiếp**: cổ phiếu HOSE tăng ≥ `streak_pct`% trong `streak_days` phiên liên tiếp (mặc định 3% · 2 phiên),
  giá trị giao dịch phiên gần nhất ≥ `min_value_bn` tỷ (mặc định 1 tỷ, để loại mã gần như không có thanh khoản).
- **VN30**: % thay đổi từng mã, nút **Ngày / Tuần / Tháng** để đổi kỳ (trình duyệt nhớ lựa chọn).
- Nguồn: TradingView scanner (toàn sàn trong 1 lần gọi; % tuần/tháng của TradingView), danh sách rổ từ SSI.
  Chuỗi > 2 phiên: lọc 2 phiên bằng TradingView rồi kiểm tra các phiên cũ hơn bằng lịch sử giá SSI.
- Chỉnh trong ⚙ của card hoặc khối `stocks` trong `sources.json` (đổi `group` sang VN100, `exchange` sang HNX…).

## Số liệu nhập tay

`manual_macro.json` – luôn ghi `as_of` (YYYY-MM-DD):
- `foreign`: chỉ dùng khi SSI và số lần trước đều lỗi; trang ghi rõ "số ngày …".
- `strategy`: hỗ trợ/kháng cự nhập tay chỉ được dùng khi `as_of` mới hơn `manual_max_age_days` (mặc định 7 ngày);
  quá hạn thì trang tự tính (pivot phiên gần nhất, đỉnh/đáy và MA 20 phiên).
  `events`: danh sách `{"date": "YYYY-MM-DD", "text": "..."}`, tự ẩn khi đã qua.

## Về Claude API

Mặc định phần "Nhận định nhanh" sinh theo quy tắc (`"takeaways": {"provider": "rules"}`), không tốn tiền.
Nếu muốn LLM viết nhận định tự nhiên hơn: đặt `"provider": "claude"`, cài `pip install anthropic`,
đặt biến môi trường `ANTHROPIC_API_KEY`. Script gọi Haiku 1 lần/lần chạy với dữ liệu rút gọn (~1.000 token), chi phí rất nhỏ.

## Lưu ý

- Yahoo và các trang HTML (SJC, VCB) có thể đổi cấu trúc; script đã bọc try/except, khi lỗi chỉ cần sửa hàm tương ứng.
- Chạy trong giờ giao dịch (9h–15h), card Chứng khoán VN ghi "Đang giao dịch · tạm tính lúc HH:MM"; sau 15h00 là giá đóng cửa.
- Đây là bản tổng hợp số liệu, không phải khuyến nghị đầu tư.
