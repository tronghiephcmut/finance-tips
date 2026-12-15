#!/usr/bin/env python3
"""
claude_glm.py - mở Claude Code (bản terminal) chạy bằng model GLM của Z.ai.

Windows: nhấp đúp claude-glm.bat     Mac/Linux: python3 claude_glm.py

Cần gói GLM Coding Plan và Claude Code: npm install -g @anthropic-ai/claude-code
Key: dòng ZAI_API_KEY=... trong file .env (không lên Git); không có thì chương trình hỏi mỗi lần mở.
Cấu hình chỉ có tác dụng trong cửa sổ này, không đụng app Claude hay ~/.claude/settings.json.
"""
import getpass, os, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
# Theo https://docs.z.ai/devpack/tool/claude (12/2026). Z.ai ra model mới thì sửa ở đây.
SETTINGS = {
    "ANTHROPIC_BASE_URL": "https://api.z.ai/api/anthropic",
    "ANTHROPIC_DEFAULT_OPUS_MODEL": "glm-5.4[1m]",
    "ANTHROPIC_DEFAULT_SONNET_MODEL": "glm-5.4[1m]",
    "ANTHROPIC_DEFAULT_HAIKU_MODEL": "glm-5.3-flash[1m]",
    "API_TIMEOUT_MS": "3000000",
}

def saved_key():
    try:
        with open(os.path.join(HERE, ".env"), encoding="utf-8-sig") as f:
            for line in f:
                k, _, v = line.strip().partition("=")
                if k.strip() == "ZAI_API_KEY":
                    return v.strip().strip('"').strip("'")
    except OSError:
        pass
    return os.environ.get("ZAI_API_KEY", "")

def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    claude = shutil.which("claude")
    if not claude:
        print("Máy này chưa có Claude Code. Cài bằng: npm install -g @anthropic-ai/claude-code")
        return 1
    key = saved_key()
    if not key:
        print("Nhập key Z.ai rồi Enter (chữ không hiện ra; trong cửa sổ này, chuột phải để dán):")
        key = getpass.getpass("Key: ").strip()
    if not key:
        print("Chưa có key nên không mở.")
        return 1
    # Bỏ cấu hình Anthropic sẵn có, kẻo key của Anthropic bị gửi sang Z.ai hoặc được ưu tiên dùng
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("ANTHROPIC_") and k != "ZAI_API_KEY"}
    env.update(SETTINGS, ANTHROPIC_AUTH_TOKEN=key)
    print("Đang mở Claude Code với GLM. Gõ /status để kiểm tra, /exit để thoát.")
    return subprocess.run([claude, *sys.argv[1:]], cwd=HERE, env=env).returncode

if __name__ == "__main__":
    sys.exit(main())
