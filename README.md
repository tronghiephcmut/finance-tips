# Bản tin sáng thị trường tài chính

Trang HTML tĩnh + script Python. Không cần server, không cần Claude API.

```
index.html          giao diện, chứa khối JSON dữ liệu (được script ghi đè)
fetch_data.py       lấy dữ liệu từ các nguồn, ghi vào index.html
sources.json        chọn nguồn (provider) cho từng khối
manual_macro.json   lãi suất, M2, vùng hỗ trợ/kháng cự – số liệu không có API, nhập tay
sample_data.json    dữ liệu mẫu (theo ảnh tham khảo) để xem thử giao diện
summarize.py        card "Tóm tắt nội dung": đọc đoạn văn / bài báo / YouTube rồi tóm tắt
summaries.json      các bản tóm tắt đã lưu (tối đa 40)
ban-do-nhiet.html   tab "Bản đồ nhiệt" (kèm ban-do-nhiet.css, ban-do-nhiet.js)
market_map.py       lấy dữ liệu cho tab đó, ghi vào ban-do-nhiet-data.js
danh-gia.html       tab "Đánh giá tài chính" (kèm danh-gia.css, danh-gia.js, danh-gia-pdf.js)
danh-gia-core.js    bộ câu hỏi, thang điểm và cách viết báo cáo
check.py            kiểm tra chung trước khi commit: python check.py
AGENTS.md           quy tắc cho mọi công cụ AI (Claude, Codex, Gemini, Cursor…)
docs/STATUS.md      việc đang làm dở, để chuyển máy hoặc chuyển công cụ AI
git_menu.py         cửa sổ nút bấm thay cho lệnh Git (nhấp đúp git-menu.bat / git-menu.command)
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
| USD/VND tự do | tygiausd.org (HTML), kèm chênh lệch giá bán so với Vietcombank | Chưa có; chogia.vn lệch với nguồn khác nên không dùng |
| Vàng SJC | vang.today (JSON) → PNJ → CafeF → sjc.com.vn → Bảo Tín Minh Châu, tự động | Số lần cập nhật trước (tối đa 3 ngày, có ghi giờ) |
| Vàng chợ đen | chogia.vn (vàng bông đẹp, đọc từ trang HTML) | Chưa có; lỗi thì bỏ dòng này |
| CPI (tháng), GDP (quý) | Cục Thống kê, API bài viết nso.gov.vn → Trading Economics, tự động | Số lần cập nhật trước → `manual_macro.json` |
| Lãi suất, M2 | Nhập tay trong `manual_macro.json` (sbv.gov.vn chặn truy cập tự động) | Lãi suất qua đêm tự ẩn sau 7 ngày kể từ `as_of` |
| Tin tức | RSS CafeF, VnExpress Kinh doanh, Google News RSS (Reuters, Bloomberg) | Vietstock RSS, Tinnhanhchungkhoan RSS |

Nguồn uy tín nhưng **không có API** (dùng để đối chiếu): CafeF, Vietstock, FiinTrade, SSI iBoard, Bloomberg, Reuters.

## Dùng trên máy (không cần GitHub)

```bash
python3 fetch_data.py --serve
```
Trang tự mở tại `http://localhost:8000/index.html`. Ở chế độ này nút **⚙ → Lưu & cập nhật** ghi thẳng
`sources.json` trên máy và lấy dữ liệu lại (30–60 giây), nút **⟳ Cập nhật ngay** cũng chạy ngay. Ctrl+C để dừng.
Mở file `index.html` trực tiếp (double-click) thì chỉ xem được, không lưu được.

## Lấy code về, đẩy code lên bằng nút bấm

Windows: nhấp đúp `git-menu.bat`. Mac: nhấp đúp `git-menu.command`. Linux: `python3 git_menu.py`.

1. **Start work**: lấy bản mới nhất, hiện việc đang dở trong `docs/STATUS.md`.
2. **View changes**: chỉ xem, không gửi gì.
3. **Save & push**: chạy `check.py`, commit, gộp bản mới của bot rồi push lên nhánh hiện tại.
   Có lỗi hoặc xung đột thì dừng, commit của bạn vẫn còn trên máy.
4. **GitHub Actions**: mở trang Actions.

Mỗi máy cần cài Git, Python và đăng nhập GitHub một lần.

Trong app Claude (tab Code), dự án này có sẵn nút **Git ▾** ở hàng dưới ô nhập: bấm vào rồi chọn một trong 4 việc trên.
Nút do `.claude/skills/git-menu/` vẽ, chỉ Claude dùng; công cụ khác thì mở menu bằng các file ở trên.

## Claude Code với model GLM (Z.ai)

Nhấp đúp `claude-glm.bat` (Mac/Linux: `python3 claude_glm.py`) để mở Claude Code trong terminal, chạy bằng GLM thay cho Claude.
Cần gói GLM Coding Plan của Z.ai và `npm install -g @anthropic-ai/claude-code`. Chương trình hỏi key mỗi lần mở; muốn khỏi nhập
lại thì thêm dòng `ZAI_API_KEY=...` vào file `.env`. Chỉ có tác dụng trong cửa sổ đó. Code và nội dung chat được gửi cho Z.ai.

## Đổi nguồn ngay trên trang

Trang không ghi nguồn dưới từng card; bấm ⚙ của card để xem nguồn đang dùng và lỗi/cảnh báo nếu có.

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

## Ngày / Tuần / Tháng và biểu đồ

- Nút **Ngày / Tuần / Tháng** ở đầu trang đổi % hiển thị cho chỉ số, vàng, dầu, BTC, USD/VND, cổ phiếu
  (đồng bộ với nút ở rổ VN30). Mục không có lịch sử giá (CPI, lãi suất, giá VCB…) vẫn hiện số theo ngày.
- **Bấm vào một ô / dòng** để mở biểu đồ: Ngày = phiên gần nhất (điểm 15 phút), Tuần = 7 ngày, Tháng = giá đóng cửa
  ~1 tháng. Rê chuột để xem giá từng thời điểm; có bảng số liệu bên dưới.
- Lịch sử lấy từ Yahoo (mã nguồn Yahoo) và SSI (chỉ số, cổ phiếu VN). Mã lấy từ CNBC hay URL tuỳ chỉnh chưa có biểu đồ.

## Vàng trong nước và chênh lệch

Card Hàng hóa & tiền tệ có 3 dòng, đơn vị triệu đồng/lượng, đều so **giá bán với giá bán**:
- **Vàng SJC bán ra**: vàng miếng SJC.
- **SJC so với thế giới**: trừ đi giá giao ngay (TradingView) × 37,5/31,1035 × USD/VND Vietcombank bán; chưa gồm thuế, phí.
- **SJC so với chợ đen**: trừ đi giá vàng bông đẹp của chogia.vn. Giá tham khảo từ một nguồn, khác loại với vàng miếng SJC.

Ghi chú dưới card nêu nguồn và giờ của từng số. Nguồn nào lỗi thì bỏ dòng tương ứng, không thay bằng số nhập tay cũ.

## Bản đồ nhiệt và dòng tiền ngành

Tab **Bản đồ nhiệt**: mọi cổ phiếu HOSE, HNX xếp theo ngành ICB. Chọn kỳ (phiên này, 5 phiên, 20 phiên), sàn và cách tính độ lớn ô
(giá trị giao dịch, vốn hóa, khối ngoại, tự doanh). Bấm tên ngành để xem nhóm nhỏ, từng mã và dòng tiền 20 phiên của ngành đó.

- **Sức hút tiền** = tỷ trọng khớp lệnh của ngành trong kỳ ÷ tỷ trọng của 20 phiên trước. So tỷ trọng nên xem được cả khi đang trong phiên.
- Nguồn: SSI (giá, khớp lệnh, khối ngoại), VNDirect (ngành, lịch sử, tự doanh), TradingView (vốn hóa). Tự doanh có sau giờ đóng cửa.
- Dữ liệu cập nhật cùng bản tin (mỗi giờ hoặc nút **⟳ Cập nhật ngay**). Chạy riêng: `python market_map.py`.

## Đánh giá tài chính cá nhân

Tab **Đánh giá tài chính** ở đầu trang: tối đa 39 câu, chấm 7 trụ cột (thang 0–10), xuất báo cáo một trang A4 qua nút
**Tải file PDF**. Chấm theo quy tắc cố định, không dùng AI. Câu trả lời chỉ nằm trong tab trình duyệt của người làm,
không gửi đi đâu và mất khi đóng tab. Gửi riêng cho người học link `danh-gia.html`.

Sửa câu hỏi hoặc điểm trong `danh-gia-core.js`, rồi chạy `node docs/tao-tai-lieu.js` để cập nhật
`docs/bo-cau-hoi-danh-gia-tai-chinh.md`.

## Sự kiện sắp diễn ra

Dưới mỗi card có dải **Sắp diễn ra** (tối đa 3 sự kiện trong 45 ngày tới, chỉ ngày + nội dung, mỗi sự kiện hiện ở một card;
rê chuột để xem giờ, nguồn, ngày dự kiến hay chính thức; card không có sự kiện thì ẩn dải này):
- Fed công bố lãi suất: lấy từ lịch chính thức federalreserve.gov (ngày giờ VN = sáng hôm sau ngày họp cuối).
- Việc làm Mỹ (NFP), Cục Thống kê công bố số liệu tháng (mặc định ngày 6), đáo hạn VN30F (thứ Năm thứ ba):
  tính theo quy luật (ngày dự kiến), có thể lệch khi trùng ngày nghỉ.
- CPI Mỹ, họp OPEC+, review ETF… chưa có nguồn tự động miễn phí ổn định: bấm **＋ Thêm** ở dải sự kiện để nhập
  (ngày, nội dung, card hiển thị). Lưu vào khối `events` trong `sources.json`.

## Tóm tắt nội dung

Dán đoạn văn, link bài báo hoặc link YouTube rồi bấm **Tóm tắt**. Chế độ `auto` thử lần lượt:

1. **Google Gemini** Flash-Lite (mặc định, miễn phí): tạo key ở https://aistudio.google.com/apikey (tài khoản Google,
   không cần thẻ). Online: thêm secret `GEMINI_API_KEY` ở Settings → Secrets and variables → Actions của repo.
   Trên máy: tạo file `.env` cạnh `fetch_data.py` với dòng `GEMINI_API_KEY=...` (đã có trong `.gitignore`, không bị đẩy lên)
   rồi chạy lại `python3 fetch_data.py --serve`. Gói miễn phí có giới hạn lượt mỗi ngày, và Google có thể dùng nội dung
   gửi lên để cải thiện sản phẩm. Google đổi tên model thì script tự chọn model Flash-Lite mới nhất.
2. **Claude Haiku 5.5** (trả phí, ~25 đồng/bài): secret `ANTHROPIC_API_KEY`; trên máy `ant auth login`.
3. Không có key nào: **trích câu quan trọng**, không dùng AI.

(GitHub Models đã ngừng hoạt động từ 30/07/2026 nên không dùng được.)

Khi một cách lỗi hoặc hết lượt, trang tự chuyển sang cách sau và ghi chú lý do dưới bản tóm tắt.
Chọn cố định một cách trong ⚙ của card. Không ghi key vào `sources.json` (file công khai).

- YouTube: dùng phụ đề nếu có (cần `pip install youtube-transcript-api`). Video không có phụ đề: nếu có `GEMINI_API_KEY`
  thì Gemini nghe thẳng video (chỉ video công khai; video dài tốn nhiều token nên dễ hết lượt miễn phí trong ngày),
  không có key thì dùng phần mô tả video nếu đủ dài.
- Cài thêm trên máy: `pip install trafilatura youtube-transcript-api` (không cài vẫn chạy, đọc bài kém hơn).
- **Lưu ý:** trên trang online, nội dung và bản tóm tắt hiện công khai, và nằm trong log Actions nếu repo công khai;
  tối đa 60.000 ký tự khi gửi qua GitHub.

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
