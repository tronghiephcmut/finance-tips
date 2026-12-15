#!/usr/bin/env python3
"""
git_menu.py - cửa sổ nút bấm thay cho việc gõ lệnh Git.

Windows: nhấp đúp git-menu.bat     Mac: nhấp đúp git-menu.command     Linux: python3 git_menu.py

Nguyên tắc: không bao giờ ghi đè hay xoá việc của ai (không force push, không reset). Có lỗi hoặc xung đột
thì dừng, đưa repo về trạng thái an toàn và báo rõ. Chỉ dùng thư viện chuẩn.
"""
import argparse, os, queue, re, subprocess, sys, threading, webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))
BLOCK = re.compile(r'(<script id="market-data" type="application/json">)(.*?)(</script>)', re.S)
ENV = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_EDITOR": "true", "PYTHONIOENCODING": "utf-8"}


class Stop(Exception):
    """Dừng có chủ đích, kèm lời giải thích cho người dùng."""


# ----------------------------------------------------------------- Lệnh Git (không dính giao diện)
def run(*cmd):
    try:
        r = subprocess.run(cmd, cwd=HERE, env=ENV, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, encoding="utf-8", errors="replace",
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except FileNotFoundError:
        raise Stop(f"Máy này chưa cài {cmd[0]}.")
    return r.returncode, r.stdout.rstrip()

def git(*args, fail="Lệnh Git bị lỗi"):
    code, out = run("git", "-c", "core.quotepath=off", "-c", "core.safecrlf=false", *args)
    if code:
        raise Stop(f"{fail}:\n{out}")
    return out

def ready():
    """Dừng nếu repo đang ở trạng thái mà menu không nên tự xử lý. Trả về tên nhánh."""
    for name in ("rebase-merge", "rebase-apply", "MERGE_HEAD", "CHERRY_PICK_HEAD"):
        if os.path.exists(os.path.join(HERE, git("rev-parse", "--git-path", name))):
            raise Stop("Repo đang dở một lần gộp code (merge/rebase). Cần xử lý xong trước, hãy nhờ AI hỗ trợ.")
    branch = git("branch", "--show-current")
    if not branch:
        raise Stop("Repo không đứng ở nhánh nào (detached HEAD). Hãy nhờ AI đưa về đúng nhánh.")
    return branch

def has_upstream():
    return run("git", "rev-parse", "--abbrev-ref", "@{u}")[0] == 0

def count(rng):
    return int(git("rev-list", "--count", rng))

def changes():
    return git("status", "--short", "--untracked-files=all").splitlines()

def read_page():
    with open(os.path.join(HERE, "index.html"), encoding="utf-8") as f:
        return f.read()

def page_data_changed():
    """Khối số liệu trong index.html có khác bản đã commit không (do chạy fetch_data.py / --serve trên máy)."""
    code, old = run("git", "show", "HEAD:index.html")
    a, b = BLOCK.search(old) if code == 0 else None, BLOCK.search(read_page())
    return bool(a and b and a.group(2) != b.group(2))

def restore_page_data():
    """Trả khối số liệu về bản đã commit, giữ nguyên phần giao diện đang sửa."""
    old = BLOCK.search(git("show", "HEAD:index.html")).group(2)
    page = BLOCK.sub(lambda m: m.group(1) + old + m.group(3), read_page(), count=1)
    with open(os.path.join(HERE, "index.html"), "w", encoding="utf-8", newline="\n") as f:
        f.write(page)

def check(log):
    log("Đang chạy check.py…")
    code, out = run(sys.executable, os.path.join(HERE, "check.py"))
    log(out)
    if code:
        raise Stop("check.py báo LỖI nên chưa đẩy gì lên GitHub. Sửa các dòng LỖI ở trên rồi bấm lại.")

def start_work(log):
    ready()
    if not has_upstream():
        raise Stop("Nhánh này chưa có trên GitHub nên không có gì để lấy về.")
    log("Đang lấy bản mới nhất…")
    git("fetch", fail="Không kết nối được GitHub")
    ahead, behind = count("@{u}..HEAD"), count("HEAD..@{u}")
    if ahead and behind:
        log(f"Máy này có {ahead} commit chưa đẩy, GitHub có {behind} commit mới. Bấm 'Save & push' để gộp hai bên.")
    elif behind:
        git("merge", "--ff-only", "@{u}", fail="Chưa lấy về được vì có file đang sửa dở trùng với bản mới. "
                                               "Không có gì bị mất; bấm 'Save & push' để lưu trước")
        log(f"Đã lấy về {behind} commit mới.")
    else:
        log("Máy này đã có bản mới nhất." + (f" Còn {ahead} commit chưa đẩy lên." if ahead else ""))
    path = os.path.join(HERE, "docs", "STATUS.md")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            parts = re.split(r"(?m)^(?=## )", f.read())
        for p in parts:
            if p.startswith(("## Đang làm", "## Việc tiếp theo")):
                log("\n" + p.strip())

def show_changes(log):
    branch = ready()
    ch = changes()
    log(f"Nhánh: {branch}")
    log(f"{len(ch)} file thay đổi (M = sửa, D = xoá, ?? = mới):\n" + "\n".join(ch) if ch else "Không có file nào thay đổi.")
    if ch:
        log("\n" + git("diff", "HEAD", "--stat"))
    n = count("@{u}..HEAD") if has_upstream() else 0
    if n:
        log(f"\n{n} commit chưa đẩy lên:\n" + git("log", "--format=%h %s", "@{u}..HEAD"))

def save_and_push(log, message="", drop_data=False):
    branch = ready()
    if drop_data:
        restore_page_data()
        log("Đã bỏ phần số liệu thay đổi trong index.html, giữ phần giao diện.")
    ch = changes()
    if ch and not message.strip():
        raise Stop("Cần nhập mô tả thay đổi.")
    check(log)
    if ch:
        git("add", "-A")
        git("commit", "-m", message.strip(), fail="Không commit được")
        log("Đã lưu commit: " + git("log", "-1", "--format=%h %s"))
    if not has_upstream():
        git("push", "-u", "origin", branch, fail="Đã lưu trên máy nhưng chưa đẩy lên được")
        log(f"Đã đẩy nhánh mới {branch} lên GitHub.")
        return
    for attempt in (1, 2, 3):      # bot có thể commit đúng lúc đang đẩy: lấy về rồi thử lại
        git("fetch", fail="Đã lưu trên máy nhưng không kết nối được GitHub")
        if not count("@{u}..HEAD"):
            log("Không có gì để đẩy lên.")
            return
        behind = count("HEAD..@{u}")
        if behind:
            log(f"GitHub có {behind} commit mới, đang gộp…")
            code, out = run("git", "rebase", "@{u}")
            if code:
                files = run("git", "diff", "--name-only", "--diff-filter=U")[1]
                run("git", "rebase", "--abort")
                raise Stop("Thay đổi của bạn xung đột với bản trên GitHub"
                           + (f" ở: {', '.join(files.splitlines())}" if files else f":\n{out}")
                           + "\nChưa đẩy gì lên. Commit của bạn vẫn còn nguyên trên máy; hãy nhờ AI gộp giúp.")
            check(log)
        code, out = run("git", "push")
        if code == 0:
            log("Đã đẩy lên GitHub.")
            return
        if "fetch first" not in out and "non-fast-forward" not in out and "cannot lock ref" not in out:
            break
    raise Stop("Đã lưu trên máy nhưng chưa đẩy lên được:\n" + out)

def actions_url():
    m = re.search(r"github\.com[:/]+([^/\s]+/[^/\s]+?)(?:\.git)?/?$", git("remote", "get-url", "origin"))
    if not m:
        raise Stop("Repo này không nối với GitHub.")
    return f"https://github.com/{m.group(1)}/actions"


# ----------------------------------------------------------------- Cửa sổ
def main(action=None):
    try:
        import tkinter as tk
        from tkinter import scrolledtext
    except ImportError:
        sys.exit("Python trên máy này thiếu tkinter. Mac: brew install python-tk   Ubuntu: sudo apt install python3-tk")
    if sys.platform == "win32":
        try:                       # chữ nét trên màn hình phóng to
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:  # noqa
            pass

    root = tk.Tk()
    root.title("Git menu - " + os.path.basename(HERE))
    root.minsize(620, 420)
    q, buttons = queue.Queue(), []
    bar = tk.Frame(root, padx=10, pady=10)
    bar.pack(fill="x")
    out = scrolledtext.ScrolledText(root, wrap="word", state="disabled", font="TkFixedFont", padx=8, pady=8, height=22)
    out.pack(fill="both", expand=True, padx=10, pady=(0, 10))
    out.tag_config("loi", foreground="#c62828")
    out.tag_config("xong", foreground="#2e7d32")

    def write(text, tag=""):
        out.config(state="normal")
        out.insert("end", text + "\n", tag)
        out.see("end")
        out.config(state="disabled")

    def enable(on):
        for b in buttons:
            b.config(state="normal" if on else "disabled")

    def job(title, fn, *args):
        """Chạy ở luồng riêng để cửa sổ không bị đơ; luồng đó chỉ gửi chữ qua hàng đợi."""
        out.config(state="normal")
        out.delete("1.0", "end")
        out.config(state="disabled")
        write(f"== {title} ==")
        enable(False)
        def work():
            try:
                fn(lambda s: q.put((s, "")), *args)
                q.put(("\nXong.", "xong"))
            except Stop as e:
                q.put((f"\nDỪNG: {e}", "loi"))
            except Exception as e:  # noqa
                q.put((f"\nLỗi không mong đợi: {type(e).__name__}: {e}", "loi"))
            q.put(None)
        threading.Thread(target=work, daemon=False).start()

    def poll():
        while not q.empty():
            item = q.get()
            enable(True) if item is None else write(*item)
        root.after(100, poll)

    def ask_save():
        try:
            ready()
            ch, data = changes(), page_data_changed()
        except (Stop, OSError) as e:
            write(f"\nDỪNG: {e}", "loi")
            return
        if not ch:
            job("Save & push", save_and_push)
            return
        d = tk.Toplevel(root, padx=14, pady=12)
        d.title("Save & push")
        d.transient(root)
        tk.Label(d, text=f"{len(ch)} file sau sẽ được lưu và đẩy lên GitHub:", anchor="w").pack(fill="x")
        box = scrolledtext.ScrolledText(d, width=70, height=min(12, len(ch) + 1), font="TkFixedFont")
        box.insert("1.0", "\n".join(ch))
        box.config(state="disabled")
        box.pack(fill="both", expand=True, pady=6)
        drop = tk.BooleanVar(value=data)
        if data:
            tk.Checkbutton(d, variable=drop, anchor="w", justify="left", wraplength=560,
                           text="Không đẩy số liệu đã đổi trong index.html (nên chọn: bot tự cập nhật mỗi giờ, "
                                "đẩy lên dễ xung đột)").pack(fill="x")
        tk.Label(d, text="Mô tả thay đổi:", anchor="w").pack(fill="x", pady=(6, 0))
        msg = tk.Entry(d)
        msg.pack(fill="x", pady=4)
        row = tk.Frame(d)
        row.pack(fill="x", pady=(8, 0))

        def ok(_=None):
            text = msg.get().strip()
            if not text:
                msg.focus_set()
                d.bell()
                return
            d.destroy()
            job("Save & push", save_and_push, text, data and drop.get())
        tk.Button(row, text="Save & push", command=ok, padx=10).pack(side="right")
        tk.Button(row, text="Cancel", command=d.destroy, padx=10).pack(side="right", padx=6)
        msg.bind("<Return>", ok)
        d.bind("<Escape>", lambda _: d.destroy())
        d.grab_set()
        msg.focus_set()

    def open_actions(log):
        url = actions_url()
        log("Đang mở " + url)
        webbrowser.open(url)

    for name, text, cmd in (("start", "Start work", lambda: job("Start work", start_work)),
                            ("changes", "View changes", lambda: job("View changes", show_changes)),
                            ("save", "Save & push", ask_save),
                            ("actions", "GitHub Actions", lambda: job("GitHub Actions", open_actions))):
        b = tk.Button(bar, text=text, command=cmd, padx=10, pady=8)
        b.pack(side="left", expand=True, fill="x", padx=3)
        buttons.append(b)
        if name == action:
            root.after(200, b.invoke)
    write("Start work: lấy bản mới nhất, xem việc đang dở\n"
          "View changes: chỉ xem, không gửi gì\n"
          "Save & push: kiểm tra, commit, gộp bản mới của bot rồi push\n"
          "GitHub Actions: mở trang kết quả trên GitHub")
    root.lift()
    root.focus_force()
    poll()
    root.mainloop()

def open_window(action):
    """Mở cửa sổ ở tiến trình riêng rồi thoát ngay (dùng cho nút trong app Claude)."""
    subprocess.Popen([sys.executable, os.path.abspath(__file__), action], cwd=HERE, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
                     creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Menu Git bằng nút bấm")
    ap.add_argument("action", nargs="?", choices=["start", "changes", "save", "actions"], help="bấm sẵn nút này khi mở")
    ap.add_argument("--detach", action="store_true", help="mở cửa sổ ở tiến trình riêng rồi thoát ngay")
    a = ap.parse_args()
    open_window(a.action) if a.detach and a.action else main(a.action)
