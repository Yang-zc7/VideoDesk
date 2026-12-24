"""Fetch verified Windows dependencies. No account, token, or third party parsing service."""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BIN = ROOT / "bin"
LICENSES = ROOT / "licenses"
CACHE = ROOT / ".dependency-cache"


def fetch(url: str, path: Path):
    """curl uses Windows certificate/proxy support and is built into supported Windows releases."""
    path.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(["curl.exe", "--fail", "--location", "--connect-timeout", "20",
        "--max-time", "600", "--output", str(path), "--write-out", "%{url_effective}", url],
        stdout=subprocess.PIPE, text=True, check=True)
    return result.stdout.strip()


def text_url(url, name):
    p = CACHE / name
    if (name.endswith("-license") or name.endswith("sha256") or name.endswith("-SHA2-256SUMS")) and p.is_file() and p.stat().st_size > 30:
        return p.read_text("utf-8"), url
    effective = fetch(url, p)
    return p.read_text("utf-8"), effective


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        while block := f.read(1024 * 1024):
            h.update(block)
    return h.hexdigest()


def download(url, name, expected):
    path = CACHE / name
    if path.is_file() and sha256(path) == expected:
        print(f"校验通过，复用 {name}", flush=True)
        return path
    for attempt in range(2):
        fetch(url, path)
        if sha256(path) == expected:
            return path
        path.unlink(missing_ok=True)
    raise ValueError(f"{name} 的 SHA-256 校验失败；未安装文件。")


def main():
    BIN.mkdir(exist_ok=True)
    LICENSES.mkdir(exist_ok=True)
    CACHE.mkdir(exist_ok=True)
    manifest = []
    # Reproducible builds are pinned.
    version = "2026.12.12"
    sums_url = f"https://github.com/yt-dlp/yt-dlp/releases/download/{version}/SHA2-256SUMS"
    checksums, _ = text_url(sums_url, f"yt-{version}-SHA2-256SUMS")
    checksum = re.search(r"(?m)^([a-fA-F0-9]{64})\s+\*?yt-dlp\.exe\s*$", checksums)[1].lower()
    if checksum != "4ecf269cf8d492df9a1e5c8b52658a2b531bb18cb7739045229707fa3d8c76b6":
        raise ValueError("yt-dlp 发布校验值与固定版本不符。")
    url = f"https://github.com/yt-dlp/yt-dlp/releases/download/{version}/yt-dlp.exe"
    file = download(url, "yt-dlp.exe", checksum)
    shutil.copy2(file, BIN / file.name)
    license_text, _ = text_url(f"https://raw.githubusercontent.com/yt-dlp/yt-dlp/{version}/LICENSE", f"yt-{version}-license")
    (LICENSES / "yt-dlp-Unlicense.txt").write_text(license_text, "utf-8")
    manifest.append({"name": "yt-dlp", "version": version, "source": url, "sha256": checksum, "checksum_source": sums_url,
        "license": "Unlicense (project); Windows executable includes additional third-party components; see licenses/yt-dlp-THIRD_PARTY_LICENSES.txt"})
    extra, _ = text_url(f"https://raw.githubusercontent.com/yt-dlp/yt-dlp/{version}/THIRD_PARTY_LICENSES.txt", f"yt-{version}-thirdparty-license")
    (LICENSES / "yt-dlp-THIRD_PARTY_LICENSES.txt").write_text(extra, "utf-8")
    deno_name = "deno-x86_64-pc-windows-msvc.zip"
    deno_version = "v2.9.9"
    checksum_url = f"https://github.com/denoland/deno/releases/download/{deno_version}/{deno_name}.sha256sum"
    checksum_text, _ = text_url(checksum_url, "deno-sha256")
    checksum = re.search(r"[a-fA-F0-9]{64}", checksum_text)[0].lower()
    url = f"https://github.com/denoland/deno/releases/download/{deno_version}/{deno_name}"
    file = download(url, deno_name, checksum)
    with zipfile.ZipFile(file) as z:
        (BIN / "deno.exe").write_bytes(z.read("deno.exe"))
    license_text, _ = text_url(f"https://raw.githubusercontent.com/denoland/deno/{deno_version}/LICENSE.md", "deno-license")
    (LICENSES / "Deno-MIT.txt").write_text(license_text, "utf-8")
    manifest.append({"name": "Deno", "version": deno_version, "source": url, "sha256": checksum, "checksum_source": checksum_url, "license": "MIT; bundled third party notices"})
    checksum_url = "https://www.gyan.dev/ffmpeg/builds/packages/ffmpeg-9.0.2-essentials_build.zip.sha256"
    checksum_text, _ = text_url(checksum_url, "ffmpeg-sha256")
    url = "https://github.com/GyanD/codexffmpeg/releases/download/9.0.2/ffmpeg-9.0.2-essentials_build.zip"
    checksum = re.search(r"[a-fA-F0-9]{64}", checksum_text)[0].lower()
    file = download(url, "ffmpeg-release-essentials.zip", checksum)
    with zipfile.ZipFile(file) as z:
        for name in ("ffmpeg.exe", "ffprobe.exe"):
            entry = next(n for n in z.namelist() if n.endswith("/bin/" + name))
            with z.open(entry) as src, (BIN / name).open("wb") as dst:
                shutil.copyfileobj(src, dst)
        for entry in z.namelist():
            if any(t in entry.lower() for t in ("license", "readme")) and not entry.endswith("/"):
                (LICENSES / ("FFmpeg-" + Path(entry).name)).write_bytes(z.read(entry))
    ff_version = subprocess.check_output([str(BIN / "ffmpeg.exe"), "-version"], creationflags=subprocess.CREATE_NO_WINDOW).decode().splitlines()[0]
    manifest.append({"name": "FFmpeg / FFprobe", "version": ff_version, "source": url, "sha256": checksum, "checksum_source": checksum_url,
        "license": "GPL-3.0-or-later, Gyan essentials build; corresponding source and build configuration in source notes"})
    for name in ("yt-dlp.exe", "deno.exe", "ffmpeg.exe", "ffprobe.exe"):
        flag = "--version" if name in ("yt-dlp.exe", "deno.exe") else "-version"
        value = subprocess.check_output([str(BIN / name), flag], timeout=30, creationflags=subprocess.CREATE_NO_WINDOW).decode("utf-8", "replace").splitlines()[0]
        print(f"验证成功：{value}", flush=True)
    (ROOT / "dependencies.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), "utf-8")
    print("依赖已准备并通过官方发布校验值验证。", flush=True)


if __name__ == "__main__":
    main()
