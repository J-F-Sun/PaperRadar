"""Build and verify a native single-file PaperRadar distribution."""

import os
import platform
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from importlib.metadata import version
from pathlib import Path

root = Path(__file__).resolve().parents[1]
system = {"win32": "windows", "darwin": "macos", "linux": "linux"}[sys.platform]
machine = platform.machine().lower()
arch = {"amd64": "x64", "x86_64": "x64", "aarch64": "arm64"}.get(machine, machine)
name = f"paperradar-{system}-{arch}"
binary = root / "dist" / (name + (".exe" if system == "windows" else ""))


def build():
    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--onefile",
            "--console",
            "--noconfirm",
            "--name",
            name,
            "--specpath",
            "build",
            "--paths",
            "src",
            "--copy-metadata",
            "paperradar",
            "--collect-all",
            "textual",
            "--add-data",
            f"{root / 'src/paperradar/data'}:paperradar/data",
            "scripts/standalone.py",
        ],
        cwd=root,
        check=True,
        env=dict(os.environ, PYINSTALLER_CONFIG_DIR=str(root / "build/cache")),
    )


def verify():
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ, PAPERRADAR_STATE=str(Path(tmp) / "state.json"))
        for key in ("PAPERRADAR_DATA", "PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV"):
            env.pop(key, None)
        env["PATH"] = os.defpath
        for arg in ("--version", "check", "--smoke-test"):
            result = subprocess.run(
                [binary, arg],
                cwd=tmp,
                env=env,
                check=True,
                timeout=90,
                stdout=subprocess.PIPE,
            )
            print(arg, result.stdout.strip(), flush=True)
            if (
                arg == "--version"
                and result.stdout.strip() != version("paperradar").encode()
            ):
                raise RuntimeError("Incorrect packaged version")
            if arg == "check" and not result.stdout.startswith(b"OK"):
                raise RuntimeError("Bundled data check failed")


def archive():
    if system == "windows":
        with zipfile.ZipFile(
            binary.with_suffix(".zip"), "w", zipfile.ZIP_DEFLATED
        ) as out:
            out.write(binary, binary.name)
            out.write(root / "LICENSE", "LICENSE")
    else:
        with tarfile.open(binary.with_suffix(".tar.gz"), "w:gz") as out:
            out.add(binary, arcname=binary.name)
            out.add(root / "LICENSE", arcname="LICENSE")


if __name__ == "__main__":
    build()
    verify()
    archive()
