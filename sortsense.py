"""SortSense desktop launcher: opens the window. Also --version and --smoke-test."""

from __future__ import annotations

import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

# A windowed Windows program has no console, and some libraries write to it regardless
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")


def _use_temporary_data(folder: Path) -> None:
    """Nothing of the user's may be touched: no real rules, downloads or folders."""
    from app.config import settings
    for name in ("Downloads", "sorted"):
        (folder / name).mkdir()
    os.environ["SORTSENSE_SETTINGS_FILE"] = str(folder / "settings.json")
    os.environ["SORTSENSE_WATCHED_DIR"] = str(folder / "Downloads")
    os.environ["SORTSENSE_FOLDER_ROOTS"] = str(folder / "sorted")
    settings.sorted_base_dir = folder / "sorted"
    for name in ("rules", "history", "state"):
        setattr(settings, f"{name}_file", folder / f"{name}.json")


def run_smoke_test(window: bool = True) -> int:
    """
    Check an installed copy on temporary data: file a document by a rule and undo it through the
    same API the screens use, then open the real window and wait until its first screen is drawn.
    """
    import shutil
    import tempfile
    import time
    import urllib.request

    folder = Path(tempfile.mkdtemp(prefix="sortsense_smoketest_")).resolve()
    saved_env = dict(os.environ)
    from app.config import settings
    saved = {n: getattr(settings, n) for n in ("sorted_base_dir", "rules_file", "history_file", "state_file")}
    engine = server = None
    try:
        _use_temporary_data(folder)
        from app.desktop import Server, open_window
        from app.engine import SortSenseEngine
        from app.ingestion import ingest_file
        from app.resources import get_resource_path

        engine = SortSenseEngine()
        engine.add_instruction("Move all invoices into Bills")
        server = Server(engine)
        server.start()

        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

        def call(method: str, path: str) -> bytes:
            request = urllib.request.Request(f"http://127.0.0.1:{server.port}{path}", method=method,
                                             headers={"X-SortSense-Key": server.key})
            with opener.open(request, timeout=20) as answer:
                return answer.read()

        original = folder / "Downloads" / "scan0001.txt"
        original.write_text("Tax Invoice\nInvoice Number: INV-9\nBill To: A Customer\nTotal Due: 90\n", encoding="utf-8")
        call("POST", "/organize-existing")
        deadline = time.monotonic() + 60
        while not (moved := engine.history.get_history()) and time.monotonic() < deadline:
            time.sleep(0.2)
        assert moved and not original.exists(), "The file was not filed"
        assert Path(moved[0].destination_path).parent.name == "Bills", f"Wrong folder: {moved[0].destination_path}"
        call("POST", f"/history/{moved[0].operation_id}/undo")
        assert original.exists(), "Undo did not bring the file back"

        for name in ("/", "/app.js", "/style.css", "/fonts/outfit.woff2"):
            assert call("GET", name), f"{name} is missing"
        assert get_resource_path("assets/tessdata/eng.traineddata").is_file(), "Text recognition data is missing"
        assert ingest_file(get_resource_path("assets/icon.png")).extraction_status == "unsupported"

        if window:
            drawn = []

            def close_when_drawn(win) -> None:
                drawn.append(server.ready.wait(60))
                time.sleep(1)
                if picture := saved_env.get("SORTSENSE_SMOKE_PICTURE"):
                    from PIL import ImageGrab
                    time.sleep(7)  # let the opening animation finish
                    try:
                        ImageGrab.grab().save(picture)
                    except Exception as exc:
                        print(f"No picture: {exc}", file=sys.stderr)
                win.destroy()

            open_window(server, close_when_drawn)
            assert drawn == [True], "The window did not show the first screen"
        print("Smoke test passed")
        return 0
    except Exception as exc:
        import traceback
        report = traceback.format_exc()
        print(report, file=sys.stderr)
        if target := saved_env.get("SORTSENSE_SMOKE_REPORT"):  # a windowed program has nowhere to print
            Path(target).write_text(report, encoding="utf-8")
        print(f"Smoke test failed: {exc}", file=sys.stderr)
        return 1
    finally:
        if engine is not None:
            engine.stop(timeout=1.0)
        if server is not None:
            server.stop()
        for name, value in saved.items():
            setattr(settings, name, value)
        os.environ.clear()
        os.environ.update(saved_env)
        shutil.rmtree(folder, ignore_errors=True)


def main() -> None:
    if len(sys.argv) > 1:
        if sys.argv[1] in ("--version", "-v"):
            from app import __version__
            print(f"SortSense v{__version__}")
            sys.exit(0)
        elif sys.argv[1] == "--smoke-test":
            sys.exit(run_smoke_test())

    from app.desktop import run
    sys.exit(run())


if __name__ == "__main__":
    main()
