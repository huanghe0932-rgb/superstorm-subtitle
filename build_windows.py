"""Build a portable Windows folder with PyInstaller 6.22.3 in a clean venv."""
import importlib.metadata as metadata
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parent
APP = "Superstorm-Subtitle"
VERSION = "0.3.0"
DATA = ["examples"]
DEPS = ["pyinstaller"]
OUT = ROOT/"dist"/APP


def notices():
    target = OUT/"ThirdParty"
    target.mkdir(exist_ok=True)
    prefix = Path(sys.base_prefix)
    shutil.copyfile(prefix/"LICENSE.txt", target/"Python.txt")
    for path in (prefix/"tcl").glob("*/license.terms"):
        shutil.copyfile(path, target/(path.parent.name+".txt"))
    for package in DEPS:
        dist = metadata.distribution(package)
        for relative in dist.files or ():
            if ".dist-info/" not in relative.as_posix():
                continue
            if not any(q in relative.name.lower() for q in ("license", "copying", "notice")):
                continue
            file = target/package/Path(*relative.parts[1:])
            file.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(dist.locate_file(relative), file)


def main():
    if sys.platform != "win32" or sys.maxsize < 2**32:
        raise SystemExit("Use 64-bit Windows and 64-bit Python 3.11.")
    os.chdir(ROOT)
    if OUT.exists():
        raise SystemExit(f"Move the existing build first: {OUT}")
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--onedir",
                    "--windowed", "--noupx", "--log-level=WARN", "--name", APP,
                    "--specpath", str(ROOT/"build"), "app.py"], check=True)
    for directory in DATA:
        shutil.copytree(ROOT/directory, OUT/directory,
                        ignore=shutil.ignore_patterns("*.psd", "__pycache__", ".*", "Thumbs.db"))
    shutil.copyfile(ROOT/"LICENSE", OUT/"LICENSE.txt")
    shutil.copyfile(ROOT/"README.md", OUT/"README.md")
    (OUT/"START-HERE.txt").write_text(
        f"{APP} {VERSION}  |  Windows x64\n\n"
        f"请先解压整个文件夹，双击 {APP}.exe。请保留 _internal 文件夹。\n"
        "点「载入示例」或导入 LRC / SRT，更新预览后另存为新文件。\n"
        "只要文字时，选择「字幕转文稿」，载入一份字幕，选取行，预览后另存为 TXT。\n\n"
        f"Extract the full folder first. Run {APP}.exe and keep _internal beside it.\n"
        "Use 字幕转文稿 to extract a transcript from a single SRT or LRC.\n"
        "https://github.com/huanghe0932-rgb/superstorm-subtitle\n", encoding="utf-8-sig")
    notices()
    subprocess.run([str(OUT/(APP+".exe")), "--self-test"], cwd=OUT, check=True, timeout=100)
    archive = OUT.parent/f"{APP}-{VERSION}-windows-x64.zip"
    with zipfile.ZipFile(archive, "x", zipfile.ZIP_DEFLATED, compresslevel=8) as dest:
        for path in sorted(OUT.rglob("*")):
            if path.is_file():
                dest.write(path, path.relative_to(OUT.parent))
    print(archive.name, archive.stat().st_size)


if __name__ == "__main__":
    main()
