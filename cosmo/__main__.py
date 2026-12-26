"""Command-line entry point: python -m cosmo.

Options cover the workspace directory location, the console port and the
run-mode switches that decide watchdog behavior (maintenance answer A3).
"""

from __future__ import annotations

import argparse
import os
import sys

from .app import CosmoApp
from .instance import InstanceLock


def _default_data_dir() -> str:
    # <project root>/data, i.e. the directory that contains the cosmo package
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(root, "data")


def _default_ui_dir() -> str:
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cosmo",
        description="Basalt Cosmo -- local inference engine launcher console.")
    parser.add_argument("--data-dir", default=None,
                        help="workspace directory for settings and logs")
    parser.add_argument("--ui-dir", default=None,
                        help="directory of static console assets")
    parser.add_argument("--port", type=int, default=None,
                        help="override the console port from settings")
    parser.add_argument("--host", default="127.0.0.1",
                        help="address the console binds to")
    parser.add_argument("--no-window", action="store_true",
                        help="service form: no window, watchdog disabled")
    parser.add_argument("--keep-alive", action="store_true",
                        help="alias of --no-window")
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    data_dir = args.data_dir or _default_data_dir()
    ui_dir = args.ui_dir or _default_ui_dir()
    if args.no_window or args.keep_alive:
        mode = "headless"
    else:
        mode = None  # derive from the window_mode setting
    lock = InstanceLock(data_dir)
    lock.acquire()  # refuses to double-open an existing instance
    app = CosmoApp(data_dir, ui_dir=ui_dir, service_mode=mode)
    server = app.start(host=args.host, port=args.port)
    server.start_background()
    if app.service_mode != "headless":
        app.attach_watchdog()
    url = "http://%s:%d/" % (server.host, server.port)
    print("cosmo console: %s (mode=%s, data=%s)" % (url, app.service_mode, app.data_dir))
    sys.stdout.flush()
    try:
        # Park on the app, not on the server object: the /api/web route may
        # replace the listening socket while the launcher runs (A7 rebind).
        app.wait_until_stopped()
    except KeyboardInterrupt:
        pass
    finally:
        app.stop()
        lock.release()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
