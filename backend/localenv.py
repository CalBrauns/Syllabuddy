"""Loads backend/.env, if there is one, for running on your own computer.

Import this before anything that reads settings. Real environment variables win.
"""
import os
from pathlib import Path

_file = Path(__file__).parent / ".env"
if _file.exists():
    for _line in _file.read_text(encoding="utf-8-sig").splitlines():
        _key, _eq, _value = _line.partition("=")
        if _eq and not _key.strip().startswith("#"):
            os.environ.setdefault(_key.strip(), _value.strip().strip("\"'"))
