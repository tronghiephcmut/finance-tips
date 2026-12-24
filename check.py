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
          ("Cú pháp JavaScript", page_js), ("Đánh giá tài chính", assessment),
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
