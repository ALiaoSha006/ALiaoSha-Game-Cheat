# -*- coding: utf-8 -*-
"""构建脚本：把源码打包成单文件 exe，直接输出到源码文件夹。

用法：py -3.15 build.py
"""
import os
import sys
import shutil
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = "ALiaoSha-Game-Cheat"
DIST = os.path.join(HERE, "dist")
BUILD = os.path.join(HERE, "build")
SPEC = os.path.join(HERE, NAME + ".spec")

cmd = [
    sys.executable, "-m", "PyInstaller",
    "--noconfirm",
    "--clean",
    "--onefile",
    "--windowed",
    "--name", NAME,
    "--distpath", DIST,
    "--workpath", BUILD,
    "--specpath", HERE,
    "--icon", os.path.join(HERE, "icon.ico"),
    "--hidden-import", "PyQt5.sip",
    "--collect-submodules", "PyQt5",
]
for asset in ("logo.png", "about_logo.png", "theme.json"):
    path = os.path.join(HERE, asset)
    if os.path.isfile(path):
        cmd += ["--add-data", path + os.pathsep + "."]
cmd.append(os.path.join(HERE, "main.py"))

print("[1/3] 正在打包…")
subprocess.check_call(cmd, cwd=HERE)

src = os.path.join(DIST, NAME + ".exe")
dst = os.path.join(HERE, NAME + ".exe")
print("[2/3] 复制 exe 到源码文件夹…")
shutil.copy2(src, dst)

print("[3/3] 清理临时文件…")
for path in (DIST, BUILD, SPEC):
    if os.path.isdir(path):
        shutil.rmtree(path, ignore_errors=True)
    elif os.path.isfile(path):
        try:
            os.remove(path)
        except OSError:
            pass

print("完成：", dst)
