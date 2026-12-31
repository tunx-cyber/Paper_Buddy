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


def wait_ready(port: int, timeout: float = 30.0) -> bool:
    deadline = time.time() + timeout
    url = f"http://127.0.0.1:{port}/api/status"
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1) as r:
                if r.status == 200:
                    return True
        except Exception:  # noqa: BLE001
            time.sleep(0.3)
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


def main() -> None:
    from app.config import settings

    port = pick_port(int(os.environ.get("PORT", settings.port)))
    url = f"http://127.0.0.1:{port}"
    print(f"[{APP_NAME}] starting server on {url}")
    start_server(port)
    if not wait_ready(port):
        print(f"[{APP_NAME}] server did not become ready, opening browser anyway")
    print(f"[{APP_NAME}] ready: {url}")

    webview = None
    try:
        import webview  # noqa: F811
    except Exception as e:  # noqa: BLE001
        print(f"[{APP_NAME}] 缺少桌面依赖 pywebview（{e}）。请先执行：cd backend && uv sync")

    if webview is None:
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
        webview.create_window(APP_NAME, url, width=1240, height=880, min_size=(900, 620))
        webview.start()
    except Exception as e:  # noqa: BLE001
        print(f"[{APP_NAME}] 窗口启动失败（{e}），已改用浏览器打开")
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
