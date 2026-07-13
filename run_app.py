"""Launcher: initialize database, start Streamlit, auto-open browser."""
import os
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent


def _configure_console() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def _launcher_env() -> dict[str, str]:
    env = os.environ.copy()
    env.setdefault("PYTHONUTF8", "1")
    env.setdefault("PYTHONIOENCODING", "utf-8")
    return env


def _find_free_port(preferred: int = 8501) -> int:
    for port in range(preferred, preferred + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(0.2)
            if sock.connect_ex(("127.0.0.1", port)) != 0:
                return port
    return preferred


def main():
    _configure_console()
    env = _launcher_env()
    port = _find_free_port()
    streamlit_url = f"http://localhost:{port}"

    # 1. Init database
    print("Initializing database...")
    result = subprocess.run(
        [sys.executable, str(PROJECT_DIR / "init_db.py")],
        cwd=str(PROJECT_DIR),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
    )
    if result.returncode != 0:
        print("Database initialization failed:")
        print(result.stderr)
        input("Press Enter to exit...")
        return

    # 2. Start Streamlit in background
    print("Starting NL2SQL product Q&A system...")
    streamlit = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "streamlit",
            "run",
            "app.py",
            "--server.headless",
            "true",
            "--server.port",
            str(port),
        ],
        cwd=str(PROJECT_DIR),
        stdin=subprocess.DEVNULL,
        env=env,
    )

    # 3. Wait for server to be ready, then open browser
    print("Waiting for service...")
    for _ in range(30):
        try:
            urllib.request.urlopen(streamlit_url, timeout=1)
            print(f"Service ready. Opening browser: {streamlit_url}")
            webbrowser.open(streamlit_url)
            break
        except Exception:
            time.sleep(1)
    else:
        print(f"Service startup timed out. Please open manually: {streamlit_url}")

    # 4. Wait for user to close
    print("\nPress Ctrl+C or close this window to exit...")
    try:
        streamlit.wait()
    except KeyboardInterrupt:
        streamlit.terminate()
        print("Exited.")


if __name__ == "__main__":
    main()
