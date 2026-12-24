#!/usr/bin/env python3
"""
check.py - kiểm tra chung trước khi commit, giống nhau trên mọi máy và mọi công cụ AI.

    python check.py

Chỉ dùng thư viện chuẩn, không cần mạng, không ghi vào file nào của dự án.
Trả mã 0 khi không có LỖI. "BỎ QUA" = phần đó CHƯA được kiểm tra trên máy này.
Không kiểm tra được: nguồn dữ liệu còn sống không, giao diện có đẹp/đúng không (phải tự mở trang xem).
"""
import ast, json, os, re, shutil, subprocess, sys, tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
PY_ONLINE = (3, 12)      # phiên bản Python trong .github/workflows
BLOCK = re.compile(r'(<!-- DATA_START -->\s*<script id="market-data" type="application/json">)(.*?)(</script>)', re.S)
SECRETS = re.compile(r"github_pat_[A-Za-z0-9_]{20,}|gh[pousr]_[A-Za-z0-9]{30,}|sk-ant-[A-Za-z0-9_-]{20,}|AIza[A-Za-z0-9_-]{30,}")


class Skip(Exception):
    pass


def read(name):
    with open(os.path.join(HERE, name), encoding="utf-8") as f:
        return f.read()

def git(*args):
    if not shutil.which("git"):
        raise Skip("không có git")
    r = subprocess.run(["git", "-c", "core.quotepath=off", *args], cwd=HERE, capture_output=True, encoding="utf-8")
    if r.returncode:
        raise Skip("git lỗi: " + r.stderr.strip()[:120])
    return r.stdout

def strict_json(text, name):
    def bad(c):
        raise ValueError(f"{name}: có giá trị {c}, trình duyệt không đọc được")
    return json.loads(text, parse_constant=bad)

def split_page(html):
    """-> (phần giao diện, dữ liệu)"""
    found = BLOCK.findall(html)
    assert len(found) == 1, f"phải có đúng 1 khối market-data, đang có {len(found)}"
    return BLOCK.sub(lambda m: m.group(1) + m.group(3), html), strict_json(found[0][1], "market-data")


def python_syntax():
    for name in sorted(os.listdir(HERE)):
        if name.endswith(".py"):
            ast.parse(read(name), filename=name, feature_version=PY_ONLINE)

def json_files():
    for name in sorted(os.listdir(HERE)):
        if name.endswith(".json"):
            strict_json(read(name), name)

def sources_config():
    import fetch_data as F
    cfg = json.loads(read("sources.json"))
    for block, meta in F.CATALOG.items():
        c = cfg.get(block)
        if not c:
            continue
        assert c.get("provider") in meta["providers"], f"{block}: provider '{c.get('provider')}' không có trong CATALOG"
        fns = F.PROVIDERS.get(meta["kind"])
        assert fns is None or c["provider"] in fns, f"{block}: provider '{c['provider']}' chưa đăng ký trong PROVIDERS"
        bad = set(c.get("order") or []) - set(meta.get("order_options") or [])
        assert not bad, f"{block}: nguồn dự phòng lạ {sorted(bad)}"

    def no_keys(o, path):
        for k, v in (o.items() if isinstance(o, dict) else enumerate(o) if isinstance(o, list) else ()):
            assert not (k in F.SECRET_KEYS and v), f"{path}.{k}: không ghi key vào file công khai này"
            no_keys(v, f"{path}.{k}")
    no_keys(cfg, "sources.json")

def number_format():
    import fetch_data as F
    for raw, want in (("1,234.56", 1234.56), ("1.234,56", 1234.56), ("+0,06%", 0.06), ("\u221212.3", -12.3), ("1.234.567", 1234567)):
        got = F.parse_num(raw)
        assert got == want, f"parse_num({raw!r}) = {got}, cần {want}"
    assert F.fmt_vn(1234.5) == "1.234,50", "fmt_vn phải ra kiểu Việt Nam 1.234,50"
    assert F.sfmt(0.2) == "+0,20" and F.sfmt(-0.2) == "-0,20", "sfmt sai dấu"

def build_page():
    """Dựng trang từ dữ liệu mẫu ra thư mục tạm: dữ liệu phải giữ nguyên, giao diện không bị đụng."""
    import fetch_data as F
    data = F.load("sample_data.json")
    assert F.rules_takeaways(data), "rules_takeaways không sinh được nhận định từ dữ liệu mẫu"
    data["summary"] = "thử </script> & ký tự đặc biệt"
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "page.html")
        F.write_html(json.loads(json.dumps(data)), out)
        with open(out, encoding="utf-8") as f:
            page, got = split_page(f.read())
    assert got == data, "dữ liệu đọc lại từ trang khác dữ liệu đưa vào"
    assert page == split_page(read("index.html"))[0], "write_html làm thay đổi phần giao diện"

def page_ids():
    page, _ = split_page(read("index.html"))
    missing = set(re.findall(r"\$\('([\w-]+)'\)", page)) - set(re.findall(r'\bid="([\w-]+)"', page))
    assert not missing, f"JavaScript gọi id không tồn tại: {sorted(missing)}"

def page_js():
    node = shutil.which("node")
    if not node:
        raise Skip("chưa cài Node.js, GitHub Actions sẽ kiểm tra")
    page, _ = split_page(read("index.html"))
    scripts = re.findall(r"<script>(.*?)</script>", page, re.S)
    assert scripts, "không thấy khối <script> của giao diện"
    with tempfile.TemporaryDirectory() as tmp:
        for i, js in enumerate(scripts):
            path = os.path.join(tmp, f"page{i}.js")
            with open(path, "w", encoding="utf-8") as f:
                f.write(js)
            r = subprocess.run([node, "--check", path], capture_output=True, encoding="utf-8", errors="replace")
            assert r.returncode == 0, "JavaScript sai cú pháp:\n" + r.stderr[:600]

def assessment():
    node = shutil.which("node")
    if not node:
        raise Skip("chưa cài Node.js, GitHub Actions sẽ kiểm tra")
    for args in (["--check", "danh-gia.js"], ["--check", "danh-gia-pdf.js"], ["--test", "danh-gia.test.js"]):
        r = subprocess.run([node, *args], cwd=HERE, capture_output=True, encoding="utf-8", errors="replace")
        assert r.returncode == 0, "trang đánh giá tài chính:\n" + (r.stdout + r.stderr)[-1500:]

def market_map():
    import market_map as M
    data = M.read()
    assert data.get("stocks"), "ban-do-nhiet-data.js trống hoặc sai định dạng"
    assert data["cols"] == M.COLS and all(len(s) == len(M.COLS) for s in data["stocks"]), "số cột dữ liệu không khớp COLS"
    # Hai mã, 21 phiên giả: kiểm tra phép tính bằng số nhẩm được
    days = [f"2026-01-{d:02d}" for d in range(1, 22)]
    def row(code, price, buy):
        return {"stockSymbol": code, "_ex": "HOSE", "tradingDate": "20260121", "refPrice": 10000, "matchedPrice": price, "ceiling": 10700,
                "floor": 9300, "nmTotalTradedValue": 2e9, "buyForeignValue": buy, "sellForeignValue": 1e9}
    # AAA có giá trần; BBB không khớp lệnh
    raw = {"board": [row("AAA", 10700, 3e9), row("BBB", 0, 1e9)],
           "icb": [{"industryCode": "8300", "industryLevel": "2", "vietnameseName": "Ngân hàng", "codeList": "AAA,BBB"}],
           "caps": {"AAA": [1e12, 1, 1]},
           "price": [{"code": "AAA", "date": d, "nmValue": 1e9, "adClose": 10} for d in days],
           "foreign": [{"code": "AAA", "tradingDate": d, "netVal": -1e9} for d in days],
           "prop": [{"code": "AAA", "date": d, "netVal": 1e9} for d in days[:-1]]}
    out = M.assemble(raw)
    a, b = (dict(zip(M.COLS, s)) for s in out["stocks"])
    got = {k: a[k] for k in ("d", "w", "limit", "v", "v5", "b", "f", "f5", "p", "p5", "cap")}
    assert got == {"d": 7.0, "w": 7.0, "limit": 1, "v": 2.0, "v5": 6.0, "b": 20.0, "f": 2.0, "f5": -2.0, "p": 1.0, "p5": 5.0, "cap": 1000}, f"tính sai: {got}"
    assert b["price"] == 10 and b["d"] == 0 and b["cap"] is None, "mã không khớp lệnh phải giữ giá tham chiếu"
    assert out["prop_as_of"] == {"HOSE": "2026-01-20"} and out["hist"]["HOSE"]["8300"]["p"][-1] is None, "tự doanh chưa công bố thì để trống"
    # Cả sàn không có số khối ngoại = thiếu dữ liệu, không được ghi thành 0
    gap = M.assemble(dict(raw, board=[dict(x, buyForeignValue=0, sellForeignValue=0) for x in raw["board"]], foreign=raw["foreign"][:-1]))
    g = dict(zip(M.COLS, gap["stocks"][0]))
    assert g["f"] is None and g["f5"] == -5 and gap["warn"] and gap["hist"]["HOSE"]["8300"]["f"][-1] is None, "thiếu khối ngoại phải để trống"
    # Sàn nghỉ giao dịch: dùng phiên gần nhất của sàn đó, không hiện thành 0
    off = M.assemble(dict(raw, board=raw["board"] + [dict(row("CCC", 0, 0), _ex="HNX", nmTotalTradedValue=0, sellForeignValue=0)],
                          icb=[dict(raw["icb"][0], codeList="AAA,BBB,CCC")],
                          price=raw["price"] + [{"code": "CCC", "date": d, "nmValue": 3e9 * (d < days[-1]), "adClose": 10, "pctChange": 2} for d in days]))
    c = next(dict(zip(M.COLS, s)) for s in off["stocks"] if s[0] == "CCC")
    assert off["sessions"]["HNX"] == days[-2] and c["v"] == 3 and c["d"] == 2 and off["hist"]["HNX"]["8300"]["v"][-1] is None, "sàn nghỉ giao dịch xử lý sai"
    # VNDirect lỗi: vẫn ra bản đồ, nối phiên mới vào lịch sử cũ
    raw2 = {"board": [dict(x, tradingDate="20260122") for x in raw["board"]], "price": [], "foreign": [], "prop": []}
    nxt = M.assemble(raw2, out)
    h = nxt["hist"]["HOSE"]["8300"]
    assert nxt["dates"][-2:] == ["2026-01-21", "2026-01-22"] and len(nxt["dates"]) == len(h["v"]) == 20 and h["v"][-1] == 4, "nối lịch sử sai"
    node = shutil.which("node")
    if not node:
        raise Skip("đã kiểm tra số liệu; cú pháp JavaScript cần Node.js, GitHub Actions sẽ kiểm tra")
    for name in ("ban-do-nhiet.js", "ban-do-nhiet-data.js"):
        r = subprocess.run([node, "--check", name], cwd=HERE, capture_output=True, encoding="utf-8", errors="replace")
        assert r.returncode == 0, f"{name} sai cú pháp:\n" + r.stderr[:600]

def secrets():
    names = [n for n in git("ls-files", "-z", "--cached", "--others", "--exclude-standard").split("\0") if n]
    assert ".env" not in names, ".env không được đưa vào Git"
    hits = []
    for n in names:
        try:
            if SECRETS.search(read(n)):
                hits.append(n)          # chỉ in tên file, không in key
        except (UnicodeDecodeError, OSError):
            pass
    assert not hits, f"có chuỗi giống key/token trong: {hits}"


CHECKS = [("Cú pháp Python (theo bản 3.12 chạy online)", python_syntax), ("Các file JSON", json_files),
          ("Cấu hình nguồn sources.json", sources_config), ("Đọc và định dạng số", number_format),
          ("Dựng trang từ dữ liệu mẫu", build_page), ("id mà JavaScript dùng", page_ids),
          ("Cú pháp JavaScript", page_js), ("Đánh giá tài chính", assessment), ("Bản đồ nhiệt", market_map),
          ("Không lộ key", secrets)]

def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.path.insert(0, HERE)
    failed = skipped = 0
    for title, fn in CHECKS:
        try:
            fn()
            print("ĐẠT    ", title)
        except Skip as e:
            skipped += 1
            print("BỎ QUA ", title, "-", e)
        except Exception as e:  # noqa
            failed += 1
            print("LỖI    ", title, "-", e if isinstance(e, AssertionError) else f"{type(e).__name__}: {e}")
    print(f"\n{len(CHECKS) - failed - skipped} đạt, {failed} lỗi, {skipped} bỏ qua")
    return 1 if failed else 0

if __name__ == "__main__":
    sys.exit(main())
