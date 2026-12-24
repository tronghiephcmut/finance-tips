#!/usr/bin/env python3
"""
market_map.py - dữ liệu cho tab "Bản đồ nhiệt": từng cổ phiếu, ngành ICB, dòng tiền 20 phiên.

    python market_map.py            # ghi ban-do-nhiet-data.js (fetch_data.py cũng tự gọi)

Nguồn: SSI iBoard (giá, giá trị khớp lệnh, khối ngoại trong phiên), VNDirect (ngành ICB, lịch sử, tự doanh),
TradingView (vốn hóa). SSI lỗi thì giữ nguyên dữ liệu cũ; nguồn khác lỗi thì phần đó để trống hoặc dùng số cũ, có ghi cảnh báo.
"""
import datetime as dt, json, os, re, sys, time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "ban-do-nhiet-data.js")
PREFIX = "window.MARKET_MAP = "
VND = "https://api-finfo.vndirect.com.vn/v4/"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/140 Safari/537.36"}
EXCHANGES = ("HOSE", "HNX")
DAYS = 20
# Tên ICB cấp 2 viết gọn cho vừa ô
SHORT = {"2300": "Xây dựng & Vật liệu", "2700": "Hàng & DV công nghiệp", "3300": "Ô tô & phụ tùng", "3500": "Thực phẩm & Đồ uống",
         "3700": "Hàng cá nhân & gia dụng", "5300": "Bán lẻ", "5500": "Truyền thông", "7500": "Điện, nước & khí đốt"}
# Các cột của mỗi cổ phiếu trong "stocks" (giá trị tính bằng tỷ đồng)
#   v/f/p: khớp lệnh, khối ngoại ròng, tự doanh ròng; không số = phiên mới nhất, 5/20 = tổng 5/20 phiên gần nhất
#   b: tổng khớp lệnh 20 phiên TRƯỚC phiên mới nhất, làm mức nền để so sánh
COLS = ["code", "name", "ex", "sec", "sub", "price", "limit", "d", "w", "m", "cap", "v", "v5", "v20", "b", "f", "f5", "f20", "p", "p5", "p20"]


# ---------------------------------------------------------------- Lấy dữ liệu
def _get(url, **params):
    import requests
    last = None
    for attempt in range(2):
        try:
            r = requests.get(url, params=params, headers=UA, timeout=25)
            r.raise_for_status()
            return r.json()
        except Exception as e:  # noqa
            last = e
            time.sleep(1 + attempt)
    raise last

def _vnd(path, **params):
    rows, page = [], 1
    while True:
        j = _get(VND + path, size=10000, page=page, **params)
        rows += j.get("data") or []
        if page >= int(j.get("totalPages") or 1) or page >= 5:
            return rows
        page += 1

def fetch_board(ex):
    rows = _get(f"https://iboard-query.ssi.com.vn/stock/exchange/{ex.lower()}").get("data") or []
    return [x for x in rows if x.get("stockType") == "s"]

def fetch_caps():
    import requests
    r = requests.post("https://scanner.tradingview.com/vietnam/scan", headers=UA, timeout=25, json={
        "filter": [{"left": "exchange", "operation": "in_range", "right": list(EXCHANGES)}],
        "columns": ["name", "market_cap_basic", "Perf.W", "Perf.1M"], "range": [0, 3000], "markets": ["vietnam"]})
    out = {x["d"][0]: x["d"][1:] for x in r.json().get("data") or []}
    if not out:
        raise RuntimeError("TradingView trả danh sách trống")
    return out

def fetch_all():
    """-> (dữ liệu thô, cảnh báo). Bảng giá SSI là bắt buộc, các phần khác có thể thiếu."""
    since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=50)).strftime("%Y-%m-%d")
    jobs = {"icb": lambda: _vnd("industry_classification"), "caps": fetch_caps}
    for ex in EXCHANGES:
        jobs["board", ex] = lambda ex=ex: fetch_board(ex)
        jobs["price", ex] = lambda ex=ex: _vnd("stock_prices", q=f"floor:{ex}~type:STOCK~date:gte:{since}", fields="code,date,nmValue,adClose,pctChange", sort="date:desc")
        jobs["foreign", ex] = lambda ex=ex: _vnd("foreigns", q=f"floor:{ex}~type:STOCK~tradingDate:gte:{since}", fields="code,tradingDate,netVal", sort="tradingDate:desc")
        jobs["prop", ex] = lambda ex=ex: _vnd("proprietary_trading", q=f"floor:{ex}~type:STOCK~date:gte:{since}", fields="code,date,netVal", sort="date:desc")
    raw, warn = {"board": [], "price": [], "foreign": [], "prop": []}, []
    names = {"icb": "phân ngành (VNDirect)", "caps": "vốn hóa (TradingView)", "price": "lịch sử giá (VNDirect)",
             "foreign": "lịch sử khối ngoại (VNDirect)", "prop": "tự doanh (VNDirect)"}
    with ThreadPoolExecutor(5) as pool:
        futures = {k: pool.submit(fn) for k, fn in jobs.items()}
        for k, fu in futures.items():
            kind, ex = k if isinstance(k, tuple) else (k, "")
            try:
                res = fu.result()
                if not res:
                    raise RuntimeError("danh sách trống")
            except Exception as e:  # noqa
                if kind == "board":
                    raise RuntimeError(f"SSI {ex}: {type(e).__name__}: {str(e)[:100]}")
                warn.append(f"Không lấy được {names[kind]} {ex}: {type(e).__name__}".replace(" :", ":"))
                continue
            if kind == "board":
                raw["board"] += [dict(x, _ex=ex) for x in res]
            elif kind in ("icb", "caps"):
                raw[kind] = res
            else:
                raw[kind] += res
    return raw, warn


# ---------------------------------------------------------------- Tính toán (hàm thuần, check.py thử được không cần mạng)
def _f(x, k):
    try:
        return float(x.get(k) or 0)
    except (TypeError, ValueError):
        return 0.0

def _r(v, n=2):
    return None if v is None else round(v, n)

def _ddmm(iso):
    return f"{iso[8:]}.{iso[5:7]}"

def _by_day(rows, date_key, val_key, scale=1.0):
    out = {}
    for x in rows:
        if x.get(val_key) is not None:
            out.setdefault(x[date_key], {})[x["code"]] = float(x[val_key]) / scale
    return out

def _icb(rows, prev):
    """-> (tên ngành, tên nhóm nhỏ, {mã: (ngành, nhóm)})"""
    if not rows:
        old = {s[0]: (s[3], s[4]) for s in prev.get("stocks", [])}
        return prev.get("sectors") or {}, prev.get("subs") or {}, old
    names, subs, sec_of, sub_of = {}, {}, {}, {}
    for x in rows:
        code, lv = str(x["industryCode"]).zfill(4), str(x["industryLevel"])
        name = re.sub(r"\s+", " ", x.get("vietnameseName") or "").strip()
        target = {"2": (names, sec_of), "3": (subs, sub_of)}.get(lv)
        if target:
            target[0][code] = SHORT.get(code, name) if lv == "2" else name
            for c in (x.get("codeList") or "").split(","):
                target[1][c.strip()] = code
    return names, subs, {c: (s, sub_of.get(c)) for c, s in sec_of.items()}

def assemble(raw, prev=None, warn=None):
    prev, warn = prev or {}, list(warn or [])
    board = raw["board"]
    day = max((str(x.get("tradingDate") or "") for x in board), default="")
    if not re.fullmatch(r"\d{8}", day):
        raise RuntimeError("SSI không ghi ngày giao dịch")
    as_of = f"{day[:4]}-{day[4:6]}-{day[6:]}"
    if sum(_f(x, "nmTotalTradedValue") for x in board) <= 0:
        raise LookupError("phiên mới chưa có giao dịch")
    names, subs, icb = _icb(raw.get("icb"), prev)
    if not icb:
        raise RuntimeError("không có phân ngành")
    caps, old = raw.get("caps") or {}, {s[0]: dict(zip(COLS, s)) for s in prev.get("stocks", [])}

    val = _by_day(raw["price"], "date", "nmValue", 1e9)
    adj = _by_day(raw["price"], "date", "adClose")
    chg = _by_day(raw["price"], "date", "pctChange")
    fgn = _by_day(raw["foreign"], "tradingDate", "netVal", 1e9)
    prop = _by_day(raw["prop"], "date", "netVal", 1e9)
    ex_of = {x.get("stockSymbol"): x["_ex"] for x in board}
    on_day = [x for x in board if str(x.get("tradingDate")) == day]
    traded_ex = {x["_ex"] for x in on_day if _f(x, "nmTotalTradedValue") > 0}
    ssi_foreign = {x["_ex"] for x in on_day if x["_ex"] in traded_ex and (_f(x, "buyForeignValue") or _f(x, "sellForeignValue"))}
    # Ngày có số của từng sàn. Cả sàn toàn 0 nghĩa là nghỉ giao dịch hoặc nguồn thiếu số, không coi là một phiên bình thường.
    vhas = {(d, ex_of.get(c)) for d, t in val.items() for c, v in t.items() if v}
    fhas = {(d, ex_of.get(c)) for d, t in fgn.items() for c, v in t.items() if v}
    cur, past, fdays, pdays = {}, {}, {}, {}     # theo sàn: phiên mới nhất, 20 phiên trước đó, các phiên có khối ngoại / tự doanh
    for ex in EXCHANGES:
        days = sorted(d for d in val if d < as_of and (d, ex) in vhas)
        if ex not in traded_ex and days:
            cur[ex] = days.pop()
            warn.append(f"{ex} không có giao dịch phiên {_ddmm(as_of)}, đang hiện phiên {_ddmm(cur[ex])}")
        else:
            cur[ex] = as_of
        past[ex] = days[-DAYS:]
        if days and len(past[ex]) < DAYS:
            warn.append(f"Lịch sử giá {ex} chỉ có {len(days)} phiên")
        fdays[ex] = sorted(d for d in fgn if d <= cur[ex] and (d, ex) in fhas and not (d == as_of and ex in ssi_foreign))
        if ex not in ssi_foreign and cur[ex] not in fdays[ex]:
            warn.append(f"Nguồn chưa có khối ngoại {ex} phiên {_ddmm(cur[ex])}, tổng 5 và 20 phiên tính đến phiên có số gần nhất")
        # Tự doanh công bố sau giờ đóng cửa: trong phiên thì "mới nhất" là phiên trước.
        pdays[ex] = [d for d in past[ex] + [cur[ex]] if d in prop]
    prop_as_of = {ex: d[-1] for ex, d in pdays.items() if d}

    def total(table, days, code):
        return sum(table.get(d, {}).get(code, 0) for d in days)

    stocks, seen = [], {}
    for x in board:
        code, ex = x.get("stockSymbol"), x["_ex"]
        if not code:
            continue
        if code not in icb:
            seen.setdefault("_missing", []).append(code)
            continue
        live = cur[ex] == as_of and str(x.get("tradingDate")) == day
        ref, price, limit = _f(x, "refPrice"), _f(x, "matchedPrice") if live else 0, 0
        if price and _f(x, "ceiling") and price >= _f(x, "ceiling"):
            limit = 1
        elif price and _f(x, "floor") and price <= _f(x, "floor"):
            limit = -1
        price = price or ref
        if cur[ex] == as_of:
            d = (price / ref - 1) * 100 if ref else 0
            v = _f(x, "nmTotalTradedValue") / 1e9 if live else 0
        else:              # sàn nghỉ: lấy phiên gần nhất của sàn đó từ VNDirect
            d, v = chg.get(cur[ex], {}).get(code, 0), val[cur[ex]].get(code, 0)
        now = (_f(x, "buyForeignValue") - _f(x, "sellForeignValue")) / 1e9 if live and ex in ssi_foreign else 0
        f = now if ex in ssi_foreign else total(fgn, [cur[ex]], code) if cur[ex] in fdays[ex] else None
        before, days_p = past[ex], pdays[ex]
        full = len(before) == DAYS

        def foreign(n):    # tổng n phiên gần nhất có số
            k = n - 1 if ex in ssi_foreign else n
            return _r(now + total(fgn, fdays[ex][-k:], code)) if len(fdays[ex]) >= k else None

        def move(n):       # % qua n phiên, theo giá đã điều chỉnh cổ tức/chia tách
            if len(before) < n:
                return None
            a, b = adj[before[-n]].get(code), adj[before[-1]].get(code)
            return ((b / a) * (1 + d / 100) - 1) * 100 if a and b else None
        w, m = move(5), move(DAYS)
        cap = caps.get(code)
        if not raw["price"] and cap:
            w, m = cap[1], cap[2]
        cap_bn = cap[0] / 1e9 if cap and cap[0] else (old.get(code) or {}).get("cap")
        stocks.append([code, x.get("companyNameVi") or code, ex, *icb[code], _r(price / 1000), limit, _r(d), _r(w), _r(m), _r(cap_bn, 0),
                       _r(v), _r(v + total(val, before[-4:], code)) if len(before) >= 4 else None, _r(v + total(val, before[-19:], code)) if full else None,
                       _r(total(val, before, code)) if full else (old.get(code) or {}).get("b"),
                       _r(f), foreign(5), foreign(20),
                       *(_r(total(prop, days_p[-n:], code)) if days_p else None for n in (1, 5, 20))])
    if seen.get("_missing"):
        ms = seen["_missing"]
        warn.append(f"{len(ms)} mã chưa có phân ngành, đã bỏ qua: {', '.join(ms[:8])}")

    # Dòng tiền từng ngành theo phiên: {sàn: {ngành: {v, f, p}}}
    dates = sorted({d for ex in EXCHANGES for d in past[ex] + [cur[ex]]} | {as_of})[-DAYS:]
    if raw["price"]:
        hist = {ex: {} for ex in EXCHANGES}
        for s in stocks:
            row = dict(zip(COLS, s))
            ex, code = row["ex"], row["code"]
            h = hist[ex].setdefault(row["sec"], {k: [None] * len(dates) for k in "vfp"})
            for i, dd in enumerate(dates):
                today = dd == as_of and cur[ex] == as_of
                for k, ok, x in (("v", today or (dd, ex) in vhas, row["v"] if today else val.get(dd, {}).get(code, 0)),
                                 ("f", dd in fdays[ex] or (today and ex in ssi_foreign), row["f"] if today else fgn.get(dd, {}).get(code, 0)),
                                 ("p", dd in pdays[ex], prop.get(dd, {}).get(code, 0))):
                    if ok:
                        h[k][i] = (h[k][i] or 0) + (x or 0)
        for secs in hist.values():
            for h in secs.values():
                for k in "vfp":
                    h[k] = [_r(v, 1) for v in h[k]]
    else:
        dates, hist = _append_history(prev, stocks, as_of)
    stocks.sort(key=lambda s: -s[COLS.index("v")])
    used = {s[3] for s in stocks}
    return {"as_of": as_of, "sessions": cur, "prop_as_of": prop_as_of, "generated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "warn": warn, "sectors": {k: v for k, v in names.items() if k in used},
            "subs": {k: v for k, v in subs.items() if k in {s[4] for s in stocks}},
            "dates": dates, "hist": hist, "cols": COLS, "stocks": stocks}

def _append_history(prev, stocks, as_of):
    """VNDirect lỗi: nối phiên mới vào lịch sử ngành đã lưu, phần tự doanh để trống."""
    dates, hist = list(prev.get("dates") or []), json.loads(json.dumps(prev.get("hist") or {}))
    if as_of in dates:
        keep = dates.index(as_of)
    else:
        keep = len(dates)
    dates = dates[:keep] + [as_of]
    now = {}
    for s in stocks:
        row = dict(zip(COLS, s))
        a = now.setdefault((row["ex"], row["sec"]), [0.0, 0.0])
        a[0] += row["v"]
        a[1] = None if row["f"] is None else a[1] + row["f"]
    for (ex, sec), (v, f) in now.items():
        h = hist.setdefault(ex, {}).setdefault(sec, {k: [None] * keep for k in "vfp"})
        old_p = h["p"][keep] if len(h["p"]) > keep else None
        for k, x in (("v", round(v, 1)), ("f", _r(f, 1)), ("p", old_p)):
            h[k] = (h[k][:keep] + [None] * (keep - len(h[k])) + [x])[-DAYS:]
    return dates[-DAYS:], hist


# ---------------------------------------------------------------- Ghi file
def read(path=OUT):
    try:
        with open(path, encoding="utf-8") as f:
            return json.loads(f.read()[len(PREFIX):].rstrip().rstrip(";"))
    except Exception:  # noqa
        return {}

def write(data, path=OUT):
    """Mỗi cổ phiếu một dòng để Git chỉ lưu phần thay đổi."""
    c = lambda o: json.dumps(o, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    head = {k: v for k, v in data.items() if k != "stocks"}
    text = PREFIX + c(head)[:-1] + ',"stocks":[\n' + ",\n".join(c(s) for s in data["stocks"]) + "\n]};\n"
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)

def update(path=OUT):
    """-> danh sách cảnh báo. Không ném lỗi: bản đồ nhiệt hỏng không được làm hỏng bản tin."""
    prev = read(path)
    try:
        raw, warn = fetch_all()
        data = assemble(raw, prev, warn)
    except LookupError:          # trước giờ mở cửa: giữ số phiên gần nhất
        return []
    except Exception as e:  # noqa
        msg = f"Bản đồ nhiệt: {type(e).__name__}: {str(e)[:160]}"
        if prev.get("stocks"):
            prev["warn"] = ["Lần cập nhật gần nhất bị lỗi, đang hiện số cũ"]
            write(prev, path)
        return [msg]
    write(data, path)
    return [f"Bản đồ nhiệt: {w}" for w in data["warn"]]

if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    for w in update():
        print("  cảnh báo:", w)
    d = read()
    print("Đã ghi", OUT, "-", len(d.get("stocks", [])), "mã, phiên", d.get("as_of"))
