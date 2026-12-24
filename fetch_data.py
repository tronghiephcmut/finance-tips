#!/usr/bin/env python3
"""
fetch_data.py - lấy dữ liệu thị trường từ nguồn miễn phí và đổ vào index.html

Cách dùng:
    pip install yfinance feedparser requests
    python fetch_data.py                 # lấy dữ liệu thật, ghi index.html
    python fetch_data.py --sample        # dùng sample_data.json (xem thử giao diện)
    python fetch_data.py --out out.html  # ghi ra file khác

Mỗi khối dữ liệu trong sources.json có "provider". Danh mục khối, card hiển thị và
provider hợp lệ nằm ở CATALOG bên dưới; trang web đọc CATALOG để hiện bảng chỉnh nguồn
cho từng card. Thêm nguồn mới: viết hàm nhận (cfg) trả về dữ liệu, đăng ký vào PROVIDERS.
Nguồn nào lỗi thì khối đó để trống (hoặc dùng số lần trước, có ghi ngày), lỗi ghi ở cuối card.
"""
import argparse, html, json, math, os, re, sys, time, datetime as dt

HERE = os.path.dirname(os.path.abspath(__file__))
VN_TZ = dt.timezone(dt.timedelta(hours=7))

def now_vn():
    return dt.datetime.now(VN_TZ)

def load(name):
    with open(os.path.join(HERE, name), encoding="utf-8") as f:
        return json.load(f)

ERRORS = []
def safe(name, fn, *a, **k):
    try:
        return fn(*a, **k)
    except Exception as e:  # noqa
        ERRORS.append(f"{name}: {type(e).__name__}: {str(e)[:300]}")
        return None

def sanitize_json(obj):
    if isinstance(obj, float):
        return None if (math.isnan(obj) or math.isinf(obj)) else obj
    if isinstance(obj, dict):
        return {k: sanitize_json(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [sanitize_json(x) for x in obj]
    return obj

def fmt_vn(n, d=2):
    s = f"{n:,.{d}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")

def sfmt(n, d=2):
    """Số có dấu, định dạng Việt Nam: +1.234,56 / -0,20"""
    return ("+" if n > 0 else "") + fmt_vn(n, d)

def ddmm(iso):
    try:
        return dt.date.fromisoformat(iso).strftime("%d.%m")
    except Exception:  # noqa
        return iso or ""

def no_comments(d):
    return {k: v for k, v in (d or {}).items() if not str(k).startswith("_")}

_UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/124 Safari/537.36",
       "Accept": "application/json, text/plain, */*", "Accept-Language": "vi,en;q=0.9"}
TIMEOUT = 12

# ----------------------------------------------------------------- Giá chứng khoán / hàng hoá / tỷ giá
# Mỗi mã trong "symbols" có thể lấy từ nguồn riêng:
#   "S&P 500": "^GSPC"                                   -> dùng provider của khối (yahoo / cnbc)
#   "S&P 500": {"src": "cnbc", "code": ".SPX"}           -> CNBC
#   "S&P 500": {"src": "url", "url": "https://...",      -> trang/API bất kỳ không chặn truy cập tự động
#               "price": "$.data.last" hoặc regex có 1 nhóm (...),
#               "pct" / "change" / "prev": (tuỳ chọn) cách lấy % thay đổi / mức thay đổi / giá đóng cửa trước}
QUOTE_SRC_NAMES = {"yahoo": "Yahoo Finance", "cnbc": "CNBC", "tradingview": "TradingView", "url": "URL tuỳ chỉnh"}

def parse_num(s):
    """'1,234.56' / '1.234,56' / '+0,06%' / '−12.3' -> float"""
    if isinstance(s, (int, float)):
        return float(s)
    t = re.sub(r"[%+\s\u00a0]", "", str(s)).replace("\u2212", "-")
    t = re.sub(r"[^0-9,.\-]", "", t)
    if "," in t and "." in t:
        t = t.replace(".", "").replace(",", ".") if t.rfind(",") > t.rfind(".") else t.replace(",", "")
    elif "," in t:
        parts = t.split(",")
        t = t.replace(",", "") if len(parts) > 2 or len(parts[-1]) == 3 else t.replace(",", ".")
    elif t.count(".") > 1:
        t = t.replace(".", "")
    if t in ("", "-"):
        raise ValueError(f"không đọc được số từ '{s}'")
    return float(t)

def extract(text, js, pat):
    """pat bắt đầu bằng '$' = đường dẫn JSON ($.a.b[0].c); còn lại = regex (lấy nhóm 1 nếu có)."""
    if pat.startswith("$"):
        if js is None:
            raise ValueError("trang không trả JSON, hãy dùng regex")
        cur = js
        for key, idx in re.findall(r"\.([^.\[\]]+)|\[(\d+)\]", pat[1:]):
            cur = cur[int(idx)] if idx else cur[key]
        return cur
    m = re.search(pat, text, re.S)
    if not m:
        raise ValueError(f"regex không khớp: {pat[:60]}")
    return m.group(1) if m.groups() else m.group(0)

# Lịch sử giá cho biểu đồ popup: HIST[key] = {"d": [[ngày, giá đóng cửa]...] ~1 tháng,
#                                               "i": [[phút epoch, giá]...] 15 phút ~7 ngày}
HIST = {}
MAX_INTRA = 220

def _thin(pts, n=MAX_INTRA):
    if len(pts) <= n:
        return pts
    step = len(pts) / n
    out = [pts[int(i * step)] for i in range(n)]
    return out if out[-1] == pts[-1] else out + [pts[-1]]

def _rnd(v):
    a = abs(v)
    return round(v, 2 if a >= 100 else 3 if a >= 1 else 5)

def period_pct(last, daily, days):
    """% thay đổi so với giá đóng cửa gần nhất trước/đúng mốc (ngày cuối - days)."""
    if not daily or last is None:
        return None
    target = (dt.date.fromisoformat(daily[-1][0]) - dt.timedelta(days=days)).isoformat()
    base = [v for d, v in daily if d <= target]
    return round((last / base[-1] - 1) * 100, 2) if base and base[-1] else None

def put_hist(key, daily, intra):
    """Lưu lịch sử; trả về (w, m) tính từ chuỗi ngày."""
    daily = [(d, v) for d, v in daily if v is not None and not math.isnan(v)]
    intra = [(t, v) for t, v in intra if v is not None and not math.isnan(v)]
    if len(daily) < 2 and len(intra) < 2:
        return None, None
    last_d = daily[-1][0] if daily else None
    HIST[key] = {"d": [[d, _rnd(v)] for d, v in daily if not last_d or d >= (dt.date.fromisoformat(last_d) - dt.timedelta(days=33)).isoformat()],
                 "i": _thin([[int(t // 60), _rnd(v)] for t, v in intra if not intra or t >= intra[-1][0] - 7 * 86400])}
    last = intra[-1][1] if intra else daily[-1][1]
    return period_pct(last, daily, 7), period_pct(last, daily, 30)

def _yahoo_batch(codes):
    """Một lần gọi cho mọi mã Yahoo: giá ngày 3 tháng + giá 15 phút 7 ngày."""
    import yfinance as yf, pandas as pd
    kw = dict(progress=False, group_by="ticker", auto_adjust=False, threads=True)
    daily = yf.download(codes, period="3mo", interval="1d", **kw)
    try:
        intra = yf.download(codes, period="7d", interval="15m", **kw)
    except Exception:  # noqa
        intra = None
    def series(df, c):
        if df is None or df.empty:
            return None
        if isinstance(df.columns, pd.MultiIndex):
            return df[c]["Close"].dropna() if c in df.columns.get_level_values(0) else None
        return df["Close"].dropna()
    out = {}
    for c in codes:
        d, i = series(daily, c), series(intra, c)
        out[c] = {"daily": [(str(ix)[:10], float(v)) for ix, v in d.items()] if d is not None else [],
                  "intra": [(int(ix.timestamp()), float(v)) for ix, v in i.items()] if i is not None else []}
    return out

def _ssi_raw(sym, res, days):
    import requests
    now = int(time.time())
    r = requests.get("https://iboard-api.ssi.com.vn/statistics/charts/history",
                     params={"resolution": res, "symbol": sym, "from": now - 86400 * days, "to": now},
                     headers=_UA, timeout=TIMEOUT)
    d = r.json().get("data") or {}
    return list(zip(d.get("t") or [], d.get("c") or []))

def ssi_hist(sym, value=None):
    """Lịch sử mã Việt Nam từ SSI trong 1 lần gọi (giá 15 phút ~30 ngày -> suy ra giá đóng cửa từng ngày).
    value: giá đang hiển thị, để đổi đơn vị (SSI trả cổ phiếu theo nghìn đồng)."""
    pts = _ssi_raw(sym, "15", 31) or _ssi_raw(sym, "15", 28)
    daily_raw = [] if pts else _ssi_raw(sym, "1D", 45)
    if not pts and not daily_raw:
        raise RuntimeError(f"SSI không có lịch sử {sym}")
    last = (pts or daily_raw)[-1][1]
    k = 10 ** round(math.log10(value / last)) if value and last else 1
    intra = [(t, c * k) for t, c in pts]
    if pts:
        by_day = {}
        for t, c in intra:
            by_day[dt.datetime.fromtimestamp(t, VN_TZ).date().isoformat()] = c
        daily = sorted(by_day.items())
    else:
        daily = [(_bar_date(t), c * k) for t, c in daily_raw]
    return put_hist(f"vn:{sym}", daily, intra)

def ssi_hist_many(items):
    """items: [(mã, giá)] -> {mã: (w, m)}; chạy song song."""
    from concurrent.futures import ThreadPoolExecutor
    def one(it):
        try:
            return it[0], ssi_hist(*it)
        except Exception:  # noqa
            return it[0], (None, None)
    with ThreadPoolExecutor(12) as ex:
        return dict(ex.map(one, items))

def _q_cnbc_many(codes):
    import requests
    r = requests.get("https://quote.cnbc.com/quote-html-webservice/restQuote/symbolType/symbol",
                     params={"symbols": "|".join(codes), "requestMethod": "itv", "noform": 1, "partnerId": 2,
                             "fund": 1, "exthrs": 1, "output": "json"}, headers=_UA, timeout=TIMEOUT)
    qs = r.json()["FormattedQuoteResult"]["FormattedQuote"]
    out = {}
    for q in (qs if isinstance(qs, list) else [qs]):
        try:
            last = parse_num(q["last"])
            # previous_day_closing của CNBC bằng giá hiện tại sau giờ đóng cửa -> ưu tiên "change"
            prev = last - parse_num(q["change"]) if q.get("change") not in (None, "", "UNCH") else (
                last if q.get("change") == "UNCH" else parse_num(q["previous_day_closing"]))
            d = str(q.get("last_time", ""))[:10] or None
            out[q.get("symbol")] = (last, prev, d)
        except Exception:  # noqa
            pass
    return out

def _q_tradingview(code):
    """TradingView, mã dạng SÀN:MÃ (FX_IDC:USDVND, SP:SPX, TVC:GOLD, HOSE:FPT). Tra mã: tradingview.com/symbols/..."""
    import requests
    if ":" not in code:
        raise RuntimeError(f"mã TradingView cần dạng SÀN:MÃ (vd FX_IDC:{code.upper()}), không phải '{code}'")
    r = requests.get("https://scanner.tradingview.com/symbol", params={"symbol": code, "fields": "close,change_abs,Perf.W,Perf.1M"},
                     headers=_UA, timeout=TIMEOUT)
    j = r.json()
    if r.status_code >= 400 or j.get("close") is None:
        raise RuntimeError(f"TradingView không có mã {code}" + (f" ({j.get('code')})" if j.get("code") else ""))
    last = float(j["close"])
    return last, last - float(j.get("change_abs") or 0), {"w": j.get("Perf.W"), "m": j.get("Perf.1M")}

def _q_url(spec):
    import requests
    r = requests.get(spec["url"], headers={**_UA, **(spec.get("headers") or {})}, timeout=spec.get("timeout", 20))
    if r.status_code >= 400:
        raise RuntimeError(f"HTTP {r.status_code}" + (" – trang chặn truy cập tự động" if r.status_code in (401, 403, 429) else ""))
    try:
        js = r.json()
    except Exception:  # noqa
        js = None
    if not spec.get("price"):
        raise RuntimeError("chưa khai báo cách lấy giá (price)")
    last = parse_num(extract(r.text, js, spec["price"]))
    prev = None
    if spec.get("prev"):
        prev = parse_num(extract(r.text, js, spec["prev"]))
    elif spec.get("change"):
        prev = last - parse_num(extract(r.text, js, spec["change"]))
    elif spec.get("pct"):
        prev = last / (1 + parse_num(extract(r.text, js, spec["pct"])) / 100)
    return last, prev, None

def quotes(cfg):
    """Trả về {label: {value, change, pct}}; mỗi mã lấy theo nguồn riêng của nó."""
    default = cfg.get("provider", "yahoo")
    rows = []
    for label, spec in (cfg.get("symbols") or {}).items():
        spec = {"src": default, "code": spec} if isinstance(spec, str) else dict(spec)
        spec.setdefault("src", "url" if spec.get("url") else default)
        rows.append((label, spec))
    cnbc_codes = [s["code"] for _, s in rows if s["src"] == "cnbc" and s.get("code")]
    cn, warn = {}, []
    if cnbc_codes:
        try:
            cn = _q_cnbc_many(cnbc_codes)
        except Exception as e:  # noqa
            warn.append(f"CNBC: {type(e).__name__}: {str(e)[:80]}")
    ycodes = [s["code"] for _, s in rows if s["src"] == "yahoo" and s.get("code")]
    yh = {}
    if ycodes:
        try:
            yh = _yahoo_batch(ycodes)
        except Exception as e:  # noqa
            warn.append(f"Yahoo: {type(e).__name__}: {str(e)[:80]}")
    out, used, dates = {}, set(), []
    for label, s in rows:
        src = s["src"]
        extra = {}
        try:
            if src == "yahoo":
                h = yh.get(s["code"]) or {}
                dl = h.get("daily") or []
                if len(dl) < 2:
                    raise RuntimeError("không có dữ liệu")
                last, prev, d = dl[-1][1], dl[-2][1], dl[-1][0]
                w, m = put_hist(f"y:{s['code']}", dl, h.get("intra") or [])
                extra = {"w": w, "m": m, "h": f"y:{s['code']}" if f"y:{s['code']}" in HIST else None}
            elif src == "cnbc":
                if s.get("code") not in cn:
                    raise RuntimeError(f"CNBC không có mã {s.get('code')}")
                last, prev, d = cn[s["code"]]
            elif src == "tradingview":
                last, prev, perf = _q_tradingview(s["code"])
                d = None
                extra = {"w": perf.get("w"), "m": perf.get("m")}
                ex_, _, sym = s["code"].partition(":")
                try:   # biểu đồ: mã Việt Nam lấy lịch sử SSI, tỷ giá FX_IDC:XXXYYY lấy Yahoo XXXYYY=X
                    if ex_.upper() in ("HOSE", "HNX", "UPCOM"):
                        ssi_hist(sym, last)
                        extra["h"] = f"vn:{sym}"
                    elif ex_.upper() == "FX_IDC" and len(sym) == 6:
                        h = _yahoo_batch([sym + "=X"])[sym + "=X"]
                        put_hist(f"y:{sym}=X", h["daily"], h["intra"])
                        extra["h"] = f"y:{sym}=X" if f"y:{sym}=X" in HIST else None
                except Exception:  # noqa
                    pass
            elif src == "url":
                last, prev, d = _q_url(s)
            else:
                raise RuntimeError(f"nguồn '{src}' không hỗ trợ")
            if math.isnan(last):
                raise RuntimeError("giá trống")
            q = {"label": label, "value": round(last, 4 if abs(last) < 10 else 2)}
            if prev:
                q.update(change=round(last - prev, 4 if abs(last) < 10 else 2), pct=round((last / prev - 1) * 100, 2))
            for k_, v_ in extra.items():
                if v_ is not None:
                    q[k_] = round(v_, 2) if isinstance(v_, float) else v_
            out[label] = q
            used.add(QUOTE_SRC_NAMES.get(src, src) if src != "url" else (re.sub(r"^www\.", "", s["url"].split("/")[2]) if "//" in s["url"] else "URL"))
            if d:
                dates.append(d)
        except Exception as e:  # noqa
            warn.append(f"{label} ({QUOTE_SRC_NAMES.get(src, src)}): {str(e)[:100]}")
    if not out:
        raise RuntimeError("không mã nào có dữ liệu; " + "; ".join(warn))
    out["_src"] = " + ".join(sorted(used))
    out["_as_of"] = max(dates) if dates else None
    if warn:
        out["_warn"] = warn
    return out

# ----------------------------------------------------------------- Chỉ số VN: nhiều nguồn, thử lần lượt
INDEX_LABELS = {"VNINDEX": "VN-Index", "VN30": "VN30", "HNXINDEX": "HNX-Index", "HNX30": "HNX30",
                "VN100": "VN100", "VNMIDCAP": "VNMidcap", "VNSMALLCAP": "VNSmallcap"}

def _bar_date(t):
    """Timestamp -> ngày theo giờ Việt Nam (đúng cả khi nguồn dùng 00:00 UTC hay 00:00 giờ VN)."""
    return dt.datetime.fromtimestamp(int(t), VN_TZ).date().isoformat()

def _bars(dates, c, h=None, l=None, v=None):
    out = {}
    for i, d in enumerate(dates):
        if i >= len(c) or c[i] is None:
            continue
        cl = float(c[i])
        out[d] = {"date": d, "c": cl,
                  "h": float(h[i]) if h and i < len(h) and h[i] is not None else cl,
                  "l": float(l[i]) if l and i < len(l) and l[i] is not None else cl,
                  "v": float(v[i]) if v and i < len(v) and v[i] is not None else None}
    bars = [out[k] for k in sorted(out)]
    if len(bars) < 2:
        raise RuntimeError("ít hơn 2 phiên")
    return bars

def _snip(r):
    return r.text[:120].replace("\n", " ")

def idx_tcbs(sym, frm, to):
    import requests
    r = requests.get("https://apipubaws.tcbs.com.vn/stock-insight/v2/stock/bars-long-term",
                     params={"ticker": sym, "type": "index", "resolution": "D", "from": frm, "to": to},
                     headers=_UA, timeout=TIMEOUT)
    rows = r.json().get("data") or []
    if not rows:
        raise RuntimeError("TCBS trống: " + _snip(r))
    return _bars([x["tradingDate"][:10] for x in rows], [x["close"] for x in rows],
                 [x.get("high") for x in rows], [x.get("low") for x in rows], [x.get("volume") for x in rows])

def idx_vietcap(sym, frm, to):
    import requests
    r = requests.post("https://trading.vietcap.com.vn/api/chart/OHLCChart/gap-chart",
                      json={"timeFrame": "ONE_DAY", "symbols": [sym], "from": frm, "to": to},
                      headers={**_UA, "Content-Type": "application/json"}, timeout=TIMEOUT)
    j = r.json()
    d = j[0] if isinstance(j, list) else j
    if not d.get("c"):
        raise RuntimeError("Vietcap trống: " + _snip(r))
    return _bars([_bar_date(t) for t in d["t"]], d["c"], d.get("h"), d.get("l"), d.get("v"))

def idx_ssi(sym, frm, to):
    import requests
    r = requests.get("https://iboard-api.ssi.com.vn/statistics/charts/history",
                     params={"resolution": "1D", "symbol": sym, "from": frm, "to": to},
                     headers=_UA, timeout=TIMEOUT)
    j = r.json()
    d = j.get("data", j)
    if not d.get("c"):
        raise RuntimeError("SSI trống: " + _snip(r))
    return _bars([_bar_date(t) for t in d["t"]], d["c"], d.get("h"), d.get("l"), d.get("v"))

def idx_vndirect(sym, frm, to):
    import requests
    r = requests.get("https://dchart-api.vndirect.com.vn/dchart/history",
                     params={"resolution": "D", "symbol": sym, "from": frm, "to": to},
                     headers=_UA, timeout=TIMEOUT)
    j = r.json()
    if not j.get("c"):
        raise RuntimeError("VNDirect trống: " + _snip(r))
    return _bars([_bar_date(t) for t in j["t"]], j["c"], j.get("h"), j.get("l"), j.get("v"))

INDEX_SOURCES = {"ssi": idx_ssi, "vndirect": idx_vndirect, "tcbs": idx_tcbs, "vietcap": idx_vietcap}
SOURCE_NAMES = {"ssi": "SSI iBoard", "vndirect": "VNDirect", "tcbs": "TCBS", "vietcap": "Vietcap",
                "previous": "lần cập nhật trước", "manual": "nhập tay",
                "sjc": "SJC", "btmc": "Bảo Tín Minh Châu", "pnj": "PNJ", "vangtoday": "vang.today", "cafef": "CafeF"}

def _quote(sym, bars):
    last, prev = bars[-1]["c"], bars[-2]["c"]
    return {"label": INDEX_LABELS.get(sym.upper(), sym), "sym": sym, "value": round(last, 2),
            "change": round(last - prev, 2), "pct": round((last / prev - 1) * 100, 2)}

def _assemble_index(cfg, fetch, src_name):
    """fetch(sym) -> (tên nguồn, bars). Gom chỉ số chính + chỉ số phụ (cfg["extra"])."""
    sym = cfg.get("symbol", "VNINDEX")
    days = cfg.get("history_days", 6)
    look = max(days, cfg.get("lookback", 20))
    src, bars = fetch(sym)
    extra, warn = [], []
    for s in cfg.get("extra", []):
        try:
            _, b = fetch(s)
            q = _quote(s, b)
            if b[-1]["date"] != bars[-1]["date"]:
                q["date"] = b[-1]["date"]
            extra.append(q)
        except Exception as e:  # noqa
            warn.append(f"{s}: {str(e)[:80]}")
    res = {"index": _quote(sym, bars),
           "history": [{"d": ddmm(b["date"]), "v": round(b["c"], 2)} for b in bars[-days:]],
           "bars": [{k: (round(v, 2) if isinstance(v, float) and k != "v" else v) for k, v in b.items()} for b in bars[-look:]],
           "date": bars[-1]["date"], "volume": bars[-1]["v"], "extra": extra,
           "_src": src_name(src), "_as_of": bars[-1]["date"]}
    if warn:
        res["_warn"] = warn
    return res

def vn_index_auto(cfg):
    """Thử lần lượt các nguồn trong cfg["order"]; nguồn nào trả dữ liệu thì dùng."""
    look = max(cfg.get("history_days", 6), cfg.get("lookback", 20))
    now = int(time.time())
    frm = now - 86400 * (look * 2 + 10)
    order = cfg.get("order") or list(INDEX_SOURCES)

    def fetch(sym):
        errs = []
        for name in order:
            if name not in INDEX_SOURCES:
                errs.append(f"{name}: không có nguồn này"); continue
            try:
                return name, INDEX_SOURCES[name](sym, frm, now)
            except Exception as e:  # noqa
                errs.append(f"{name}: {type(e).__name__}: {str(e)[:100]}")
        raise RuntimeError(" | ".join(errs))
    return _assemble_index(cfg, fetch, lambda s: SOURCE_NAMES.get(s, s))

def vnstock_index(cfg):
    """Tùy chọn: gói vnstock (đã rời PyPI, cài theo hướng dẫn vnstock.vn)."""
    from vnstock import Vnstock
    look = max(cfg.get("history_days", 6), cfg.get("lookback", 20))
    end = dt.date.today()
    start = end - dt.timedelta(days=look * 2 + 10)

    def fetch(sym):
        st = Vnstock().stock(symbol=sym, source=cfg.get("source", "VCI"))
        df = st.quote.history(start=str(start), end=str(end), interval="1D").rename(columns=str.lower)
        col = lambda k: df[k].astype(float).tolist() if k in df else None  # noqa
        return "vnstock", _bars([str(x)[:10] for x in df["time"]], col("close"), col("high"), col("low"), col("volume"))
    return _assemble_index(cfg, fetch, lambda s: f"vnstock ({cfg.get('source', 'VCI')})")

# ----------------------------------------------------------------- Khối ngoại
def previous_data():
    """Dữ liệu đang nhúng trong index.html (lần cập nhật trước)."""
    try:
        with open(os.path.join(HERE, "index.html"), encoding="utf-8") as f:
            m = re.search(r'<script id="market-data" type="application/json">(.*?)</script>', f.read(), re.S)
        return json.loads(m.group(1).replace("<\\/", "</")) if m else {}
    except Exception:  # noqa
        return {}

def foreign_manual(cfg):
    """Nhập tay trong manual_macro.json (mục "foreign"); nên ghi "as_of": "YYYY-MM-DD"."""
    m = load("manual_macro.json").get("foreign")
    if not m:
        raise RuntimeError("chưa có mục 'foreign' trong manual_macro.json")
    return {**no_comments(m), "_src": "nhập tay"}

def foreign_previous(cfg):
    fo = (previous_data().get("vn_market") or {}).get("foreign")
    src = (fo or {}).get("src") or ""
    if not fo or fo.get("total") is None or not fo.get("as_of") or "nhập tay" in src:
        raise RuntimeError("lần trước không có số khối ngoại tự động")
    if not src.startswith("lần cập nhật trước"):
        src = f"lần cập nhật trước ({src})" if src else "lần cập nhật trước"
    return {**{k: v for k, v in fo.items() if k not in ("src", "stale")}, "_src": src}

def _board(exchanges):
    import requests
    rows = []
    for ex in exchanges:
        r = requests.get(f"https://iboard-query.ssi.com.vn/stock/exchange/{ex}", headers=_UA, timeout=TIMEOUT)
        rows += r.json().get("data") or []
    if not rows:
        raise RuntimeError("SSI trả bảng giá trống")
    dates = sorted({str(x.get("tradingDate")) for x in rows if x.get("tradingDate")})
    if dates:
        rows = [x for x in rows if str(x.get("tradingDate")) == dates[-1]]
    d = dates[-1] if dates else ""
    as_of = f"{d[:4]}-{d[4:6]}-{d[6:8]}" if re.fullmatch(r"\d{8}", d) else None
    return rows, as_of

def _num(x, k):
    try:
        return float(x.get(k) or 0)
    except (TypeError, ValueError):
        return 0.0

def foreign_ssi(cfg):
    """Bảng giá SSI iBoard: giá trị mua/bán khối ngoại từng mã, độ rộng, giá trị khớp lệnh."""
    top = cfg.get("top", 3)
    exs = cfg.get("exchanges") or ["hose"]
    rows, as_of = _board(exs)
    keys = {k.lower(): k for k in rows[0].keys()}
    buy_k = next((keys[k] for k in ("buyforeignvalue", "fbvalue", "foreignbuyvalue") if k in keys), None)
    sell_k = next((keys[k] for k in ("sellforeignvalue", "fsvalue", "foreignsellvalue") if k in keys), None)
    if not (buy_k and sell_k):
        raise RuntimeError("không thấy cột khối ngoại; các cột: " + ", ".join(list(keys.values())[:40]))
    gross = sum(_num(x, buy_k) + _num(x, sell_k) for x in rows)
    if gross == 0:
        raise RuntimeError("SSI chưa có giao dịch khối ngoại trong phiên (trước giờ mở cửa?)")
    data = [(x.get("stockSymbol") or x.get("ss") or x.get("symbol"), (_num(x, buy_k) - _num(x, sell_k)) / 1e9) for x in rows]
    data.sort(key=lambda x: x[1])
    stocks = [x for x in rows if x.get("stockType") in (None, "s")]
    res = {"total": round(sum(v for _, v in data), 1),
           "buy": [{"code": c, "value": round(v, 1)} for c, v in data[::-1] if v > 0][:top],
           "sell": [{"code": c, "value": round(v, 1)} for c, v in data if v < 0][:top],
           "as_of": as_of, "scope": "+".join(e.upper() for e in exs),
           "breadth": {"up": sum(1 for x in stocks if _num(x, "priceChange") > 0),
                       "down": sum(1 for x in stocks if _num(x, "priceChange") < 0),
                       "flat": sum(1 for x in stocks if _num(x, "priceChange") == 0)},
           "value": round(sum(_num(x, "nmTotalTradedValue") for x in rows) / 1e9, 0),
           "_src": "SSI iBoard"}
    return res

def vnstock_foreign(cfg):
    """Top mua/bán ròng khối ngoại qua vnstock (API thay đổi theo phiên bản)."""
    from vnstock import Vnstock
    top = cfg.get("top", 3)
    tr = Vnstock().stock(symbol="VNINDEX", source=cfg.get("source", "VCI")).trading
    for name in ("foreign_trade", "price_board"):
        fn = getattr(tr, name, None)
        if not fn:
            continue
        try:
            df = fn()
        except Exception:  # noqa
            continue
        cols = [c for c in df.columns if "foreign" in str(c).lower() and "net" in str(c).lower()]
        if not cols:
            continue
        df = df[[c for c in df.columns if str(c).lower() in ("symbol", "ticker")][0:1] + [cols[0]]]
        df.columns = ["code", "value"]
        df["value"] = df["value"].astype(float) / 1e9
        df = df.sort_values("value")
        return {"sell": [{"code": r.code, "value": round(r.value, 1)} for r in df.head(top).itertuples() if r.value < 0],
                "buy": [{"code": r.code, "value": round(r.value, 1)} for r in df.tail(top)[::-1].itertuples() if r.value > 0],
                "total": round(float(df["value"].sum()), 1), "as_of": now_vn().date().isoformat(), "_src": "vnstock"}
    raise RuntimeError("phiên bản vnstock này không có dữ liệu khối ngoại")

FOREIGN_SOURCES = {"ssi": foreign_ssi, "previous": foreign_previous, "manual": foreign_manual}

def foreign_auto(cfg):
    errs = []
    for name in cfg.get("order") or ["ssi", "previous", "manual"]:
        fn = FOREIGN_SOURCES.get(name)
        if not fn:
            errs.append(f"{name}: không có nguồn này"); continue
        try:
            res = fn(cfg)
            if errs:
                res["_warn"] = errs
            return res
        except Exception as e:  # noqa
            errs.append(f"{name}: {str(e)[:120]}")
    raise RuntimeError(" | ".join(errs))

# ----------------------------------------------------------------- Lọc cổ phiếu: chuỗi tăng liên tiếp + % ngày/tuần/tháng của rổ VN30
def stocks_tradingview(cfg):
    """TradingView scanner: toàn bộ cổ phiếu một sàn trong 1 lần gọi (giá các phiên trước, % tuần, % tháng, GTGD).
    Danh sách mã của rổ (VN30) lấy từ SSI iBoard."""
    import requests
    n = max(1, min(int(cfg.get("streak_days", 2)), 10))
    thr = float(cfg.get("streak_pct", 3))
    min_val = float(cfg.get("min_value_bn", 1))
    ex = cfg.get("exchange", "HOSE").upper()
    k = min(n, 2)   # TradingView chỉ trả close[1], close[2]
    cols = ["name", "close", "Perf.W", "Perf.1M", "Value.Traded"] + [f"close[{i}]" for i in range(1, k + 1)]
    r = requests.post("https://scanner.tradingview.com/vietnam/scan", headers=_UA, timeout=20, json={
        "filter": [{"left": "exchange", "operation": "equal", "right": ex},
                   {"left": "type", "operation": "equal", "right": "stock"}],
        "columns": cols, "range": [0, 2000], "markets": ["vietnam"]})
    rows = [dict(zip(cols, x["d"])) for x in (r.json().get("data") or [])]
    if not rows:
        raise RuntimeError("TradingView trả danh sách trống: " + _snip(r))
    stocks, missing = {}, 0
    for d in rows:
        closes = [d.get("close")] + [d.get(f"close[{i}]") for i in range(1, k + 1)]
        if any(c in (None, 0) for c in closes[:2]):
            continue
        days = []      # % từng phiên, phiên cũ trước -> hôm nay sau
        for i in range(k, 0, -1):
            a, b = closes[i - 1], closes[i]
            days.append(round((a / b - 1) * 100, 2) if a and b else None)
        if None in days:
            missing += 1
        stocks[d["name"]] = {"code": d["name"], "close": d["close"], "days": days,
                             "d": days[-1], "w": round(d["Perf.W"], 2) if d.get("Perf.W") is not None else None,
                             "m": round(d["Perf.1M"], 2) if d.get("Perf.1M") is not None else None,
                             "value": round((d.get("Value.Traded") or 0) / 1e9, 1)}
    streak = [x for x in stocks.values()
              if None not in x["days"] and all(v >= thr for v in x["days"]) and x["value"] >= min_val]
    if n > 2:   # kiểm tra các phiên cũ hơn bằng lịch sử SSI, chỉ cho số ít mã đã qua vòng 2 phiên
        now = int(time.time())
        keep = []
        for x in streak:
            try:
                bars = idx_ssi(x["code"], now - 86400 * (n * 2 + 10), now)
                c = [b["c"] for b in bars][-(n + 1):]
                if len(c) < n + 1:
                    continue
                x["days"] = [round((c[i] / c[i - 1] - 1) * 100, 2) for i in range(1, n + 1)]
                if all(v >= thr for v in x["days"]):
                    keep.append(x)
            except Exception:  # noqa
                missing += 1
        streak = keep
    streak.sort(key=lambda x: -sum(x["days"]))
    res = {"exchange": ex, "streak_days": n, "streak_pct": thr, "min_value_bn": min_val,
           "streak": streak[: int(cfg.get("max_items", 20))], "streak_total": len(streak), "_src": "TradingView"}
    warn = []
    if missing:
        warn.append(f"{missing} mã thiếu dữ liệu giá các phiên trước, đã bỏ qua")
    grp = cfg.get("group", "VN30")
    if grp:
        try:
            g = requests.get(f"https://iboard-query.ssi.com.vn/stock/group/{grp}", headers=_UA, timeout=TIMEOUT).json()
            codes = [x.get("stockSymbol") for x in g.get("data") or []]
        except Exception as e:  # noqa
            codes = [x["code"] for x in ((previous_data().get("stocks") or {}).get("group") or [])]
            warn.append(f"danh sách {grp} từ SSI lỗi ({type(e).__name__}), dùng danh sách lần trước")
        res["group_name"] = grp
        res["group"] = sorted((stocks[c] for c in codes if c in stocks), key=lambda x: -(x["d"] or 0))
        res["_src"] = f"TradingView + SSI (rổ {grp})"
    if warn:
        res["_warn"] = warn
    return res

# ----------------------------------------------------------------- Tỷ giá, vàng
def vietcombank_fx(cfg):
    import requests, xml.etree.ElementTree as ET
    r = requests.get("https://portal.vietcombank.com.vn/Usercontrols/TVPortal.TyGia/pXML.aspx", timeout=20)
    root = ET.fromstring(r.content)
    for e in root.iter("Exrate"):
        if e.get("CurrencyCode") == "USD":
            return {"usd_buy": float(e.get("Buy").replace(",", "")),
                    "usd_sell": float(e.get("Sell").replace(",", "")), "_src": "Vietcombank"}
    raise RuntimeError("không thấy USD trong XML")

def tygiausd_free(cfg):
    """USD/VND thị trường tự do ở tygiausd.org. Trang không ghi giờ cập nhật nên "at" là lúc lấy."""
    import requests
    r = requests.get("https://tygiausd.org/", headers=_UA, timeout=20)
    row = re.search(r"<h3>\s*USD chợ đen\s*</h3>(.*?)</tr>", r.content.decode("utf-8", "replace"), re.S)
    nums = re.findall(r"<td[^>]*>\s*([\d,]+)", row.group(1)) if row else []
    if len(nums) != 2:
        raise RuntimeError("tygiausd.org đổi cấu trúc trang, không đọc được giá USD tự do")
    buy, sell = (float(n.replace(",", "")) for n in nums)
    if not 0 < buy <= sell < 1.1 * buy:
        raise RuntimeError(f"giá bất thường {buy}/{sell}")
    return {"usd_buy": buy, "usd_sell": sell, "at": now_vn().strftime("%H:%M %d.%m"), "_src": "tygiausd.org"}

# ----------------------------------------------------------------- CPI, GDP (Cục Thống kê, nso.gov.vn)
NSO_API = "https://www.nso.gov.vn/wp-json/wp/v2/posts"
VN_MONTHS = {w: i for i, w in enumerate(("một", "hai", "ba", "tư", "năm", "sáu", "bảy", "tám", "chín", "mười", "mười một", "mười hai"), 1)}
_PCT = r"(tăng|giảm)(?: nhẹ)? ([\d,]+)%"

def _nso_text(s):
    s = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s)))
    return re.sub(r"(?<=[\d,]) +(?=[\d,]*%)", "", re.sub(r"(?<=\d) +(?=%)", "", s)).strip()   # trang hay tách số: "5,6 0 %"

def _signed(m):
    return (-1 if m[1] == "giảm" else 1) * float(m[2].replace(",", "."))

def parse_cpi(title, text):
    """Bài "Chỉ số giá tiêu dùng… tháng X… năm Y" -> {month, year, yoy, mom, avg}; avg là bình quân từ đầu năm."""
    t = re.search(r"tháng (mười hai|mười một|mười|\w+)", title.lower())
    month = VN_MONTHS.get(t[1]) or (int(t[1]) if t and t[1].isdigit() else None) if t else None
    year = re.search(r"năm (\d{4})\s*$", title)
    head = re.split(r"Chỉ số giá vàng|Trong mức (?:tăng|giảm)", text)[0]
    yoy = (re.search(r"So với cùng kỳ năm trước, CPI tháng [^,.;\d]*?" + _PCT, head)
           or re.search(_PCT + r" so với cùng kỳ năm", head))
    mom = re.search(_PCT + r" so với tháng trước", head)
    avg = re.search(r"(?:Bình quân|Tính chung)[^.;]*?CPI " + _PCT, head)
    if not (month and 1 <= month <= 12 and year and yoy):
        raise RuntimeError("Cục Thống kê đổi cách viết, không đọc được CPI")
    return {"month": month, "year": int(year[1]), "yoy": _signed(yoy),
            "mom": _signed(mom) if mom else None, "avg": _signed(avg) if avg else None}

def parse_gdp(text):
    """Báo cáo kinh tế - xã hội theo quý -> {quarter, year, yoy}."""
    m = re.search(r"\(GDP\) quý (IV|I{1,3})/(\d{4})([^.%]*?)([\d,]+)% so với cùng kỳ", text)
    if not m:
        raise RuntimeError("Cục Thống kê đổi cách viết, không đọc được GDP")
    value = float(m[4].replace(",", "."))
    return {"quarter": m[1], "year": int(m[2]), "yoy": -value if re.search(r"giảm\s*$", m[3]) else value}

def _nso_get(path="", **params):
    """Tên miền nso.gov.vn đôi lúc không phân giải được, nên thử lại vài lần."""
    import requests
    for wait in (3, 6, None):
        try:
            r = requests.get(NSO_API + path, params=params, headers=_UA, timeout=25)
            if "json" not in r.headers.get("content-type", ""):
                raise RuntimeError(f"nso.gov.vn không trả dữ liệu (HTTP {r.status_code})")
            return r.json()
        except requests.ConnectionError:
            if wait is None:
                raise
            time.sleep(wait)

def _nso_post(search, want):
    """Bài mới nhất có tiêu đề thoả want(): tìm theo tiêu đề trước, rồi chỉ tải nội dung một bài."""
    for p in _nso_get(search=search, orderby="date", per_page=50, _fields="id,date,title"):
        title = _nso_text(p["title"]["rendered"])
        if want(title.lower()):
            c = _nso_get(f"/{p['id']}", _fields="content")
            return title, _nso_text(c["content"]["rendered"]), p["date"][:10]
    raise RuntimeError(f"nso.gov.vn không có bài '{search}'")

EN_MONTHS = {m: i for i, m in enumerate(("January", "February", "March", "April", "May", "June", "July", "August",
                                         "September", "October", "November", "December"), 1)}

def parse_te_cpi(text):
    """"Inflation Rate in Vietnam decreased to 3.14 percent in November from 5.09 percent in October of 2026"."""
    m = re.search(r"Inflation Rate in Vietnam [a-z ]+(-?[\d.]+) percent in ([A-Z][a-z]+)(?: from -?[\d.]+ percent in ([A-Z][a-z]+))? of (\d{4})", text)
    if not m or m[2] not in EN_MONTHS:
        raise RuntimeError("Trading Economics đổi cách viết, không đọc được CPI")
    month, before = EN_MONTHS[m[2]], EN_MONTHS.get(m[3], 0)
    return {"month": month, "year": int(m[4]) + (1 if before > month else 0), "yoy": float(m[1])}   # năm ghi theo tháng trước

def parse_te_gdp(text):
    m = re.search(r"\(GDP\) in Vietnam (\w+) ([\d.]+) percent in the (first|second|third|fourth) quarter of (\d{4}) over the same quarter", text)
    if not m:
        raise RuntimeError("Trading Economics đổi cách viết, không đọc được GDP")
    return {"quarter": {"first": "I", "second": "II", "third": "III", "fourth": "IV"}[m[3]], "year": int(m[4]),
            "yoy": -float(m[2]) if m[1] in ("contracted", "shrank", "decreased") else float(m[2])}

def _te_page(slug):
    import requests
    r = requests.get(f"https://tradingeconomics.com/vietnam/{slug}", headers=_UA, timeout=25)
    if r.status_code != 200:
        raise RuntimeError(f"Trading Economics HTTP {r.status_code}")
    return _nso_text(re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", r.text))

def nso_macro(cfg):
    """CPI theo tháng và GDP theo quý: Cục Thống kê → Trading Economics → số lần cập nhật trước."""
    prev, out, warn = previous_data().get("vn_macro_auto") or {}, {}, []
    def cpi():
        title, text, day = _nso_post("chỉ số giá tiêu dùng chỉ số giá vàng", lambda t: t.startswith("chỉ số giá tiêu dùng"))
        return {**parse_cpi(title, text), "published": day}
    def gdp():
        _, text, day = _nso_post("báo cáo tình hình kinh tế xã hội quý", lambda t: t.startswith("báo cáo tình hình kinh tế") and " quý " in t)
        return {**parse_gdp(text), "published": day}
    te = {"cpi": lambda: parse_te_cpi(_te_page("inflation-cpi")), "gdp": lambda: parse_te_gdp(_te_page("gdp-growth-annual"))}
    period = lambda v: (v["year"], v.get("month") or ("I", "II", "III", "IV").index(v["quarter"]))
    for key, name, fn in (("cpi", "CPI", cpi), ("gdp", "GDP", gdp)):
        for src, get in (("Cục Thống kê", fn), ("Trading Economics", te[key])):
            try:
                out[key] = {**get(), "src": src}
                break
            except Exception as e:  # noqa
                warn.append(f"{name}, {src}: {type(e).__name__}: {str(e)[:120]}")
        if prev.get(key) and (key not in out or period(prev[key]) > period(out[key])):
            out[key] = prev[key]
            warn.append(f"{name}: dùng số lần cập nhật trước")
    if not out:
        raise RuntimeError("; ".join(warn))
    if out.get("cpi"):                    # tháng trước thường có số trong khoảng ngày 3-6
        now, c = now_vn(), out["cpi"]
        if now.year * 12 + now.month - (c["year"] * 12 + c["month"]) > (1 if now.day > 10 else 2):
            warn.append(f"CPI mới nhất là tháng {c['month']}/{c['year']}, có thể đã có số mới hơn")
    return {**out, "_src": " + ".join(dict.fromkeys(v.get("src", "Cục Thống kê") for v in out.values())), "_warn": warn,
            "_as_of": max((v["published"] for v in out.values() if v.get("published")), default=None)}

def _gold_sjc_api():
    import requests
    r = requests.post("https://sjc.com.vn/GoldPrice/Services/PriceService.ashx",
                      headers={**_UA, "X-Requested-With": "XMLHttpRequest"}, timeout=TIMEOUT)
    rows = r.json().get("data") or []
    row = next((x for x in rows if "1L" in str(x.get("TypeName", ""))), rows[0] if rows else None)
    if not row:
        raise RuntimeError("không có dòng")
    return {"buy": float(row["BuyValue"]) / 1e6, "sell": float(row["SellValue"]) / 1e6, "src": "SJC"}

def _gold_btmc():
    """Bảo Tín Minh Châu - API JSON công khai, vào được từ nước ngoài, có cả giá SJC."""
    import requests
    r = requests.get("http://api.btmc.vn/api/BTMCAPI/getpricebtmc",
                     params={"key": "3kd8ub1llcg9t45hnoh8hmn7t5kc2v"}, headers=_UA, timeout=TIMEOUT)
    rows = r.json().get("DataList", {}).get("Data", [])
    def field(x, name):  # các khóa dạng "@n_1", "@pb_1"...
        return next((v for k, v in x.items() if k.startswith("@" + name + "_")), None)
    sjc = next((x for x in rows if "SJC" in str(field(x, "n")).upper()), None)
    if not sjc:
        raise RuntimeError("BTMC không có dòng SJC")
    return {"buy": float(field(sjc, "pb")) / 1e6, "sell": float(field(sjc, "ps")) / 1e6, "src": "BTMC"}

def _gold_pnj():
    """API giá vàng của PNJ (nghìn đồng/chỉ), có cả vàng miếng SJC."""
    import requests
    r = requests.get("https://edge-api.pnj.io/ecom-frontend/v1/get-gold-price", params={"zone": "00"}, headers=_UA, timeout=TIMEOUT)
    row = next((x for x in r.json().get("data") or [] if x.get("masp") == "SJC"), None)
    if not row:
        raise RuntimeError("PNJ không có dòng SJC")
    return {"buy": float(row["giamua"]) / 100, "sell": float(row["giaban"]) / 100, "src": "PNJ"}

def _gold_vangtoday():
    """vang.today - JSON công khai, tổng hợp giá các thương hiệu; SJL1L10 = vàng miếng SJC."""
    import requests
    j = requests.get("https://www.vang.today/api/prices", headers=_UA, timeout=TIMEOUT).json()
    x = j["prices"]["SJL1L10"]
    return {"buy": float(x["buy"]) / 1e6, "sell": float(x["sell"]) / 1e6, "src": "vang.today",
            "at": dt.datetime.fromtimestamp(int(j["timestamp"]), VN_TZ).strftime("%Y-%m-%d %H:%M")}

def _gold_cafef():
    """Bảng giá vàng của CafeF (nghìn đồng/chỉ)."""
    import requests
    r = requests.get("https://cafef.vn/du-lieu/Ajax/ajaxgoldprice.ashx", params={"index": 11}, headers=_UA, timeout=TIMEOUT)
    x = next((x for x in r.json().get("Data") or [] if str(x.get("name", "")).startswith("Vàng miếng SJC")), None)
    if not x:
        raise RuntimeError("CafeF không có dòng SJC")
    return {"buy": float(x["buyPrice"]) / 100, "sell": float(x["sellPrice"]) / 100, "src": "CafeF", "at": x["lastUpdated"][:16]}

def _gold_previous():
    g = previous_data().get("vn_gold") or {}
    if not g.get("at"):
        raise RuntimeError("lần cập nhật trước không có giá vàng")
    return {"buy": g["buy"], "sell": g["sell"], "src": g["src"], "at": g["at"], "stale": True}

def _gold_manual():
    m = load("manual_macro.json").get("vn_gold") or {}
    if not m.get("as_of"):
        raise RuntimeError("số nhập tay chưa ghi as_of")
    return {"buy": m["buy"], "sell": m["sell"], "src": "nhập tay", "at": m["as_of"], "stale": True}

GOLD_SOURCES = {"vangtoday": _gold_vangtoday, "pnj": _gold_pnj, "cafef": _gold_cafef, "sjc": _gold_sjc_api,
                "btmc": _gold_btmc, "previous": _gold_previous, "manual": _gold_manual}
GOLD_MAX_AGE = 3          # ngày; giá cũ hơn thì bỏ, thử nguồn khác
OZ_PER_LUONG = 37.5 / 31.1034768

def sjc_gold(cfg):
    """Giá vàng miếng SJC (triệu đồng/lượng). Thử lần lượt theo cfg["order"]; "at" = lúc nguồn cập nhật (hoặc lúc lấy)."""
    errs = []
    for name in cfg.get("order") or list(GOLD_SOURCES):
        try:
            res = GOLD_SOURCES[name]()
            res.setdefault("at", now_vn().strftime("%Y-%m-%d %H:%M"))
            if not _fresh(res["at"][:10], GOLD_MAX_AGE):
                raise RuntimeError(f"số cũ ngày {ddmm(res['at'][:10])}")
            if not 0 < res["buy"] <= res["sell"] < 2 * res["buy"]:
                raise RuntimeError(f"giá bất thường {res['buy']}/{res['sell']}")
            res["_src"], res["_as_of"] = res["src"], res["at"][:10]
            if errs:
                res["_warn"] = errs
            return res
        except Exception as e:  # noqa
            errs.append(f"{SOURCE_NAMES.get(name, name)}: {type(e).__name__}: {str(e)[:80]}")
    raise RuntimeError("; ".join(errs))

def chogia_free_gold(cfg):
    """Giá vàng chợ đen (thị trường tự do) do Chợ Giá tổng hợp: loại "vàng bông đẹp" (triệu đồng/lượng)."""
    import requests
    r = requests.get("https://chogia.vn/gia-vang-cho-den-hom-nay/", headers=_UA, timeout=20)
    row = re.search(r"<td>\s*Vàng bông đẹp\s*</td>(.*?)</tr>", r.text, re.S)
    nums = re.findall(r"([\d.]+)\s*đ/chỉ", row.group(1)) if row else []
    when = re.search(r"Cập nhật:\s*(\d{1,2}:\d{2}) ngày (\d{1,2})/(\d{1,2})/(\d{4})", r.text)
    if len(nums) != 2 or not when:
        raise RuntimeError("Chợ Giá đổi cấu trúc trang, không đọc được giá vàng chợ đen")
    buy, sell = (float(n.replace(".", "")) / 1e5 for n in nums)      # đồng/chỉ -> triệu đồng/lượng
    day = f"{when[4]}-{int(when[3]):02d}-{int(when[2]):02d}"
    if not _fresh(day, GOLD_MAX_AGE):
        raise RuntimeError(f"giá vàng chợ đen cũ, ngày {ddmm(day)}")
    if not 0 < buy <= sell < 2 * buy:
        raise RuntimeError(f"giá bất thường {buy}/{sell}")
    return {"buy": buy, "sell": sell, "kind": "vàng bông đẹp", "at": f"{day} {when[1]}", "_src": "Chợ Giá", "_as_of": day}

def gold_rows(gold, free, usd_oz, usd_vnd, fx_name):
    """Dòng giá SJC và hai khoảng chênh (giá bán trừ giá bán), kèm ghi chú nêu cách tính. Thiếu số nào thì bỏ dòng đó."""
    f1, at = lambda n: fmt_vn(n, 1), lambda x: f"{x['at'][11:]} {ddmm(x['at'][:10])}".strip()
    sell = gold["sell"]
    rows = [{"label": "Vàng SJC bán ra", "value": sell, "unit": " tr", "decimals": 1}]
    notes = [f"Vàng miếng SJC mua {f1(gold['buy'])} – bán {f1(sell)} triệu đồng/lượng "
             f"({'số cũ, ' if gold.get('stale') else ''}{gold['src']}, {at(gold)})."]
    def gap(label, base):
        rows.append({"label": label, "value": round(sell - base, 2), "unit": " tr", "decimals": 1,
                     "sub": f"{sfmt((sell / base - 1) * 100, 1)}%"})
    if usd_oz and usd_vnd:
        world = usd_oz * OZ_PER_LUONG * usd_vnd / 1e6
        gap("SJC so với thế giới", world)
        notes.append(f"Thế giới quy đổi {f1(world)} triệu đồng/lượng ({fmt_vn(usd_oz, 0)} USD/oz × {fmt_vn(usd_vnd, 0)} đ, {fx_name}; chưa gồm thuế, phí).")
    if free:
        gap("SJC so với chợ đen", free["sell"])
        notes.append(f"Chợ đen ({free['kind']}) mua {f1(free['buy'])} – bán {f1(free['sell'])} triệu đồng/lượng "
                     f"(Chợ Giá, {at(free)}; giá tham khảo, khác loại với vàng miếng SJC).")
    return rows, notes

# ----------------------------------------------------------------- FRED (API key tùy chọn → CSV → nhập tay)
def fred_series(cfg):
    import requests
    errs = []
    key = cfg.get("api_key") or os.environ.get("FRED_API_KEY")
    start = (dt.date.today() - dt.timedelta(days=cfg.get("days", 90))).isoformat()
    rows = []
    if key:
        try:
            r = requests.get("https://api.stlouisfed.org/fred/series/observations",
                             params={"series_id": cfg["series"], "api_key": key, "file_type": "json",
                                     "observation_start": start}, headers=_UA, timeout=cfg.get("timeout", 20))
            rows = [(o["date"], float(o["value"])) for o in r.json().get("observations", []) if o["value"] != "."]
        except Exception as e:  # noqa
            errs.append(f"api: {type(e).__name__}")
    if len(rows) < 2:
        try:
            r = requests.get("https://fred.stlouisfed.org/graph/fredgraph.csv",
                             params={"id": cfg["series"], "cosd": start}, headers=_UA, timeout=cfg.get("timeout", 20))
            for line in r.text.strip().splitlines()[1:]:
                d, v = line.split(",")[:2]
                if v not in (".", ""):
                    rows.append((d, float(v)))
        except Exception as e:  # noqa
            errs.append(f"csv: {type(e).__name__}")
    if len(rows) >= 2:
        (d1, v1), (d0, v0) = rows[-1], rows[-2]
        return {"label": cfg.get("label", cfg["series"]), "value": v1, "decimals": 0,
                "pct": round((v1 / v0 - 1) * 100, 2), "sub": d1, "_src": "FRED", "_as_of": d1}
    m = load("manual_macro.json").get("us_m2")
    if m:
        return {"label": cfg.get("label", cfg["series"]), "decimals": 0, **no_comments(m),
                "_src": "nhập tay", "_warn": errs}
    raise RuntimeError("; ".join(errs) + "; chưa có mục us_m2 trong manual_macro.json")

# ----------------------------------------------------------------- RSS
def rss_news(cfg):
    import feedparser
    items, warn = [], []
    for feed in cfg.get("feeds", []):
        if not feed.get("url") or feed.get("enabled") is False:
            continue
        d = feedparser.parse(feed["url"])
        if not d.entries:
            warn.append(f"{feed.get('name', feed['url'])}: không đọc được"); continue
        for e in d.entries[: cfg.get("max_per_feed", 3)]:
            items.append({"title": e.get("title", ""), "url": e.get("link", ""), "source": feed.get("name", "")})
    if not items:
        raise RuntimeError("không feed nào có bài; " + "; ".join(warn))
    return {"items": items, "_src": ", ".join(f["name"] for f in cfg.get("feeds", []) if f.get("name")), "_warn": warn}

# ----------------------------------------------------------------- Vùng giá & chiến lược
def _fresh(as_of, max_days):
    try:
        return (now_vn().date() - dt.date.fromisoformat(as_of)).days <= max_days
    except Exception:  # noqa
        return False

# ----------------------------------------------------------------- Lịch sự kiện sắp tới (hiện dưới mỗi card)
# official = lấy từ lịch chính thức (Fed); estimate = tính theo quy luật, có thể lệch vài ngày; manual = tự nhập
EV_CARDS = ("world", "commodities", "vn_macro", "vn_market", "foreign", "stocks")
EV_AUTO_CARDS = {"fomc": ["world"], "nfp": ["world"], "gso": ["vn_macro"], "vn30f": ["vn_market"]}
_MON = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}

def fomc_meetings():
    """Các phiên họp FOMC từ trang lịch chính thức của Fed: [(ngày bắt đầu, ngày ra quyết định, có dot plot)]."""
    import requests
    r = requests.get("https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm", headers=_UA, timeout=TIMEOUT)
    r.raise_for_status()
    html, out = r.text, []
    heads = list(re.finditer(r"(\d{4}) FOMC Meetings", html))
    for k, hm in enumerate(heads):
        year = int(hm.group(1))
        seg = html[hm.end(): heads[k + 1].start() if k + 1 < len(heads) else len(html)]
        for m in re.finditer(r'fomc-meeting__month[^>]*>\s*<strong>([^<]+)</strong>.*?fomc-meeting__date[^>]*>([^<]+)<', seg, re.S):
            mon_txt, day_txt = m.group(1).strip(), m.group(2).strip()
            if "unscheduled" in day_txt.lower() or "notation" in day_txt.lower():
                continue
            mons = [_MON.get(x.strip().lower()[:3]) for x in mon_txt.split("/")]
            days = [int(x) for x in re.findall(r"\d+", day_txt)]
            if not days or None in mons:
                continue
            try:
                start = dt.date(year, mons[0], days[0])
                end = dt.date(year, mons[-1], days[-1])
            except ValueError:
                continue
            out.append((start, end, "*" in day_txt))
    if not out:
        raise RuntimeError("không đọc được lịch FOMC")
    return sorted(set(out))

def _nth_weekday(y, m, weekday, n):
    d = dt.date(y, m, 1)
    d += dt.timedelta((weekday - d.weekday()) % 7)
    return d + dt.timedelta(7 * (n - 1))

def _nfp_date(y, m):
    """BLS: thứ Sáu thứ ba sau tuần (CN–T7) chứa ngày 12 tháng trước; trùng 1/1 hoặc 4/7 thì lùi một tuần."""
    py, pm = (y - 1, 12) if m == 1 else (y, m - 1)
    d12 = dt.date(py, pm, 12)
    sat = d12 + dt.timedelta((5 - d12.weekday()) % 7)
    d = sat + dt.timedelta(6 + 14)
    return d + dt.timedelta(7) if (d.month, d.day) in ((1, 1), (7, 4)) else d

def _months_ahead(today, n=3):
    y, m = today.year, today.month
    for _ in range(n):
        yield y, m
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)

def events_auto(cfg, manual=None):
    today = now_vn().date()
    horizon = today + dt.timedelta(int(cfg.get("days_ahead", 45)))
    ev, warn = [], []

    def add(d, title, cards, kind, src, time=None, note=None):
        if today <= d <= horizon:
            for c in cards:
                ev.append({"date": d.isoformat(), "title": title, "card": c, "kind": kind, "src": src,
                           **({"time": time} if time else {}), **({"note": note} if note else {})})

    if cfg.get("fomc", True):
        try:
            for start, end, sep in fomc_meetings():
                vn = end + dt.timedelta(1)          # 14:00 giờ Washington = 1–2 giờ sáng hôm sau giờ VN
                add(vn, "Fed công bố lãi suất" + (", kèm dot plot" if sep else ""), EV_AUTO_CARDS["fomc"], "official", "Fed",
                    time="~1–2h sáng giờ VN")
        except Exception as e:  # noqa
            old = [x for x in (previous_data().get("events") or []) if x.get("src") == "Fed"]
            ev.extend(x for x in old if x.get("date", "") >= today.isoformat())
            warn.append(f"lịch Fed: {type(e).__name__}" + (", dùng lịch lần trước" if old else ""))
    for y, m in _months_ahead(today):
        prev = 12 if m == 1 else m - 1
        if cfg.get("nfp", True):
            add(_nfp_date(y, m), f"Việc làm Mỹ (NFP) tháng {prev}", EV_AUTO_CARDS["nfp"],
                "estimate", "BLS (ước theo lịch thường lệ)", time="~19h30–20h30 giờ VN")
        if cfg.get("gso", True):
            day = int(cfg.get("gso_day", 6))
            q = {1: 4, 4: 1, 7: 2, 10: 3}.get(m)
            add(dt.date(y, m, day), f"Cục Thống kê công bố CPI tháng {prev}" + (f", GDP quý {q}" if q else ""), EV_AUTO_CARDS["gso"], "estimate", f"Cục Thống kê (ngày {day} hằng tháng)")
        if cfg.get("vn30f", True):
            add(_nth_weekday(y, m, 3, 3), f"Đáo hạn phái sinh VN30F", EV_AUTO_CARDS["vn30f"],
                "estimate", "HNX (thứ Năm thứ ba của tháng)")
    for it in (cfg.get("items") or []):                       # sự kiện tự nhập trong ⚙
        try:
            d = dt.date.fromisoformat(str(it.get("date", ""))[:10])
        except ValueError:
            continue
        if it.get("title"):
            add(d, str(it["title"]), [it.get("card") if it.get("card") in EV_CARDS else "world"], "manual", "nhập tay",
                note=it.get("note"))
    for it in ((manual or {}).get("strategy") or {}).get("events") or []:   # sự kiện cũ trong manual_macro.json
        try:
            add(dt.date.fromisoformat(str(it.get("date", ""))[:10]), str(it.get("text") or it.get("title") or ""),
                ["foreign"], "manual", "manual_macro.json")
        except (ValueError, AttributeError):
            continue
    ev = [e for e in ev if e["title"]]
    ev.sort(key=lambda e: (e["date"], e["card"]))
    return {"items": ev, "_warn": warn or None, "_src": " · ".join(sorted({e["src"].split(" (")[0] for e in ev})) or "tự tính"}

def build_strategy(cfg, manual, vi):
    """auto: pivot phiên gần nhất + đỉnh/đáy/MA n phiên. Số nhập tay chỉ đè lên khi còn mới."""
    s, bars = {}, vi.get("bars") or []
    n = cfg.get("lookback", 20)
    if len(bars) >= 2:
        last = bars[-1]
        H, L, C = last["h"], last["l"], last["c"]
        P = (H + L + C) / 3
        look = bars[-n:]
        lo, hi = min(b["l"] for b in look), max(b["h"] for b in look)
        ma = sum(b["c"] for b in look) / len(look)
        s["support"] = f"{fmt_vn(2 * P - H)} (S1) · {fmt_vn(P - (H - L))} (S2) · đáy {len(look)} phiên {fmt_vn(lo)}"
        s["resistance"] = f"{fmt_vn(2 * P - L)} (R1) · {fmt_vn(P + (H - L))} (R2) · đỉnh {len(look)} phiên {fmt_vn(hi)}"
        s["trend"] = f"Đóng cửa {'trên' if C >= ma else 'dưới'} MA{len(look)} ({fmt_vn(ma)})"
        s["method"] = f"Tự tính từ VN-Index phiên {ddmm(last['date'])}: pivot (S/R), đỉnh/đáy và MA {len(look)} phiên."
    mst = manual.get("strategy") or {}
    as_of = mst.get("as_of")
    fresh = _fresh(as_of, cfg.get("manual_max_age_days", 7))
    use_manual = cfg.get("provider") == "manual" or fresh
    if use_manual:
        for k in ("support", "resistance", "sectors", "risk"):
            if mst.get(k):
                s[k] = mst[k]
        if any(mst.get(k) for k in ("support", "resistance")):
            s["method"] = f"Hỗ trợ/kháng cự nhập tay ngày {ddmm(as_of) or '?'}" + ("" if fresh else " – có thể đã cũ")
    ev = mst.get("events")
    today = now_vn().date().isoformat()
    if isinstance(ev, list):
        s["events"] = [e for e in ev if isinstance(e, dict) and str(e.get("date", "")) >= today][:4]
    elif isinstance(ev, str) and ev and use_manual:
        s["events"] = ev
    s["_src"] = "nhập tay" if (use_manual and "nhập tay" in s.get("method", "")) else "tự tính"
    s["_stale"] = use_manual and not fresh
    return s

# ----------------------------------------------------------------- Nhận định: theo quy tắc, không cần LLM
def rules_takeaways(data, alert=3):
    t = []
    m = data.get("vn_market", {})
    idx = m.get("index")
    if idx:
        ch = idx["change"]
        verb = "tăng" if ch > 0 else ("giảm" if ch < 0 else "đi ngang")
        parts = [f"{'Tạm tính' if m.get('status') == 'intraday' else 'Đóng cửa'} {fmt_vn(idx['value'])} điểm ({sfmt(ch)} điểm)"]
        parts += [f"{e['label']} {sfmt(e['pct'])}%" for e in m.get("extra", [])]
        if m.get("value"):
            parts.append(f"giá trị khớp lệnh HOSE {fmt_vn(m['value'], 0)} tỷ đồng")
        b = m.get("breadth")
        if b:
            parts.append(f"{b['up']} mã tăng / {b['down']} mã giảm")
        tag = " (tạm tính trong phiên)" if m.get("status") == "intraday" else ""
        t.append({"title": f"{idx['label']} {verb} {fmt_vn(abs(idx['pct']))}%{tag}.",
                  "body": "; ".join(parts) + "."})
    fo = m.get("foreign")
    if fo and not fo.get("stale") and fo.get("total") is not None:
        net = fo["total"]
        body = []
        if fo.get("buy"):
            body.append("mua ròng mạnh " + ", ".join(f"{x['code']} ({sfmt(x['value'], 0)})" for x in fo["buy"]))
        if fo.get("sell"):
            body.append("bán ròng mạnh " + ", ".join(f"{x['code']} ({sfmt(x['value'], 0)})" for x in fo["sell"]))
        t.append({"title": f"Khối ngoại {'mua' if net >= 0 else 'bán'} ròng {fmt_vn(abs(net), 0)} tỷ đồng ({fo.get('scope', 'HOSE')}).",
                  "body": ("; ".join(body) + " (tỷ đồng).")[:1].upper() + ("; ".join(body) + " (tỷ đồng).")[1:] if body else ""})
    else:
        st = data.get("strategy") or {}
        if st.get("support") and st.get("resistance"):
            t.append({"title": "Vùng giá cần theo dõi.",
                      "body": f"Hỗ trợ {st['support']}; kháng cự {st['resistance']}." + (f" {st['trend']}." if st.get("trend") else "")})
    us = data.get("world", {}).get("tiles", [])
    if us:
        signs = {(x["pct"] > 0) - (x["pct"] < 0) for x in us}
        head = ("Phố Wall tăng đồng loạt" if signs == {1} else "Phố Wall giảm đồng loạt" if signs == {-1}
                else "Phố Wall đi ngang" if signs == {0} else "Phố Wall trái chiều")
        body = ", ".join(f"{x['label']} {sfmt(x['pct'])}%" for x in us)
        movers = [x for x in data.get("world", {}).get("rows", []) + data.get("commodities", {}).get("tiles", [])
                  + data.get("commodities", {}).get("rows", []) if x.get("pct") is not None and abs(x["pct"]) >= alert]
        movers.sort(key=lambda x: -abs(x["pct"]))
        if movers:
            body += f". Biến động mạnh (≥{fmt_vn(alert, 0)}%): " + ", ".join(f"{x['label']} {sfmt(x['pct'])}%" for x in movers[:4])
        t.append({"title": head + ".", "body": body + "."})
    return t[:3]

def claude_takeaways(data, alert=3):
    """Tùy chọn: gọi Claude Haiku để viết 3 nhận định. Chỉ chạy khi có ANTHROPIC_API_KEY."""
    import anthropic
    client = anthropic.Anthropic()
    slim = {k: data[k] for k in ("world", "commodities", "vn_market", "vn_macro", "strategy") if k in data}
    slim.get("vn_market", {}).pop("bars", None)
    msg = client.messages.create(
        model="claude-haiku-4-5", max_tokens=600,
        messages=[{"role": "user", "content":
            "Dựa trên dữ liệu JSON sau, viết đúng 3 nhận định ngắn cho nhà đầu tư Việt Nam. "
            "Dùng định dạng số Việt Nam (1.234,56). Bỏ qua số liệu có \"stale\": true. "
            "Trả về JSON thuần: [{\"title\":..., \"body\":...}], không markdown.\n" + json.dumps(slim, ensure_ascii=False)}])
    txt = "".join(b.text for b in msg.content if b.type == "text")
    return json.loads(re.sub(r"```json|```", "", txt).strip())

# ----------------------------------------------------------------- Danh mục khối / provider (trang web dùng để hiện bảng chỉnh nguồn)
PROVIDERS = {
    "quotes": {"yahoo": quotes, "cnbc": quotes, "tradingview": quotes},
    "fred": {"fred": fred_series},
    "vn_fx": {"vietcombank": vietcombank_fx},
    "vn_fx_free": {"tygiausd": tygiausd_free},
    "vn_macro_auto": {"nso": nso_macro},
    "gold": {"sjc": sjc_gold, "auto": sjc_gold},
    "gold_free": {"chogia": chogia_free_gold},
    "vn_index": {"auto": vn_index_auto, "vnstock": vnstock_index},
    "vn_foreign": {"auto": foreign_auto, "manual": foreign_manual, "vnstock": vnstock_foreign},
    "news": {"rss": rss_news},
    "stocks": {"tradingview": stocks_tradingview},
}
YAHOO_HINT = ("Mỗi mã chọn nguồn riêng. Yahoo: ^DJI, ^GSPC, GC=F, EURUSD=X (finance.yahoo.com). "
              "CNBC: .DJI, .SPX, .IXIC, .N225, @GC.1, @LCO.1, EUR= (cnbc.com/quotes). "
              "TradingView: SÀN:MÃ như FX_IDC:USDVND, SP:SPX, TVC:GOLD, HOSE:FPT (phần sau tradingview.com/symbols/, đổi '-' thành ':'). "
              "URL: dán link trang/API, 'Giá' = đường dẫn JSON ($.data.price) hoặc regex có 1 nhóm (...); "
              "'% thay đổi' tuỳ chọn. Trang chặn truy cập tự động (investing.com, marketwatch) không dùng được. "
              "Thử trước trên máy: python fetch_data.py --test-url URL --price MẪU")
CATALOG = {
    "world_indices": {"card": "world", "kind": "quotes", "title": "Chỉ số Mỹ (3 ô lớn)", "providers": ["yahoo", "cnbc", "tradingview"], "hint": YAHOO_HINT},
    "world_other": {"card": "world", "kind": "quotes", "title": "Chỉ số châu Á, châu Âu", "providers": ["yahoo", "cnbc", "tradingview"], "hint": YAHOO_HINT},
    "us_rates": {"card": "world", "kind": "quotes", "title": "Lợi suất TPCP Mỹ", "providers": ["yahoo", "cnbc", "tradingview"], "hint": YAHOO_HINT},
    "us_m2": {"card": "world", "kind": "fred", "title": "Cung tiền M2 Mỹ", "providers": ["fred"],
              "hint": "Mã series trên fred.stlouisfed.org. Lỗi thì dùng số nhập tay us_m2 trong manual_macro.json."},
    "commodities": {"card": "commodities", "kind": "quotes", "title": "Hàng hoá (ô lớn)", "providers": ["yahoo", "cnbc", "tradingview"], "hint": YAHOO_HINT},
    "crypto": {"card": "commodities", "kind": "quotes", "title": "Tiền số", "providers": ["yahoo", "cnbc", "tradingview"], "hint": YAHOO_HINT},
    "fx_world": {"card": "commodities", "kind": "quotes", "title": "Tỷ giá quốc tế", "providers": ["yahoo", "cnbc", "tradingview"], "hint": YAHOO_HINT},
    "vn_gold": {"card": "commodities", "kind": "gold", "title": "Vàng SJC trong nước", "providers": ["sjc"],
                "order_options": ["vangtoday", "pnj", "cafef", "sjc", "btmc", "previous", "manual"],
                "hint": "Thử lần lượt theo thứ tự đã bật, bỏ qua giá cũ quá 3 ngày. Số nhập tay (manual_macro.json → vn_gold) phải ghi as_of."},
    "vn_gold_free": {"card": "commodities", "kind": "gold_free", "title": "Vàng chợ đen", "providers": ["chogia"],
                     "hint": "Giá vàng bông đẹp trên thị trường tự do do chogia.vn tổng hợp, dùng để tính chênh với SJC. Giá tham khảo."},
    "vn_fx": {"card": "vn_macro", "kind": "vn_fx", "title": "Tỷ giá USD/VND", "providers": ["vietcombank"]},
    "vn_fx_free": {"card": "vn_macro", "kind": "vn_fx_free", "title": "USD/VND tự do", "providers": ["tygiausd"],
                   "hint": "Giá USD thị trường tự do do tygiausd.org công bố, so với giá bán của Vietcombank. Giá tham khảo."},
    "vn_macro_auto": {"card": "vn_macro", "kind": "vn_macro_auto", "title": "CPI, GDP", "providers": ["nso"],
                      "hint": "Cục Thống kê, lỗi thì Trading Economics: CPI đầu mỗi tháng, GDP đầu mỗi quý."},
    "vn_macro_manual": {"card": "vn_macro", "kind": "manual", "title": "Lãi suất, M2", "providers": ["manual"],
                        "hint": "Sửa số trong manual_macro.json; dòng có max_age_days tự ẩn khi as_of quá hạn. CPI, GDP ở đó chỉ dùng khi nguồn tự động lỗi."},
    "vn_index": {"card": "vn_market", "kind": "vn_index", "title": "Chỉ số VN", "providers": ["auto", "vnstock"],
                 "order_options": ["ssi", "vndirect", "tcbs", "vietcap"],
                 "hint": "extra: chỉ số phụ, cách nhau dấu phẩy (VN30, HNXINDEX, HNX30, VN100). Nguồn thử lần lượt theo thứ tự đã bật."},
    "vn_foreign": {"card": "foreign", "kind": "vn_foreign", "title": "Giao dịch khối ngoại", "providers": ["auto", "manual", "vnstock"],
                   "order_options": ["ssi", "previous", "manual"],
                   "hint": "exchanges: hose, hnx, upcom. 'Lần cập nhật trước' giữ số phiên gần nhất khi SSI chưa có dữ liệu (ghi rõ ngày)."},
    "strategy": {"card": "foreign", "kind": "strategy", "title": "Vùng giá & chiến lược", "providers": ["auto", "manual"],
                 "hint": "auto: tự tính pivot, đỉnh/đáy, MA từ VN-Index; số nhập tay (manual_macro.json → strategy) chỉ dùng khi as_of còn mới hơn manual_max_age_days ngày."},
    "stocks": {"card": "stocks", "kind": "stocks", "title": "Lọc cổ phiếu", "providers": ["tradingview"],
               "hint": "Chuỗi tăng: mã tăng ≥ streak_pct % trong streak_days phiên liên tiếp, GTGD phiên gần nhất ≥ min_value_bn tỷ. "
                       "group: rổ hiển thị % ngày/tuần/tháng (VN30, VN100, VNMID…). exchange: HOSE, HNX, UPCOM."},
    "events": {"card": "events", "kind": "events", "title": "Sự kiện sắp tới", "providers": ["auto"],
               "hint": "Fed: lấy từ lịch chính thức federalreserve.gov. NFP, Cục Thống kê, đáo hạn VN30F: tính theo quy luật, "
                       "ghi 'dự kiến' vì có thể lệch khi trùng ngày nghỉ. Thêm sự kiện riêng (CPI Mỹ, họp OPEC+, review ETF…) "
                       "ở mục Sự kiện tự nhập: chọn ngày, ghi nội dung, chọn card hiển thị."},
    "summarize": {"card": "summaries", "kind": "summarize", "title": "Tóm tắt nội dung",
                  "providers": ["auto", "gemini", "claude", "extractive"],
                  "hint": "auto: thử lần lượt Gemini (miễn phí, cần GEMINI_API_KEY) → Claude Haiku (trả phí, cần ANTHROPIC_API_KEY) "
                          "→ trích câu (không dùng AI). Key đặt ở Secrets của repo hoặc file .env trên máy, không ghi vào đây."},
    "takeaways": {"card": "takeaways", "kind": "takeaways", "title": "Nhận định", "providers": ["rules", "claude"],
                  "hint": "rules: miễn phí, sinh theo quy tắc. claude: cần secret ANTHROPIC_API_KEY trên GitHub."},
    "news": {"card": "news", "kind": "news", "title": "Tin tức RSS", "providers": ["rss"],
             "hint": "Thêm/bớt nguồn tin: tên + đường dẫn RSS. Google News: https://news.google.com/rss/search?q=site:bloomberg.com+markets&hl=en"},
}
PROVIDER_NAMES = {"nso": "Cục Thống kê", "tygiausd": "tygiausd.org", "chogia": "Chợ Giá", "extractive": "Trích câu (miễn phí)", "gemini": "Google Gemini (miễn phí)", "yahoo": "Yahoo Finance", "cnbc": "CNBC", "tradingview": "TradingView", "url": "URL tuỳ chỉnh", "fred": "FRED", "vietcombank": "Vietcombank", "rss": "RSS",
                  "auto": "Tự động (thử theo thứ tự)", "sjc": "Tự động (thử theo thứ tự)", "vnstock": "vnstock",
                  "manual": "Nhập tay", "rules": "Quy tắc (miễn phí)", "claude": "Claude API"}
SECRET_KEYS = ("api_key", "key", "token", "secret")

def public_config(cfg):
    def strip(o):
        if isinstance(o, dict):
            return {k: ("" if k in SECRET_KEYS and v else strip(v)) for k, v in o.items()}
        return o
    return strip(cfg)

# ----------------------------------------------------------------- Lắp ráp
def build(cfg):
    HIST.clear()
    alert = cfg.get("alert_pct", 3)
    data = {"meta": {"date": now_vn().strftime("%d.%m.%Y"),
                     "generated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                     "author": "Bản tin tự động", "note": "", "sources": [], "alert_pct": alert},
            "summary": ""}
    status = {}
    if "vn_index2" in cfg:   # cấu hình cũ: gộp vào vn_index.extra
        ex = cfg.setdefault("vn_index", {}).setdefault("extra", [])
        if cfg["vn_index2"].get("symbol") and cfg["vn_index2"]["symbol"] not in ex:
            ex.append(cfg["vn_index2"]["symbol"])

    def record(block, ok, src=None, error=None, as_of=None, warn=None, stale=False):
        meta = CATALOG.get(block, {})
        status[block] = {"block": block, "title": meta.get("title", block), "card": meta.get("card"),
                         "provider": (cfg.get(block) or {}).get("provider"), "ok": ok, "src": src,
                         "error": error, "as_of": as_of, "warn": warn or None, "stale": stale}

    def run(block):
        c = cfg.get(block)
        meta = CATALOG.get(block, {})
        if not c:
            return None
        p = c.get("provider")
        fn = PROVIDERS.get(meta.get("kind"), {}).get(p)
        if not fn:
            record(block, False, error=f"provider '{p}' không tồn tại"); return None
        n = len(ERRORS)
        res = safe(block, fn, c)
        if not res:
            record(block, False, error=ERRORS[-1] if len(ERRORS) > n else "không có dữ liệu"); return None
        record(block, True, src=res.pop("_src", None) or PROVIDER_NAMES.get(p, p),
               as_of=res.pop("_as_of", None) or res.get("as_of"), warn=res.pop("_warn", None))
        return res

    # 1. Thế giới
    w = run("world_indices") or {}
    other = run("world_other") or {}
    rates = run("us_rates") or {}
    m2 = run("us_m2")
    wv = list(w.values())
    data["world"] = {"tiles": wv[:3], "rows": wv[3:] + list(other.values()), "notes": []}
    if m2:
        data["world"]["rows"].append(m2)
    if rates:
        data["world"]["notes"].append("Lợi suất: " + "; ".join(
            f"{k} {fmt_vn(v['value'], 3)}% ({sfmt(v['change'] * 100, 1)}bp)" for k, v in rates.items()))

    # 2. Hàng hóa
    cm = run("commodities") or {}
    cr = run("crypto") or {}
    fxw = run("fx_world") or {}
    if "USD/VND" in fxw:
        fxw["USD/VND"]["decimals"] = 0
    for k in ("EUR/USD", "USD/JPY"):
        if k in fxw:
            fxw[k]["decimals"] = 3
    cv = list(cm.values())
    data["commodities"] = {"tiles": cv[:6], "rows": cv[6:] + list(cr.values()) + list(fxw.values()), "notes": []}
    fx = run("vn_fx")
    gold, free = run("vn_gold"), run("vn_gold_free")
    if gold:
        spot = safe("vàng thế giới giao ngay", _q_tradingview, (cfg.get("vn_gold") or {}).get("world_symbol", "TVC:GOLD"))
        usd_oz = spot[0] if spot else (cm.get("Vàng (USD/oz)") or {}).get("value")
        usd_vnd, fx_name = ((fx["usd_sell"], "Vietcombank bán") if fx
                            else ((fxw.get("USD/VND") or {}).get("value"), "tỷ giá quốc tế"))
        rows, notes = gold_rows(gold, free, usd_oz, usd_vnd, fx_name)
        data["commodities"]["rows"] = rows + data["commodities"]["rows"]
        data["commodities"]["notes"] += notes
        data["vn_gold"] = gold             # lần chạy sau dùng làm số dự phòng ("previous")
        status["vn_gold"]["stale"] = bool(gold.get("stale"))

    # 3. Vĩ mô VN
    manual = safe("manual_macro", load, (cfg.get("vn_macro_manual") or {}).get("file", "manual_macro.json")) or {}
    record("vn_macro_manual", bool(manual), src="nhập tay (manual_macro.json)" if manual else None,
           error=None if manual else "không đọc được manual_macro.json")
    tiles = []
    if fx:
        tiles.append({"label": "USD/VND (VCB bán)", "value": fx["usd_sell"], "decimals": 0, "sub": f"mua {fmt_vn(fx['usd_buy'], 0)}"})
    fx_free, fx_notes = run("vn_fx_free"), []
    if fx_free:
        buy, sell = fx_free["usd_buy"], fx_free["usd_sell"]
        tile = {"label": "USD/VND tự do (bán)", "value": sell, "decimals": 0, "sub": f"mua {fmt_vn(buy, 0)}"}
        note = f"USD tự do mua {fmt_vn(buy, 0)} – bán {fmt_vn(sell, 0)} đ (tygiausd.org, lấy lúc {fx_free['at']}; giá tham khảo)"
        if fx:
            diff = sell - fx["usd_sell"]
            pct = sfmt(diff / fx["usd_sell"] * 100)
            tile["sub"] = f"{sfmt(diff, 0)} đ ({pct}%) so với VCB"
            note += f"; giá bán chênh {sfmt(diff, 0)} đ ({pct}%) so với Vietcombank"
        tiles.append(tile)
        fx_notes.append(note + ".")
    auto = run("vn_macro_auto") or {}
    c, g = auto.get("cpi"), auto.get("gdp")
    if c:
        tiles.append({"label": f"CPI T{c['month']}/{c['year']} (YoY)", "value": c["yoy"], "unit": "%",
                      "sub": f"{sfmt(c['mom'])}% so với tháng trước" if c.get("mom") is not None else f"theo {c.get('src', 'Cục Thống kê')}"})
        if c.get("avg") is not None:
            fx_notes.append(f"CPI bình quân {c['month']} tháng {c['year']}: {sfmt(c['avg'])}% so với cùng kỳ (Cục Thống kê, {ddmm(c['published'])}).")
    elif "cpi_yoy" in manual:
        tiles.append({**no_comments(manual["cpi_yoy"]), "unit": "%"})
    if g:
        tiles.append({"label": f"GDP quý {g['quarter']}/{g['year']}", "value": g["yoy"], "unit": "%",
                      "sub": f"công bố {ddmm(g['published'])}" if g.get("published") else f"theo {g.get('src', 'Cục Thống kê')}"})
    elif "gdp" in manual:
        tiles.append({**no_comments(manual["gdp"]), "unit": "%"})
    if auto:
        data["vn_macro_auto"] = auto       # lần chạy sau dùng làm số dự phòng
    rows = [no_comments(r) for r in manual.get("rates", {}).get("rows", [])]
    rows = [{k: v for k, v in r.items() if k not in ("as_of", "max_age_days")} for r in rows
            if not r.get("max_age_days") or _fresh(r.get("as_of"), r["max_age_days"])]
    data["vn_macro"] = {"tiles": tiles, "rows": rows, "notes": fx_notes + manual.get("notes", [])}

    # 4. Chứng khoán VN
    vi = run("vn_index") or {}
    fo = run("vn_foreign") or {}
    m = {"index": vi.get("index"), "extra": vi.get("extra", []), "history": vi.get("history", []),
         "bars": vi.get("bars", []), "date_iso": vi.get("date"), "tiles": [], "footnote": ""}
    if vi.get("date"):
        d = dt.date.fromisoformat(vi["date"])
        nv = now_vn()
        intraday = d == nv.date() and nv.weekday() < 5 and (nv.hour, nv.minute) < (15, 0)
        m["status"] = "intraday" if intraday else "closed"
        m["status_text"] = (f"Đang giao dịch · tạm tính lúc {nv:%H:%M}" if intraday else f"Đóng cửa phiên {d:%d.%m.%Y}")
        data["meta"]["date"] = d.strftime("%d.%m.%Y")
        data["meta"]["note"] = m["status_text"] + " · thế giới: phiên gần nhất"
    # lịch sử cho biểu đồ chỉ số VN (SSI)
    idxs = [q for q in [m["index"]] + m["extra"] if q and q.get("sym")]
    for q, (w, mm) in zip(idxs, [ssi_hist_many([(q["sym"], q["value"])]).get(q["sym"], (None, None)) for q in idxs]):
        q.update({"w": w, "m": mm} if w is not None or mm is not None else {})
        if f"vn:{q['sym']}" in HIST:
            q["h"] = f"vn:{q['sym']}"
    if vi.get("volume"):
        m["tiles"].append({"label": "Khối lượng HOSE", "text": f"{fmt_vn(vi['volume'] / 1e6, 0)} triệu cp"})
    if fo:
        src = status["vn_foreign"]["src"]
        stale = bool(m["date_iso"]) and fo.get("as_of") != m["date_iso"]
        status["vn_foreign"]["stale"] = stale
        fo_out = {k: v for k, v in fo.items() if k not in ("breadth", "value")}
        fo_out.update({"src": src, "stale": stale})
        m["foreign"] = fo_out
        m["foreign_buy"], m["foreign_sell"] = fo.get("buy", []), fo.get("sell", [])
        if fo.get("value") and not stale:
            m["value"] = fo["value"]
            m["tiles"].append({"label": "GT khớp lệnh " + fo.get("scope", "HOSE"), "text": f"{fmt_vn(fo['value'], 0)} tỷ"})
        if fo.get("breadth") and not stale:
            m["breadth"] = fo["breadth"]
        sub = ("bán ròng" if fo["total"] < 0 else "mua ròng")
        if stale:
            sub = f"⚠ số ngày {ddmm(fo.get('as_of')) or '?'} ({src})"
        m["tiles"].append({"label": "Khối ngoại", "text": f"{sfmt(fo['total'], 0)} tỷ", "sub": sub,
                           "tone": "warn" if stale else ("down" if fo["total"] < 0 else "up")})
    else:
        m["footnote"] = "Chưa lấy được số liệu khối ngoại từ nguồn tự động."
    data["vn_market"] = m

    # 4b. Lọc cổ phiếu
    if "stocks" not in cfg:
        cfg["stocks"] = {"provider": "tradingview", "exchange": "HOSE", "streak_days": 2, "streak_pct": 3,
                         "min_value_bn": 1, "max_items": 20, "group": "VN30"}
    stk = run("stocks")
    if stk:
        codes = {x["code"]: x["close"] for x in stk.get("group", []) + stk.get("streak", [])}
        ssi_hist_many(list(codes.items()))
        for x in stk.get("group", []) + stk.get("streak", []):
            if f"vn:{x['code']}" in HIST:
                x["h"] = f"vn:{x['code']}"
        stk["as_of"] = m.get("date_iso")
        stk["status"] = m.get("status")
    data["stocks"] = stk or {}

    # 5. Chiến lược
    scfg = cfg.get("strategy") or {"provider": "auto"}
    st = build_strategy(scfg, manual, vi) if (vi or manual) else {}
    record("strategy", bool(st.get("support") or st.get("events")), src=st.pop("_src", None),
           stale=st.pop("_stale", False), error=None if st.get("support") else "chưa có dữ liệu VN-Index để tính")
    data["strategy"] = st

    # 5b. Lịch sự kiện sắp tới
    ecfg = cfg.get("events") or {"provider": "auto"}
    evs = safe("events", events_auto, ecfg, manual) or {}
    data["events"] = evs.get("items", [])
    record("events", bool(evs), src=evs.get("_src"), warn=evs.get("_warn"),
           error=None if evs else (ERRORS[-1] if ERRORS else "lỗi"))

    # 6. Tin + nhận định
    news = run("news") or {}
    data["news"] = news.get("items", [])
    tk = (cfg.get("takeaways") or {}).get("provider", "rules")
    res = None
    if tk == "claude" and os.environ.get("ANTHROPIC_API_KEY"):
        res = safe("takeaways", claude_takeaways, data, alert)
    data["takeaways"] = res or rules_takeaways(data, alert)
    record("takeaways", True, src="Claude API" if res else "quy tắc tự động",
           warn=["provider claude nhưng chưa có ANTHROPIC_API_KEY"] if tk == "claude" and not res else None)
    data["summary"] = " ".join(t["title"] for t in data["takeaways"])

    # Nguồn theo card
    data["cards"] = {}
    for block, meta in CATALOG.items():
        if block in status:
            data["cards"].setdefault(meta["card"], []).append(status[block])
    data["meta"]["sources"] = [f"{s['title']}: {s['src']}" for s in status.values() if s["ok"]]
    if ERRORS:
        data["meta"]["sources"].append("LỖI: " + " | ".join(ERRORS))
    data["hist"] = HIST
    try:
        with open(os.path.join(HERE, "summaries.json"), encoding="utf-8") as f:
            data["summaries"] = json.load(f)
    except Exception:  # noqa
        data["summaries"] = []
    data["config"] = public_config(cfg)
    data["catalog"] = {"blocks": CATALOG, "providers": PROVIDER_NAMES, "options": SOURCE_NAMES}
    return data

def write_html(data, out):
    tpl_path = os.path.join(HERE, "index.html")
    with open(tpl_path, encoding="utf-8") as f:
        html = f.read()
    data = sanitize_json(data)
    hist = data.pop("hist", None)
    js = json.dumps(data, ensure_ascii=False, indent=1, allow_nan=False)
    if hist is not None:      # lịch sử giá: mỗi mã một dòng, không thụt lề, cho trang nhẹ
        rows = ",\n".join(f"  {json.dumps(k)}: {json.dumps(v, separators=(',', ':'), allow_nan=False)}" for k, v in hist.items())
        js = js[:-2] + ',\n "hist": {\n' + rows + "\n }\n}"
    js = js.replace("</", "<\\/")
    html = re.sub(r"(<!-- DATA_START -->\s*<script id=\"market-data\" type=\"application/json\">)(.*?)(</script>)",
                  lambda mm: mm.group(1) + "\n" + js + "\n" + mm.group(3), html, flags=re.S)
    with open(out, "w", encoding="utf-8") as f:
        f.write(html)

def update_market_map():
    """Tab Bản đồ nhiệt (market_map.py, file dữ liệu riêng). Hỏng thì chỉ ghi cảnh báo, bản tin vẫn ra."""
    try:
        import market_map
        ERRORS.extend(market_map.update())
    except Exception as e:  # noqa
        ERRORS.append(f"Bản đồ nhiệt: {type(e).__name__}: {str(e)[:120]}")

# ----------------------------------------------------------------- Chạy trên máy: Lưu nguồn & Cập nhật ngay không cần GitHub
def merge_block(old, new):
    out = dict(new)
    for k, v in (old or {}).items():
        if k.startswith("_") and k not in out:
            out[k] = v                                   # giữ ghi chú
        if k in SECRET_KEYS and v and not out.get(k):
            out[k] = v                                   # không xoá khoá bí mật
    return out

def serve(port=8000, open_browser=True):
    import threading, webbrowser
    from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
    state = {"running": False, "generated_at": None, "error": None, "warnings": []}
    lock = threading.Lock()

    def refresh():
        with lock:
            if state["running"]:
                return False
            state["running"] = True
        def job():
            t0 = time.time()
            print("  đang lấy dữ liệu (thường 30–60 giây)…", flush=True)
            try:
                ERRORS.clear()
                data = build(load("sources.json"))
                write_html(data, os.path.join(HERE, "index.html"))
                update_market_map()
                state.update(generated_at=data["meta"]["generated_at"], error=None, warnings=list(ERRORS))
            except Exception as e:  # noqa
                state["error"] = f"{type(e).__name__}: {e}"
            finally:
                state["running"] = False
            print(f"  cập nhật xong sau {time.time() - t0:.0f} giây – tải lại trang nếu chưa tự tải"
                  + (f" – lỗi: {state['error']}" if state["error"] else ""), flush=True)
        threading.Thread(target=job, daemon=True).start()
        return True

    class Handler(SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=HERE, **k)
        def end_headers(self):
            self.send_header("Cache-Control", "no-store")
            super().end_headers()
        def log_message(self, *a):
            pass
        def _json(self, obj, code=200):
            body = json.dumps(obj, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        def do_GET(self):
            if self.path.startswith("/api/status"):
                return self._json(state)
            if self.path.split("?")[0].endswith((".py", ".env")):
                return self._json({"error": "không phục vụ file này"}, 403)
            return super().do_GET()
        def do_POST(self):
            # header riêng => trình duyệt chặn trang web lạ gọi vào máy chủ này (CORS preflight không được trả lời)
            if self.headers.get("X-Bangtin") != "1":
                return self._json({"error": "thiếu header X-Bangtin"}, 403)
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            except Exception:  # noqa
                return self._json({"error": "JSON không hợp lệ"}, 400)
            if self.path == "/api/sources":
                cfg = load("sources.json")
                for blk, conf in (body.get("blocks") or {}).items():
                    if blk not in CATALOG or not isinstance(conf, dict):
                        return self._json({"error": f"khối '{blk}' không hợp lệ"}, 400)
                    cfg[blk] = merge_block(cfg.get(blk), conf)
                if body.get("alert_pct") is not None:
                    cfg["alert_pct"] = float(body["alert_pct"])
                with open(os.path.join(HERE, "sources.json"), "w", encoding="utf-8") as f:
                    json.dump(cfg, f, ensure_ascii=False, indent=2)
                    f.write("\n")
                print("  đã lưu sources.json", flush=True)
                if body.get("refresh", True):
                    refresh()
                return self._json({"ok": True, "running": state["running"]})
            if self.path in ("/api/summarize", "/api/summaries/delete"):
                import summarize as SM
                try:
                    if self.path == "/api/summarize":
                        print("  đang tóm tắt…", flush=True)
                        item = SM.summarize(body.get("input", ""), load("sources.json").get("summarize"))
                        print(f"  tóm tắt xong ({item['method']})", flush=True)
                        return self._json({"ok": True, "item": item})
                    SM.delete(str(body.get("id", "")))
                    return self._json({"ok": True})
                except Exception as e:  # noqa
                    return self._json({"error": str(e)}, 400)
            if self.path == "/api/refresh":
                started = refresh()
                return self._json({"ok": True, "started": started})
            return self._json({"error": "không có API này"}, 404)

    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = f"http://localhost:{port}/index.html"
    print(f"Bản tin chạy tại {url}  (Ctrl+C để dừng)")
    if open_browser:
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass

if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", action="store_true", help="dùng sample_data.json")
    ap.add_argument("--out", default=os.path.join(HERE, "index.html"))
    ap.add_argument("--dump", help="ghi thêm dữ liệu JSON ra file này")
    ap.add_argument("--test-url", help="thử lấy giá từ một URL trước khi thêm vào nguồn")
    ap.add_argument("--price", help="cách lấy giá: $.duong.dan.json hoặc regex có 1 nhóm")
    ap.add_argument("--pct", help="(tuỳ chọn) cách lấy %% thay đổi")
    ap.add_argument("--serve", action="store_true", help="mở trang trên máy, nút Lưu nguồn / Cập nhật ngay chạy ngay trên máy")
    ap.add_argument("--port", type=int, default=8000)
    a = ap.parse_args()
    if a.serve:
        serve(a.port)
        sys.exit(0)
    if a.test_url:
        spec = {"src": "url", "url": a.test_url, "price": a.price, "pct": a.pct}
        try:
            print(json.dumps(quotes({"symbols": {"thử": spec}}), ensure_ascii=False, indent=1))
        except Exception as e:  # noqa
            print("Lỗi:", e)
        sys.exit(0)
    data = load("sample_data.json") if a.sample else build(load("sources.json"))
    write_html(data, a.out)
    if not a.sample and os.path.abspath(a.out) == os.path.join(HERE, "index.html"):
        update_market_map()
    if a.dump:
        with open(a.dump, "w", encoding="utf-8") as f:
            json.dump(sanitize_json(data), f, ensure_ascii=False, indent=1, allow_nan=False)
    print("Đã ghi", a.out)
    for e in ERRORS:
        print("  cảnh báo:", e, file=sys.stderr)
