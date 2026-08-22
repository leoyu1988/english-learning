import argparse
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from collections.abc import Callable
from pathlib import Path
from typing import Any

import uvicorn

from english_learning.main import create_app
from english_learning.settings import Settings


LOCAL_URL = "http://127.0.0.1:8000"


def require_frontend(frontend_dist: Path) -> None:
    if not (frontend_dist / "index.html").is_file():
        raise SystemExit("前端尚未构建，请运行：npm --prefix web run build")


def open_browser_when_ready(
    url: str,
    *,
    urlopen: Callable[..., Any] = urllib.request.urlopen,
    browser_open: Callable[[str], Any] = webbrowser.open,
    sleep: Callable[[float], Any] = time.sleep,
    attempts: int = 100,
) -> None:
    health_url = f"{url}/api/health"
    for _attempt in range(attempts):
        try:
            with urlopen(health_url, timeout=0.2) as response:
                if response.status == 200:
                    browser_open(url)
                    return
        except (urllib.error.URLError, TimeoutError):
            sleep(0.1)


def main(
    settings: Settings | None = None,
    *,
    open_browser: bool = True,
    server_runner: Callable[..., Any] = uvicorn.run,
    browser_waiter: Callable[[str], Any] = open_browser_when_ready,
) -> None:
    resolved = settings or Settings.load()
    require_frontend(resolved.frontend_dist)
    app = create_app(resolved)
    if open_browser:
        browser_thread = threading.Thread(
            target=browser_waiter,
            args=(LOCAL_URL,),
            daemon=True,
        )
        browser_thread.start()
    server_runner(
        app,
        host="127.0.0.1",
        port=8000,
        log_level="info",
        access_log=False,
    )


def cli() -> None:
    parser = argparse.ArgumentParser(description="启动英语学习本地 Web 系统")
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="启动服务但不自动打开浏览器",
    )
    arguments = parser.parse_args()
    main(open_browser=not arguments.no_browser)


if __name__ == "__main__":
    cli()
