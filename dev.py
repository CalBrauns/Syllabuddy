"""Runs Syllabuddy on your own computer for testing.

    python dev.py

Needs Python 3.10+, Node 20+, and a Claude API key in backend/.env:

    ANTHROPIC_API_KEY=sk-ant-...

It uses its own small database in the .dev folder, so it never touches the live
one, and it skips logins. Delete the .dev folder to start fresh.
"""
import hashlib
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND, FRONTEND, DEV = ROOT / "backend", ROOT / "frontend", ROOT / ".dev"
VENV = DEV / "venv"
PYTHON = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
DB_PORT, API_PORT, WEB_PORT = 54329, 8000, 5173
ENV = {
    **os.environ,
    "DATABASE_URL": f"postgresql://postgres@127.0.0.1:{DB_PORT}/postgres?sslmode=disable",
    "DB_POOL_SIZE": "1",  # the test database handles one connection at a time
    "DEV_MODE": "true",
    "BETA_MODE": "true",
    "PYTHONUNBUFFERED": "1",
}


def stop(message: str):
    print(f"\n{message}")
    sys.exit(1)


def is_open(port: int) -> bool:
    for host in ("127.0.0.1", "::1"):
        try:
            socket.create_connection((host, port), timeout=0.5).close()
            return True
        except OSError:
            pass
    return False


def once(name: str, source: Path, command: list, cwd: Path):
    """Run an install step only when the file it depends on has changed."""
    stamp = DEV / f"{name}.done"
    current = hashlib.sha256(source.read_bytes()).hexdigest()
    if stamp.exists() and stamp.read_text() == current:
        return
    print(f"Installing {name}. This can take a few minutes the first time...")
    if subprocess.run(command, cwd=cwd).returncode:
        stop(f"Installing {name} failed. The reason is just above.")
    stamp.write_text(current)


def has_claude_key() -> bool:
    if os.getenv("ANTHROPIC_API_KEY"):
        return True
    env = BACKEND / ".env"
    return env.exists() and any(
        line.split("=", 1)[0].strip() == "ANTHROPIC_API_KEY" and line.split("=", 1)[-1].strip()
        for line in env.read_text(encoding="utf-8-sig").splitlines() if "=" in line)


def main():
    if sys.version_info < (3, 10):
        stop("Syllabuddy needs Python 3.10 or newer.")
    node, npm = shutil.which("node"), shutil.which("npm")
    if not (node and npm):
        stop("Node.js isn't installed. Get it from nodejs.org, then try again.")
    if not has_claude_key():
        stop("Add your Claude API key first. Open backend/.env and add a line like:\n\n    ANTHROPIC_API_KEY=sk-ant-...")
    for port in (DB_PORT, API_PORT, WEB_PORT):
        if is_open(port):
            stop(f"Something is already using port {port}. Close any other Syllabuddy window and try again.")

    DEV.mkdir(exist_ok=True)
    if not PYTHON.exists():
        print("Setting up Python...")
        subprocess.run([sys.executable, "-m", "venv", str(VENV)], check=True)
    once("backend packages", BACKEND / "requirements.txt",
         [str(PYTHON), "-m", "pip", "install", "-q", "--disable-pip-version-check", "-r", "requirements.txt"], BACKEND)
    once("frontend packages", FRONTEND / "package-lock.json",
         [npm, "ci", "--no-audit", "--no-fund", "--loglevel=error"], FRONTEND)

    # Shut everything down however this window gets closed
    for name in ("SIGTERM", "SIGBREAK", "SIGHUP"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), signal.default_int_handler)

    modules = FRONTEND / "node_modules"
    running = []

    def start(name: str, command: list, cwd: Path, port: int):
        log = open(DEV / f"{name}.log", "w", encoding="utf-8")
        process = subprocess.Popen(command, cwd=cwd, env=ENV, stdout=log, stderr=subprocess.STDOUT)
        running.append((name, process))
        for _ in range(120):
            if process.poll() is not None:
                stop(f"The {name} stopped. See {DEV / f'{name}.log'}")
            if is_open(port):
                return
            time.sleep(0.5)
        stop(f"The {name} didn't start in time. See {DEV / f'{name}.log'}")

    try:
        print("Starting...")
        start("database", [node, str(modules / "@electric-sql/pglite-socket/dist/scripts/server.js"),
                           f"--db={DEV / 'database'}", f"--port={DB_PORT}", "--max-connections=10"], ROOT, DB_PORT)
        if subprocess.run([str(PYTHON), "dev_migrate.py"], cwd=BACKEND, env=ENV).returncode:
            stop("Setting up the test database failed. The reason is just above.")
        start("backend", [str(PYTHON), "-m", "uvicorn", "main:app", "--port", str(API_PORT)], BACKEND, API_PORT)
        start("website", [node, str(modules / "vite/bin/vite.js"), "--port", str(WEB_PORT), "--strictPort"], FRONTEND, WEB_PORT)

        url = f"http://localhost:{WEB_PORT}"
        print(f"\nSyllabuddy is running at {url}\nKeep this window open. Close it to stop.")
        if "--no-browser" not in sys.argv:
            webbrowser.open(url)
        while all(p.poll() is None for _, p in running):
            time.sleep(1)
        name = next(n for n, p in running if p.poll() is not None)
        stop(f"The {name} stopped. See {DEV / f'{name}.log'}")
    except KeyboardInterrupt:
        print("\nStopping...")
    finally:
        for _, process in reversed(running):
            process.terminate()
        for _, process in running:
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()


if __name__ == "__main__":
    main()
