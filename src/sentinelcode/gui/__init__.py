"""Optional local desktop entry point. CLI users need no Qt installation."""
import argparse
import os
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory

from ..workspace import Workspace


def main(argv=None):
    parser = argparse.ArgumentParser(prog="sentinelcode-gui")
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--home", type=Path, help="Private operator store")
    options.add_argument("--demo", action="store_true", help="Use a disposable sample project")
    args = parser.parse_args(argv)
    try:
        from PySide6.QtWidgets import QApplication
        from .window import Window
    except ImportError:
        parser.error("Install sentinelcode-ai[gui] and the Qt platform libraries.")
    if not any(os.environ.get(k) for k in ("DISPLAY", "WAYLAND_DISPLAY", "QT_QPA_PLATFORM")):
        parser.error("Launch from a desktop session.")
    prior = os.umask(0o077)
    try:
        app = QApplication(["sentinelcode-gui"])
        app.setApplicationName("SentinelCode AI")
        app.setStyle("Fusion")
        with TemporaryDirectory() if args.demo else nullcontext() as temporary:
            if args.demo:
                from .demo import populate
                store = populate(Path(temporary))
            else:
                store = Workspace(args.home or Path.home() / ".sentinelcode")
            window = Window(store, demo=args.demo)
            window.show()
            return app.exec()
    finally:
        os.umask(prior)
