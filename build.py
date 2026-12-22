#!/usr/bin/env python3
"""PyInstaller 打包小狗浏览器（Qt WebEngine 体积较大，属正常）。"""
import subprocess, sys
cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--onefile",
       "--windowed", "--name", "puppy-browser",
       "--collect-all", "browsercore",
       "--collect-all", "PySide6.QtWebEngineCore",
       "--collect-all", "PySide6.QtWebEngineWidgets",
       "puppy_browser.py"]
print("Running:", " ".join(cmd))
raise SystemExit(subprocess.call(cmd))
