"""Paper Buddy 桌面端（macOS / Windows）。

职责：在后台线程启动本地 FastAPI 服务（仅 127.0.0.1），用独立窗口（pywebview）加载 Vue 前端，
并提供系统托盘（常驻 / 打开 / 退出）。

从源码运行：
    cd backend && uv sync --extra desktop
    uv run python ../desktop/app.py

打包：见 desktop/build_macos.sh / desktop/build_windows.ps1
"""
from __future__ import annotations

import os
import socket
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

APP_NAME = "Paper Buddy"


def repo_root() -> Path:
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
        return base
    return Path(__file__).resolve().parents[1]


ROOT = repo_root()
sys.path.insert(0, str(ROOT / "backend"))


def app_home() -> Path:
    """冻结后 .env 与 data/ 放在用户目录，避免写入只读的打包目录。"""
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    home = base / APP_NAME
    home.mkdir(parents=True, exist_ok=True)
    return home


if getattr(sys, "frozen", False):
    os.environ.setdefault("PAPERBUDDY_HOME", str(app_home()))


def pick_port(preferred: int) -> int:
    for port in (preferred, *range(preferred + 1, preferred + 20)):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    return preferred


def start_server(port: int) -> None:
    import uvicorn

    os.environ.setdefault("PAPERBUDDY_DESKTOP", "1")
    config = uvicorn.Config(
        "app.main:app", host="127.0.0.1", port=port, log_level="info", access_log=False
    )
    server = uvicorn.Server(config)
    threading.Thread(target=server.run, daemon=True, name="uvicorn").start()


def wait_ready(port: int, timeout: float = 60.0) -> bool:
    deadline = time.time() + timeout
    url = f"http://127.0.0.1:{port}/api/status"
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1) as r:
                if r.status == 200:
                    return True
        except Exception:  # noqa: BLE001
            time.sleep(0.1)
    return False


def make_tray_icon(url: str):
    try:
        import pystray
        from PIL import Image, ImageDraw
    except Exception:  # noqa: BLE001
        return None

    img = Image.new("RGBA", (64, 64), (250, 249, 245, 255))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((6, 6, 58, 58), radius=14, fill=(217, 119, 87, 255))
    draw.text((16, 20), ">_", fill=(255, 255, 255, 255))

    def open_window(_icon, _item):
        webbrowser.open(url)

    def quit_app(icon, _item):
        icon.stop()
        os._exit(0)

    return pystray.Icon(
        APP_NAME,
        img,
        APP_NAME,
        menu=pystray.Menu(
            pystray.MenuItem("打开 Paper Buddy", open_window, default=True),
            pystray.MenuItem("退出", quit_app),
        ),
    )


SPLASH_HTML = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>Paper Buddy</title>
<style>
  html, body { height: 100%; margin: 0; }
  body { background: #FAF9F5; color: #141413; display: flex; align-items: center; justify-content: center;
         font-family: -apple-system, BlinkMacSystemFont, "Helvetica Neue", "PingFang SC", sans-serif; }
  .wrap { text-align: center; }
  .mark { font-family: ui-monospace, Menlo, monospace; color: #D97757; font-size: 22px; margin-bottom: 10px; }
  h1 { font-family: Georgia, "Times New Roman", serif; font-weight: 500; font-size: 28px; margin: 0 0 8px; }
  p { color: #5C5C57; font-size: 14px; margin: 0; }
</style></head>
<body><div class="wrap">
  <div class="mark">&gt;_</div>
  <h1>Paper Buddy</h1>
  <p>正在启动本地服务…</p>
</div></body></html>"""

ERROR_HTML = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>Paper Buddy</title></head>
<body style="font-family:-apple-system,sans-serif;background:#FAF9F5;color:#141413;padding:48px">
  <h1 style="font-family:Georgia,serif;font-weight:500">本地服务启动超时</h1>
  <p style="color:#5C5C57">请稍等片刻后刷新，或手动在浏览器打开 <a href="{url}">{url}</a>。</p>
</body></html>"""


def main() -> None:
    port = pick_port(int(os.environ.get("PORT") or 8000))
    url = f"http://127.0.0.1:{port}"
    print(f"[{APP_NAME}] starting server on {url}")
    # 先起服务（后台线程），与 GUI 初始化并行，不在窗口出现前干等
    start_server(port)

    try:
        import webview
    except Exception as e:  # noqa: BLE001
        print(f"[{APP_NAME}] 缺少桌面依赖 pywebview（{e}）。请先执行：cd backend && uv sync")
        wait_ready(port)
        webbrowser.open(url)
        _wait_forever()
        return

    tray = make_tray_icon(url)
    try:
        if tray is not None:
            if sys.platform == "darwin":
                # macOS 上 pystray 必须跑在主线程，用 run_detached 与 webview 共存
                tray.run_detached()
            else:
                threading.Thread(target=tray.run, daemon=True).start()

        # 立刻显示窗口（启动画面），服务就绪后再切换到正式页面
        window = webview.create_window(
            APP_NAME, html=SPLASH_HTML, width=1240, height=880, min_size=(900, 620)
        )

        def after_gui() -> None:
            if wait_ready(port):
                window.load_url(url)
                print(f"[{APP_NAME}] ready: {url}")
            else:
                window.load_html(ERROR_HTML.replace("{url}", url))
                print(f"[{APP_NAME}] server did not become ready in time")

        webview.start(after_gui)
    except Exception as e:  # noqa: BLE001
        print(f"[{APP_NAME}] 窗口启动失败（{e}），已改用浏览器打开")
        wait_ready(port)
        webbrowser.open(url)
        _wait_forever()


def _wait_forever() -> None:
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
