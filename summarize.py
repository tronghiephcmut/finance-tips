#!/usr/bin/env python3
"""
summarize.py - tóm tắt nội dung chính của một đoạn văn bản, link bài báo hoặc link YouTube.

    python3 summarize.py "https://vnexpress.net/..."        # link bài báo
    python3 summarize.py "https://www.youtube.com/watch?v=…"  # video YouTube (dùng phụ đề)
    python3 summarize.py "Đoạn văn bản dài…"                  # văn bản
    python3 summarize.py --delete <id>                        # xoá một bản tóm tắt

Cách tóm tắt (sources.json → "summarize"):
  - "claude": Claude Haiku 5.5 – model rẻ nhất của Claude, đặt effort thấp.
              Cần ANTHROPIC_API_KEY (hoặc đăng nhập `ant auth login` trên máy).
  - "extractive": trích các câu quan trọng nhất, miễn phí, không dùng AI.
  - "auto" (mặc định): dùng Claude nếu có khoá, không thì trích câu.
Kết quả lưu vào summaries.json và cập nhật luôn khối dữ liệu trong index.html (không lấy lại số liệu thị trường).

Thư viện tuỳ chọn (có thì đọc nội dung tốt hơn): anthropic, trafilatura, youtube-transcript-api.
"""
import datetime as dt, html as htmllib, json, os, re, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
SUMMARIES = os.path.join(HERE, "summaries.json")
KEEP = 40
_UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/124 Safari/537.36",
       "Accept-Language": "vi,en;q=0.9"}

DEFAULT_CFG = {"provider": "auto", "gemini_model": "gemini-flash-lite-latest", "model": "claude-haiku-5-5",
               "max_input_chars": 200000}

def load_dotenv():
    """Đọc khoá từ file .env cạnh script (dòng KEY=VALUE), chỉ dùng trên máy; .env nằm trong .gitignore."""
    try:
        with open(os.path.join(HERE, ".env"), encoding="utf-8") as f:
            for line in f:
                k, sep, v = line.strip().partition("=")
                if sep and k and not k.startswith("#") and not os.environ.get(k.strip()):
                    os.environ[k.strip()] = v.strip().strip('"').strip("'")
    except OSError:
        pass

# ----------------------------------------------------------------- Lấy nội dung
YT_RE = re.compile(r"(?:youtube\.com/(?:watch\?(?:.*&)?v=|shorts/|live/|embed/)|youtu\.be/)([A-Za-z0-9_-]{11})")

def detect(inp):
    s = inp.strip()
    m = YT_RE.search(s)
    if m and len(s.split()) == 1:
        return "youtube", m.group(1)
    if re.fullmatch(r"https?://\S+", s):
        return "url", s
    return "text", s

def _strip_html(raw):
    raw = re.sub(r"(?is)<(script|style|noscript|header|footer|nav|aside|form)[^>]*>.*?</\1>", " ", raw)
    paras = re.findall(r"(?is)<p[^>]*>(.*?)</p>", raw)
    text = "\n".join(re.sub(r"<[^>]+>", " ", p) for p in paras) if paras else re.sub(r"<[^>]+>", " ", raw)
    text = htmllib.unescape(text)
    return "\n".join(re.sub(r"[ \t ]+", " ", ln).strip() for ln in text.splitlines() if len(ln.strip()) > 40)

def _get_via_doh(url):
    """DNS của mạng đang dùng không tìm ra tên miền (hay gặp với *.gov.vn): hỏi DNS của Google qua HTTPS
    rồi tải trang bằng curl, ghim đúng địa chỉ đó (vẫn kiểm tra chứng chỉ HTTPS của trang)."""
    import subprocess, urllib.parse, requests
    host = urllib.parse.urlsplit(url).hostname
    ip = None
    for attempt in range(3):            # DNS của một số trang .gov.vn chập chờn: thử Google rồi Cloudflare, vài lần
        for doh in ("https://dns.google/resolve", "https://cloudflare-dns.com/dns-query"):
            try:
                ans = requests.get(doh, params={"name": host, "type": "A"}, headers={"Accept": "application/dns-json"},
                                   timeout=10).json().get("Answer") or []
                ip = next((a["data"] for a in ans if a.get("type") == 1), None)
            except Exception:  # noqa
                ip = None
            if ip:
                break
        if ip:
            break
        time.sleep(1.5)
    if not ip:
        raise RuntimeError(f"không tìm thấy địa chỉ của {host}")
    out = subprocess.run(["curl", "-sSL", "--max-time", "30", "--resolve", f"{host}:443:{ip}", "--resolve", f"{host}:80:{ip}",
                          "-A", _UA["User-Agent"], "-H", f"Accept-Language: {_UA['Accept-Language']}",
                          "-w", "\n%{http_code}", "--", url], capture_output=True, timeout=40)
    body, _, code = out.stdout.rpartition(b"\n")
    if out.returncode != 0:
        raise RuntimeError(f"không mở được trang {host}: {out.stderr.decode(errors='ignore').strip()[:120]}")
    return int(code or 0), body

def fetch_article(url):
    """Trả về (tiêu đề, nội dung). Dùng trafilatura nếu có, không thì bóc thẻ <p>."""
    import requests
    try:
        r = requests.get(url, headers=_UA, timeout=25)
        status = r.status_code
        if status < 400:
            r.encoding = r.apparent_encoding if not r.encoding or r.encoding.lower() == "iso-8859-1" else r.encoding
            page = r.text
    except requests.exceptions.ConnectionError as e:
        if "resolve" not in str(e).lower() and "name or service" not in str(e).lower():
            raise RuntimeError(f"không kết nối được trang: {type(e).__name__}")
        status, raw = _get_via_doh(url)
        page = raw.decode("utf-8", errors="replace")
    if status >= 400:
        raise RuntimeError(f"không mở được trang (HTTP {status}"
                           + (" – trang chặn truy cập tự động" if status in (401, 403, 429) else "") + ")")
    m = re.search(r'(?is)<meta[^>]+property="og:title"[^>]+content="([^"]+)"', page) or re.search(r"(?is)<title>(.*?)</title>", page)
    title = htmllib.unescape(m.group(1)).strip() if m else url
    text = ""
    try:
        import trafilatura
        text = trafilatura.extract(page, include_comments=False, include_tables=False) or ""
    except ImportError:
        pass
    if len(text) < 200:
        text = _strip_html(page)
    if len(text) < 200:
        raise RuntimeError("không đọc được nội dung bài (trang có thể cần đăng nhập hoặc tải bằng JavaScript)")
    return title, text

def yt_title(vid):
    import requests
    url = f"https://www.youtube.com/watch?v={vid}"
    try:
        return requests.get("https://www.youtube.com/oembed", params={"url": url, "format": "json"},
                            headers=_UA, timeout=15).json().get("title") or url
    except Exception:  # noqa
        return url

def fetch_youtube(vid):
    """Trả về (tiêu đề, nội dung, ghi chú). Ưu tiên phụ đề; không có thì dùng mô tả video."""
    import requests
    url = f"https://www.youtube.com/watch?v={vid}"
    title = yt_title(vid)
    errs = []
    try:
        from youtube_transcript_api import YouTubeTranscriptApi as Y
        langs = ["vi", "en", "en-US"]
        try:                                    # bản 1.x
            parts = Y().fetch(vid, languages=langs)
            text = " ".join(getattr(p, "text", "") for p in parts)
        except AttributeError:                  # bản cũ
            text = " ".join(p["text"] for p in Y.get_transcript(vid, languages=langs))
        if len(text) > 200:
            return title, text, "phụ đề video"
        errs.append("phụ đề trống")
    except ImportError:
        errs.append("chưa cài youtube-transcript-api")
    except Exception as e:  # noqa
        errs.append(f"không lấy được phụ đề ({type(e).__name__})")
    # Dự phòng: mô tả video trong trang
    try:
        page = requests.get(url, headers=_UA, timeout=20).text
        if '"isPostLiveDvr":true' in page:
            errs.insert(0, "LIVE")         # buổi phát trực tiếp vừa kết thúc: YouTube chưa xử lý xong
        i = page.find(f'"videoDetails":{{"videoId":"{vid}"')   # đúng video này, không lấy video gợi ý
        m = re.search(r'"shortDescription":"((?:[^"\\]|\\.)*)"', page[i:i + 20000]) if i >= 0 else None
        desc = json.loads(f'"{m.group(1)}"') if m else ""
        if len(desc) > 150:
            return title, desc, "chỉ dựa trên mô tả video (" + "; ".join(e for e in errs if e != "LIVE") + ")"
    except Exception:  # noqa
        pass
    raise RuntimeError("video không có phụ đề, mô tả quá ngắn (" + "; ".join(errs) + ")")

# ----------------------------------------------------------------- Tóm tắt
SCHEMA = {"type": "object", "additionalProperties": False,
          "required": ["title", "summary", "key_points"],
          "properties": {"title": {"type": "string"},
                         "summary": {"type": "string"},
                         "key_points": {"type": "array", "items": {"type": "string"}}}}
SYSTEM = ("Bạn tóm tắt nội dung cho nhà đầu tư Việt Nam. Viết tiếng Việt, ngắn gọn, đúng sự thật trong tài liệu, "
          "không thêm thông tin ngoài tài liệu. title: tiêu đề ngắn (≤ 15 từ). summary: 2–4 câu nêu ý chính. "
          "key_points: 3–6 ý quan trọng nhất, mỗi ý một câu; giữ nguyên các con số, mã cổ phiếu, mốc thời gian quan trọng.")

def claude_summary(title, text, cfg):
    import anthropic
    client = anthropic.Anthropic()
    resp = client.messages.create(
        model=cfg.get("model", "claude-haiku-5-5"),
        max_tokens=2000,
        system=SYSTEM,
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
        messages=[{"role": "user", "content":
                   f"<tieu_de_goc>{title}</tieu_de_goc>\n<tai_lieu>\n{text}\n</tai_lieu>\nHãy tóm tắt tài liệu trên."}])
    if resp.stop_reason == "refusal":
        raise RuntimeError("Claude từ chối tóm tắt nội dung này")
    if resp.stop_reason == "max_tokens":
        raise RuntimeError("Claude trả lời bị cắt giữa chừng")
    data = json.loads(next(b.text for b in resp.content if b.type == "text"))
    u = resp.usage
    # giá Claude Haiku 5.5: $0,10 / 1M token vào, $0,50 / 1M token ra
    data["cost_usd"] = round(u.input_tokens * 0.10 / 1e6 + u.output_tokens * 0.50 / 1e6, 5)
    data["tokens"] = {"in": u.input_tokens, "out": u.output_tokens}
    return data

STOP = set("và của là có được các những cho với trong một này đã không người khi từ theo để về như thì nhưng tại "
           "đến ra lại cũng nên vì sẽ rất nhiều hơn còn đó the of and to in a is for on that with as are be by".split())

def extractive_summary(title, text, n=5):
    """Miễn phí: chấm điểm câu theo tần suất từ, lấy n câu cao nhất, giữ thứ tự gốc."""
    sents = [s.strip() for s in re.split(r"(?<=[.!?…])\s+|\n+", text) if 40 <= len(s.strip()) <= 400]
    if not sents:
        raise RuntimeError("nội dung quá ngắn để tóm tắt")
    words = lambda s: [w for w in re.findall(r"\w+", s.lower()) if w not in STOP and len(w) > 1]  # noqa
    freq = {}
    for s in sents:
        for w in words(s):
            freq[w] = freq.get(w, 0) + 1
    def score(i, s):
        ws = words(s)
        base = sum(freq.get(w, 0) for w in ws) / (len(ws) + 5)
        bonus = 1.3 if re.search(r"\d", s) else 1.0          # câu có số liệu
        return base * bonus * (1.2 if i < 3 else 1.0)       # câu mở đầu
    top = sorted(sorted(range(len(sents)), key=lambda i: -score(i, sents[i]))[:n])
    pts = [sents[i] for i in top]
    return {"title": title[:120], "summary": " ".join(pts[:2]), "key_points": pts[2:] or pts}

# ----------------------------------------------------------------- Lưu
def load_items():
    try:
        with open(SUMMARIES, encoding="utf-8") as f:
            return json.load(f)
    except Exception:  # noqa
        return []

def save_items(items):
    with open(SUMMARIES, "w", encoding="utf-8") as f:
        json.dump(items[:KEEP], f, ensure_ascii=False, indent=1)
        f.write("\n")
    sync_page(items[:KEEP])

def sync_page(items):
    """Ghi danh sách tóm tắt vào khối dữ liệu của index.html, giữ nguyên số liệu thị trường."""
    import fetch_data as F
    data = F.previous_data()
    if not data:
        return
    data["summaries"] = items
    data.setdefault("meta", {})["rev"] = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    F.write_html(data, os.path.join(HERE, "index.html"))

# --- Các cách tóm tắt bằng AI miễn phí -------------------------------------------------------------
JSON_HINT = ('Chỉ trả về một đối tượng JSON, không kèm chữ nào khác, dạng: '
             '{"title": "...", "summary": "...", "key_points": ["...", "..."]}')

def _parse_json(txt):
    txt = (txt or "").strip()
    txt = re.sub(r"^```(?:json)?\s*|\s*```$", "", txt)
    m = re.search(r"\{.*\}", txt, re.S)
    data = json.loads(m.group(0) if m else txt)
    if not isinstance(data, dict) or not data.get("summary"):
        raise RuntimeError("AI trả về sai định dạng")
    data["key_points"] = [str(x) for x in (data.get("key_points") or []) if x][:6]
    return data

def _user_msg(title, text):
    return f"<tieu_de_goc>{title}</tieu_de_goc>\n<tai_lieu>\n{text}\n</tai_lieu>\nHãy tóm tắt tài liệu trên. {JSON_HINT}"

GEMINI_SCHEMA = {"type": "OBJECT", "required": ["title", "summary", "key_points"],
                 "properties": {"title": {"type": "STRING"}, "summary": {"type": "STRING"},
                                "key_points": {"type": "ARRAY", "items": {"type": "STRING"}}}}

def gemini_summary(title, text, cfg):
    """Google Gemini Flash-Lite: key miễn phí ở aistudio.google.com (biến môi trường GEMINI_API_KEY)."""
    import requests
    key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not key:
        raise RuntimeError("chưa có GEMINI_API_KEY")
    model = cfg.get("gemini_model", "gemini-flash-lite-latest")
    base = "https://generativelanguage.googleapis.com/v1beta"
    body = {"systemInstruction": {"parts": [{"text": SYSTEM}]},
            "contents": [{"role": "user", "parts": [{"text": _user_msg(title, text)}]}],
            "generationConfig": {"temperature": 0.2, "maxOutputTokens": 1500,
                                 "responseMimeType": "application/json", "responseSchema": GEMINI_SCHEMA}}
    r = requests.post(f"{base}/models/{model}:generateContent", json=body, headers={"x-goog-api-key": key}, timeout=90)
    if r.status_code == 404:                 # Google đổi/bỏ tên model: chọn model Flash-Lite (hoặc Flash) mới nhất đang có
        ms = requests.get(f"{base}/models", headers={"x-goog-api-key": key}, params={"pageSize": 200}, timeout=30).json().get("models", [])
        ok = [m["name"].split("/")[-1] for m in ms if "generateContent" in m.get("supportedGenerationMethods", [])]
        pick = next((m for pat in ("flash-lite", "flash") for m in sorted(ok, reverse=True)
                     if pat in m and "preview" not in m and "exp" not in m), None)
        if not pick:
            raise RuntimeError(f"không tìm thấy model {model}")
        model = pick
        r = requests.post(f"{base}/models/{model}:generateContent", json=body, headers={"x-goog-api-key": key}, timeout=90)
    if r.status_code in (400, 403) and "API_KEY" in r.text:
        raise RuntimeError("GEMINI_API_KEY không hợp lệ")
    if r.status_code == 429:
        raise RuntimeError("hết lượt miễn phí hôm nay")
    r.raise_for_status()
    j = r.json()
    cand = (j.get("candidates") or [{}])[0]
    if cand.get("finishReason") in ("SAFETY", "PROHIBITED_CONTENT", "RECITATION"):
        raise RuntimeError(f"bị từ chối ({cand.get('finishReason')})")
    data = _parse_json("".join(p.get("text", "") for p in (cand.get("content") or {}).get("parts", [])))
    u = j.get("usageMetadata") or {}
    if u:
        data["tokens"] = {"in": u.get("promptTokenCount"), "out": u.get("candidatesTokenCount")}
    data["cost_usd"] = 0
    data["_model"] = model
    return data

def gemini_video_summary(yt_url, title, cfg):
    """Gemini nhận thẳng link YouTube công khai, tự nghe tiếng và xem hình (ít khung hình, độ phân giải thấp cho rẻ token)."""
    import requests
    key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    model = cfg.get("gemini_video_model") or cfg.get("gemini_model", "gemini-flash-lite-latest")
    base = "https://generativelanguage.googleapis.com/v1beta"
    prompt = f"<tieu_de_goc>{title}</tieu_de_goc>\nHãy tóm tắt nội dung chính của video trên (dựa vào lời nói trong video). {JSON_HINT}"
    def call(video_part, low):
        gc = {"temperature": 0.2, "maxOutputTokens": 1500, "responseMimeType": "application/json", "responseSchema": GEMINI_SCHEMA}
        if low:
            gc["mediaResolution"] = "MEDIA_RESOLUTION_LOW"
        body = {"systemInstruction": {"parts": [{"text": SYSTEM}]},
                "contents": [{"role": "user", "parts": [video_part, {"text": prompt}]}], "generationConfig": gc}
        return requests.post(f"{base}/models/{model}:generateContent", json=body, headers={"x-goog-api-key": key}, timeout=300)
    def err_msg(r):
        try:
            return r.json()["error"]["message"]
        except Exception:  # noqa
            return r.text[:300]
    # Flash-Lite có thể không nhận video YouTube: thử thêm bản Flash
    models = [model] + [m for m in ("gemini-flash-latest",) if m != model]
    errs = []
    for model in models:
        r = call({"fileData": {"fileUri": yt_url}, "videoMetadata": {"fps": 0.1}}, True)
        if r.status_code == 400 and "API_KEY" not in r.text:     # không nhận tuỳ chọn fps / độ phân giải: gửi bản đơn giản
            errs.append(f"{model}: {err_msg(r)}")
            r = call({"fileData": {"fileUri": yt_url}}, False)
        if r.status_code in (400, 403) and "API_KEY" in r.text:
            raise RuntimeError("GEMINI_API_KEY không hợp lệ")
        if r.status_code < 400:
            break
        errs.append(f"{model}: HTTP {r.status_code} {err_msg(r)}")
        if r.status_code == 429:
            raise RuntimeError("hết lượt miễn phí (video dài tốn nhiều token), thử lại sau · " + " | ".join(errs))
    if r.status_code >= 400:
        raise RuntimeError("Gemini không xem được video · " + " | ".join(errs))
    j = r.json()
    cand = (j.get("candidates") or [{}])[0]
    data = _parse_json("".join(p.get("text", "") for p in (cand.get("content") or {}).get("parts", [])))
    u = j.get("usageMetadata") or {}
    if u:
        data["tokens"] = {"in": u.get("promptTokenCount"), "out": u.get("candidatesTokenCount")}
    data["cost_usd"] = 0
    data["_model"] = model
    return data

def has_claude_credentials():
    if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        return True
    return os.path.isdir(os.path.expanduser("~/.config/anthropic"))   # ant auth login

def summarize(inp, cfg=None):
    cfg = {**DEFAULT_CFG, **(cfg or {})}
    inp = (inp or "").strip()
    if not inp:
        raise RuntimeError("chưa nhập nội dung")
    kind, val = detect(inp)
    load_dotenv()
    note, video_res = "", None
    if kind == "youtube":
        source = f"https://www.youtube.com/watch?v={val}"
        try:
            title, text, note = fetch_youtube(val)
        except RuntimeError as e:
            title, text, note = yt_title(val), "", str(e)
        has_gemini = bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"))
        if (not text or note.startswith("chỉ dựa trên mô tả")) and has_gemini and cfg.get("provider") in ("auto", "gemini"):
            try:                                # không có phụ đề: để Gemini nghe thẳng video
                video_res = gemini_video_summary(source, title, cfg)
                note = "AI nghe nội dung video (không có phụ đề)"
            except Exception as e:  # noqa
                note = (note + "; " if note else "") + f"Gemini xem video: {str(e)[:600]}"
        if video_res is None and not text and "LIVE" in note:
            raise RuntimeError("Video là buổi phát trực tiếp vừa kết thúc, YouTube chưa xử lý xong nên chưa có phụ đề "
                               "và AI chưa xem được. Thường mất vài giờ (có khi hơn một ngày), hãy thử lại sau.")
        if video_res is None and not text:
            raise RuntimeError("Video không có phụ đề và mô tả quá ngắn nên không có chữ để tóm tắt. "
                               + ("Gemini cũng không xem được video: " + note.split("Gemini xem video: ")[-1] if has_gemini else
                                  "Thêm GEMINI_API_KEY (miễn phí) để AI nghe thẳng nội dung video."))
    elif kind == "url":
        title, text = fetch_article(val)
        source = val
    else:
        title, text, source = (val.split("\n", 1)[0][:80] or "Văn bản"), val, ""
    limit = int(cfg.get("max_input_chars", 200000))
    if len(text) > limit:
        text = text[:limit]
        note = (note + "; " if note else "") + f"nội dung dài, chỉ tóm tắt {limit:,} ký tự đầu".replace(",", ".")
    prov = cfg.get("provider", "auto")
    res, method, fails = None, "", []
    ways = [("gemini", gemini_summary, lambda: f"Gemini ({(res or {}).get('_model') or cfg.get('gemini_model')}, miễn phí)",
             lambda: bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"))),
            ("claude", claude_summary, lambda: "Claude Haiku 5.5" if cfg.get("model") == "claude-haiku-5-5" else f"Claude ({cfg.get('model')})",
             has_claude_credentials)]
    if video_res is not None:
        res, method = video_res, f"Gemini ({video_res.get('_model')}, nghe video, miễn phí)"
    for name, fn, label, ready in ([] if video_res is not None else ways):
        if prov not in ("auto", name) or (prov == "auto" and not ready()):
            continue
        try:
            res = fn(title, text, cfg); method = label()
            break
        except Exception as e:  # noqa
            if prov == name:
                raise
            fails.append(f"{label().split(' (')[0]}: {str(e)[:80] or type(e).__name__}")
    if fails:
        note = (note + "; " if note else "") + "; ".join(fails)
    if res is not None:
        res.pop("_model", None)
    if res is None:
        res = extractive_summary(title, text)
        method = "Trích câu (không dùng AI, miễn phí)"
    item = {"id": str(int(time.time() * 1000)), "created_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "kind": kind, "source": source, "input_preview": "" if source else inp[:160],
            "title": res.get("title") or title, "summary": res.get("summary", ""), "key_points": res.get("key_points", []),
            "method": method, "note": note, "chars": len(text)}
    for k in ("cost_usd", "tokens"):
        if k in res:
            item[k] = res[k]
    items = [item] + load_items()
    save_items(items)
    return item

def delete(item_id):
    items = [x for x in load_items() if x.get("id") != item_id]
    save_items(items)
    return len(items)

def cfg_from_sources():
    try:
        with open(os.path.join(HERE, "sources.json"), encoding="utf-8") as f:
            return json.load(f).get("summarize") or {}
    except Exception:  # noqa
        return {}

if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.path.insert(0, HERE)
    args = sys.argv[1:]
    # GitHub Actions truyền qua biến môi trường (không chèn vào lệnh shell, tránh lỗi bảo mật)
    action = os.environ.get("SUMMARIZE_ACTION") or ("delete" if args[:1] == ["--delete"] else "summarize")
    try:
        if action == "delete":
            target = os.environ.get("SUMMARIZE_ID") or (args[1] if len(args) > 1 else "")
            print("còn lại", delete(target), "bản tóm tắt")
        else:
            text = os.environ.get("SUMMARIZE_INPUT") or " ".join(args)
            print(json.dumps(summarize(text, cfg_from_sources()), ensure_ascii=False, indent=1))
    except Exception as e:  # noqa
        print("Lỗi:", e, file=sys.stderr)
        sys.exit(1)
