from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

APP_NAME = "拾光视频下载器"
VERSION = "1.1.0"
ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
DATA = Path(os.environ.get("VIDEODESK_DATA", str(Path(os.environ.get("LOCALAPPDATA", Path.home())) / "VideoDesk")))


def bili_video_url(url: str) -> str | None:
    """Limit the direct route to ordinary mainland Bilibili videos and short links."""
    try:
        u = urlsplit(url)
        if u.scheme not in ("http", "https") or u.username is not None or u.password is not None or u.port is not None:
            return None
    except ValueError:
        return None
    if u.hostname in ("b23.tv", "bili2233.cn") and re.fullmatch(r"/[A-Za-z0-9_-]+/?", u.path):
        return url
    if u.hostname not in ("bilibili.com", "www.bilibili.com", "m.bilibili.com"):
        return None
    match = re.fullmatch(r"/video/(BV[A-Za-z0-9]{10}|av[0-9]+)/?", u.path, re.I)
    if not match:
        return None
    # Remove analytics only. Preserve the selected part and all other query values.
    query = "&".join(part for part in u.query.split("&")
                     if part.partition("=")[0].lower() not in {"spm_id_from", "vd_source", "spm_id"})
    return urlunsplit(("https", "www.bilibili.com", f"/video/{match[1]}/", query, ""))


def route_args(direct: bool) -> list[str]:
    return ["--proxy", "", "--force-ipv4"] if direct else []


def route_failure(log: str) -> bool:
    return any(word in log.lower() for word in (
        "http error 412", "http error 567", "connection refused", "connection reset",
        "network is unreachable", "getaddrinfo failed", "name resolution", "timed out", "超时",
        "failed to establish a new connection", "winerror 10051", "winerror 10060"))


def links(text: str) -> list[str]:
    result = []
    from app.sites import youtube_video
    pattern = (r'(?:https?://|(?:^|(?<=\s))(?=(?:(?:www\.|m\.|music\.)?youtube\.com|youtu\.be)/))'
               r'[^\s<>"“”「」]+')
    for value in re.findall(pattern, text, re.I):
        value = re.split(r'[，。；、！]', value)[0].rstrip(".,;!?:)）】]}")
        if not value.lower().startswith(("https://", "http://")):
            value = youtube_video("https://" + value)
            if not value:
                continue
        try:
            u = urlsplit(value)
            if u.scheme not in ("http", "https") or not u.hostname or u.username or u.password:
                continue
            if value not in result:
                result.append(value)
        except ValueError:
            pass
    return result


def safe_name(value: str, limit: int = 70) -> str:
    value = unicodedata.normalize("NFC", value)
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", value).strip(" .")[:limit].rstrip(" .")
    if not value:
        value = "未命名视频"
    if value.split(".")[0].upper() in {"CON", "PRN", "AUX", "NUL", *(f"{p}{i}" for p in ("COM", "LPT") for i in range(1, 10))}:
        value = "_" + value
    return value


def redact(text: str) -> str:
    # Entire URLs (including signed paths and query strings) and credential headers are omitted.
    text = re.sub(r'https?://[^\s<>"\']+', "[链接已隐藏]", str(text), flags=re.I)
    text = re.sub(r'(?im)^.*(?:cookie|authorization|token|password|signature)\s*[:=].*$', "[敏感字段已隐藏]", text)
    text = re.sub(r'\x1b\[[0-9;]*m', "", text)
    return text[-16000:]


def last_error(log: str) -> str:
    # yt-dlp can print "ERROR:" and its message on different lines.
    matches = list(re.finditer(r"(?im)^\s*ERROR:\s*(?=\S)", log))
    error = log[matches[-1].end():].strip() if matches else log.strip()
    # A parallel worker can report an already closed output after another
    # worker exhausts its retries. Keep the failed request as the cause.
    if len(matches) >= 2 and error.lower() == "write to closed file":
        previous = log[matches[-2].end():matches[-1].start()].strip()
        if "[download] Got error:" in previous and "Giving up after" in previous:
            return previous
    return error


def transient_download_error(log: str) -> bool:
    t = last_error(log).lower()
    if any(key in t for key in ("http error", "certificate", "ssl:", "permission denied",
                               "no space left", "premium", "login", "sign in", "drm", "postprocessing")):
        return False
    return any(key in t for key in (
        "winerror 10061", "connection refused", "connection reset", "winerror 10054",
        "winerror 10060", "timed out", "remote end closed", "connection aborted",
        "incompleteread", "bytes read, ", "bytes more expected", "network is unreachable",
        "temporary failure in name resolution", "getaddrinfo failed"))


_MISSING_FRAGMENT = re.compile(r"fragment\s+\d+\s+(?:not found|missing)|skipping fragment|fragment[^\n]*unable to continue", re.I)


def missing_fragment(log: str) -> bool:
    t = last_error(log).lower()
    return bool(_MISSING_FRAGMENT.search(log)) or (
        "[download] got error: http error 404" in t and "giving up after" in t)


def needs_session(message):
    t = last_error(message).lower()
    return any(s in t for s in ("sign in", "login required", "log in", "requires login", "registered users",
                                 "fresh cookies", "cookies (not necessarily", "cookies are required",
                                 "use --cookies", "authentication required", "please login"))


def explain(message: str) -> str:
    t = last_error(message).lower()
    if _MISSING_FRAGMENT.search(t):
        return "媒体分片缺失，已停止保存不完整的文件。请稍后重试。"
    if "[download] got error: http error 404" in t and "giving up after" in t:
        return "下载时找不到媒体分片或文件（HTTP 404），已停止下载。请稍后重试。"
    if "[xiaohongshu]" in t and "no video formats" in t:
        return "小红书未返回视频，请确认是视频笔记，并重新复制带参数的完整分享链接。"
    if "[facebook]" in t and "no video found" in t:
        return "Facebook 未找到视频，请检查原帖是否公开，复制单条视频网址。"
    rules = [
        (("cookie file creation failed",), "无法创建临时 Cookie 文件，请检查临时目录权限。"),
        (("failed to load cookies",), "Cookie 文件无法读取，请重新导出 Netscape 格式的文本文件。"),
        (("youku server reported error -6004", "已限制播放"), "优酷限制了播放，请在官网检查该视频的播放权限。"),
        (("not a single kuaishou video",), "快手分享链接没有指向同一条作品，请复制单个视频的完整网址。"),
        (("kuaishou work unavailable",), "快手提示作品可能已删除或尚未上传，请核对链接。"),
        (("kuaishou restricted video",), "快手作品限制播放或下载，已停止。"),
        (("no public kuaishou video",), "快手页面未提供可识别的视频，请在浏览器确认可播放，复制单个作品的完整网址。"),
        (("http error 412", "http 412"), "网站拒绝了当前请求（HTTP 412）。请检查网络或代理设置，稍后再试。"),
        (("http error 567", "http 567"), "媒体服务器拒绝了当前请求（HTTP 567）。请检查网络或代理设置后重试。"),
        (("no space left", "disk full", "not enough space", "winerror 112"), "磁盘空间不足，请清理磁盘或更换保存目录。"),
        (("permission denied", "access is denied", "winerror 5", "permissionerror"), "目录无写入权限，或文件被占用，请更换目录后重试。"),
        (("unsupported url", "no suitable extractor"), "当前平台或此类链接暂不支持。请尝试单个视频的网页链接。"),
        (("sign in", "login", "log in", "cookies", "fresh cookies", "authentication", "private video", "members-only", "premium"), "网站要求登录、访客验证或访问权限。请先在浏览器确认能播放。"),
        (("drm", "encrypted"), "内容受 DRM 或加密限制，无法下载。"),
        (("http error 404", "not found", "deleted", "removed", "unavailable"), "视频已删除、链接失效或当前不可访问。"),
        (("http error 403", "http error 429", "forbidden", "too many requests", "captcha", "blocked"), "网站拒绝访问、触发风控或限制请求，请稍后再试。"),
        (("winerror 10061", "connection refused"), "服务器拒绝连接，请稍后重试。"),
        (("winerror 10054", "connection reset", "connection aborted", "remote end closed", "incompleteread", "bytes more expected"), "下载连接中断，请检查网络后重试。"),
        (("certificate_verify_failed", "certificate verify failed", "certificate has expired"), "服务器证书校验失败，请检查系统时间和网络设置。"),
        (("getaddrinfo failed", "name resolution"), "无法解析服务器域名，请检查网络或 DNS 设置。"),
        (("timed out", "timeout", "winerror 10060", "超时"), "请求超时，请检查网络后重试。"),
        (("getaddrinfo", "name resolution", "connection", "network", "urlopen", "proxy", "ssl", "certificate"), "当前网络无法访问目标网站，或连接／证书检查失败。"),
        (("ffmpeg", "postprocess", "conversion", "merge"), "音视频合并或转换失败，请查看详细日志并重试。"),
        (("requested format", "does not contain", "no video formats", "no audio"), "此链接没有所选的可用音视频格式，请重新解析或选择其他清晰度。"),
    ]
    for words, result in rules:
        if any(w in t for w in words):
            return result
    # Parallel downloads can end with a second, uninformative worker error.
    # Only fall back to evidence in the current attempt after checking the last error.
    if _MISSING_FRAGMENT.search(message):
        return "媒体分片缺失，已停止保存不完整的文件。请稍后重试。"
    return "操作失败，暂时无法确定原因。请展开详细日志查看。"


# Bilibili's quality identifier describes a tier, even for non-16:9 videos.
BILI_TIERS = {16: "360p", 32: "480p", 64: "720p", 74: "720p60",
              80: "1080p", 112: "1080p+", 116: "1080p60", 120: "4K", 127: "8K"}


@dataclass(frozen=True)
class Quality:
    height: int
    width: int | None
    tier: int | None
    mp4: bool
    fps: int | None = None

    @property
    def name(self):
        if self.tier:
            return BILI_TIERS[self.tier]
        # Keep portrait and widescreen video at native dimensions.
        short, long = sorted((self.width or self.height, self.height))
        if short == 2160 or (long in (3840, 4096) and 1440 <= short <= 2160):
            return "4K"
        if short == 1440 or (long == 2560 and 1080 <= short <= 1440):
            return "2K"
        return f"{short}p"

    @property
    def label(self):
        if self.fps:
            return f"{self.name} · {self.fps}帧"
        return self.name + (" (mp4)" if self.mp4 else "")

    @property
    def detail(self):
        size = f"{self.width} × {self.height}" if self.width else f"高度 {self.height} 像素"
        if self.fps:
            size += f" · 约 {self.fps} 帧/秒"
        return f"实际画面 {size}，包含声音。" if self.mp4 else f"实际画面 {size}，按编码选择封装格式。"


def video_candidate(f: dict) -> bool:
    # Some MP4/HLS extractors report dimensions but omit the codec fields.
    if f.get("vcodec") is not None:
        return f["vcodec"] != "none"
    return f.get("ext") in ("mp4", "webm", "m4v", "mov", "mkv", "flv") and bool(f.get("height"))


def quality_options(info: dict) -> list[Quality]:
    formats = [f for f in info.get("formats") or [] if not f.get("has_drm")]
    audio = [f for f in formats if f.get("vcodec") == "none" and f.get("acodec") not in (None, "none")]
    m4a = any(a.get("ext") == "m4a" for a in audio)
    candidates = []
    rates = {}
    for f in formats:
        height = f.get("height")
        if not isinstance(height, int) or height <= 0 or not video_candidate(f):
            continue
        separate = f.get("acodec") == "none"
        if separate and not audio:
            continue
        qn = f.get("quality") if info.get("extractor") == "BiliBili" else None
        tier = int(qn) if qn in BILI_TIERS else None
        width = f.get("width") if isinstance(f.get("width"), int) else None
        mp4 = f.get("ext") == "mp4" and (m4a if separate else bool(f.get("acodec")))
        fps = f.get("fps")
        rate = int(fps + 0.5) if isinstance(fps, (int, float)) and 1 <= fps <= 1000 else None
        candidates.append((height, width, tier, mp4, rate))
        if rate and not tier:
            rates.setdefault((height, width), set()).add(rate)
    choices = {}
    for height, width, tier, mp4, rate in candidates:
        split = not tier and len(rates.get((height, width), ())) > 1
        if split and not rate:
            continue
        choice = Quality(height, width, tier, mp4, rate if split else None)
        key = (choice.name, choice.fps)
        # Fold duplicate codecs into one choice. Bind its selector to the dimensions shown.
        if key not in choices or (height, width or 0, mp4) > (
                choices[key].height, choices[key].width or 0, choices[key].mp4):
            choices[key] = choice
    return sorted(choices.values(), key=lambda c: (
        min(c.width or c.height, c.height), c.tier or 0, (c.width or 0) * c.height, c.fps or 0), reverse=True)


def video_selector(choice: Quality | None = None) -> str:
    if choice is None:
        return "bv+ba/b[vcodec!=?none][acodec!=?none]"
    match = f"[height={choice.height}]"
    if choice.width:
        match += f"[width={choice.width}]"
    if choice.fps:
        match += f"[fps>={choice.fps - 0.5}][fps<{choice.fps + 0.5}]"
    if choice.tier:
        match += f"[quality={choice.tier}]"
    if choice.mp4:
        return f"bv{match}[ext=mp4]+ba[ext=m4a]/b{match}[ext=mp4]"
    return f"bv{match}+ba/b{match}"


RESERVE = 64 * 1024 * 1024
VIDEO_SORT = "res,vcodec:h264,acodec:aac"


def display_bytes(value: int | None) -> str:
    if value is None:
        return "暂时未知"
    for factor, unit in ((1 << 40, "TB"), (1 << 30, "GB"), (1 << 20, "MB"), (1024, "KB")):
        if value >= factor:
            return f"{value / factor:.1f} {unit}"
    return f"{value} B"


def estimate_sizes(info: dict, mode: str, choice: Quality | None):
    """Use the order returned by yt-dlp and mirror the download selectors.

    Estimates are informational. Never use approximate byte counts to reject a task.
    """
    formats = [f for f in info.get("formats") or [] if not f.get("has_drm")]
    audio = [f for f in formats if f.get("vcodec") == "none" and f.get("acodec") not in (None, "none")]
    video = [f for f in formats if video_candidate(f)]

    def size(f):
        for key in ("filesize", "filesize_approx"):
            n = f.get(key)
            if isinstance(n, (int, float)) and 0 < n < 2**63:
                return int(n)
        return None

    if mode != "video":
        tracks = audio or [f for f in video if f.get("acodec") not in (None, "none")]
        if not tracks:
            return None, None
        track = tracks[-1]
        if mode == "mp3" and track.get("acodec") != "mp3":
            # VBR output size depends on the encoded signal.
            return None, None
        if audio:
            n = size(track)
            return (n, n + RESERVE) if n else (None, None)
        abr, duration = track.get("abr"), info.get("duration")
        if not all(isinstance(v, (int, float)) and 0 < v < 1e9 for v in (abr, duration)):
            return None, None
        n = int(abr * 125 * duration)
        return n, size(track) + n + RESERVE if size(track) else None

    if choice:
        video = [f for f in video if f.get("height") == choice.height
                 and (not choice.width or f.get("width") == choice.width)
                 and (not choice.fps or choice.fps - 0.5 <= (f.get("fps") or 0) < choice.fps + 0.5)
                 and (not choice.tier or f.get("quality") == choice.tier)]
        if choice.mp4:
            video = [f for f in video if f.get("ext") == "mp4"]
            audio = [f for f in audio if f.get("ext") == "m4a"]
    separate = [f for f in video if f.get("acodec") == "none"]
    if separate and audio:
        v, a = size(separate[-1]), size(audio[-1])
        if v and a:
            return v + a, 2 * (v + a) + RESERVE
        return None, None
    combined = [f for f in video if f.get("acodec") != "none"]
    if combined and (n := size(combined[-1])):
        remux = combined[-1].get("ext") in ("mov", "flv", "webm", "ogg")
        return n, n * (2 if remux else 1) + RESERVE
    return None, None


def workspace_bytes(info: dict, mode: str, choice: Quality | None) -> int:
    """Estimate from exact byte counts only. Leave headroom for the output during merging."""
    reserve = RESERVE
    formats = [f for f in info.get("formats") or [] if not f.get("has_drm")]
    audio = [f for f in formats if f.get("vcodec") == "none" and f.get("acodec") not in ("none", None)]
    videos = [f for f in formats if video_candidate(f)]
    if choice:
        videos = [f for f in videos if f.get("height") == choice.height
                  and (not choice.width or f.get("width") == choice.width)
                  and (not choice.fps or choice.fps - 0.5 <= (f.get("fps") or 0) < choice.fps + 0.5)
                  and (not choice.tier or f.get("quality") == choice.tier)]
        if choice.mp4:
            videos = [f for f in videos if f.get("ext") == "mp4"]
            audio = [f for f in audio if f.get("ext") == "m4a"]
    elif videos and mode == "video":
        best = max(f.get("height") or 0 for f in videos)
        videos = [f for f in videos if (f.get("height") or 0) == best]

    def known_size(candidates):
        # If the engine can choose between codecs, avoid blocking on the largest one.
        sizes = [f.get("filesize") for f in candidates]
        return min(sizes) if sizes and all(isinstance(n, int) and n > 0 for n in sizes) else 0

    if mode != "video" and audio:
        return reserve + known_size(audio) * (2 if mode == "mp3" else 1)
    if videos and audio and all(f.get("acodec") == "none" for f in videos):
        return reserve + 2 * (known_size(videos) + known_size(audio))
    return reserve + known_size(videos) * (1 if mode == "video" else 2)


def summarize(info: dict) -> dict:
    if info.get("_type") in ("playlist", "multi_video") or "entries" in info:
        raise ValueError("这是播放列表、合集或多视频页面。请粘贴其中一个视频的独立链接。")
    if info.get("is_live"):
        raise ValueError("第一版暂不下载正在进行的直播，请使用已发布的视频。")
    if not info.get("formats") and not info.get("url"):
        raise ValueError("没有获取到可下载的视频格式。")
    if info.get("formats") and all(f.get("acodec") == "none" for f in info["formats"]):
        raise ValueError("来源只返回了无声画面，缺少音轨，无法保存完整视频或音频。")
    result = {k: info.get(k) for k in ("id", "title", "uploader", "creator", "duration", "extractor", "webpage_url", "thumbnail")}
    result["formats"] = [{k: v for k, v in f.items() if k not in ("cookies", "http_headers", "url", "fragments")}
                         for f in info.get("formats") or []]
    return result


def read_json(path: Path, default):
    try:
        return json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return default


def atomic_json(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".new")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2), "utf-8")
    os.replace(temp, path)


def bundled(name: str) -> Path:
    if name == "yt-dlp.exe" and (DATA / "engine" / name).is_file():
        return DATA / "engine" / name
    return ROOT / "bin" / name


def dependencies() -> list[str]:
    return [name for name in ("yt-dlp.exe", "ffmpeg.exe", "ffprobe.exe", "deno.exe") if not bundled(name).is_file()]


def site_args(url):
    from app.sites import site_for
    return ["--plugin-dirs", str(ROOT / "extractors")] if site_for(url) == "快手" else []


def engine_args() -> list[str]:
    return ["--ignore-config", "--no-plugin-dirs", "--no-playlist", "--playlist-items", "1", "--encoding", "utf-8",
            "--socket-timeout", "15", "--retries", "2", "--fragment-retries", "2",
            "--ffmpeg-location", str(bundled("ffmpeg.exe").parent),
            "--js-runtimes", f"deno:{bundled('deno.exe')}", "--no-colors"]


def publish_file(source: Path, directory: Path, title: str) -> Path:
    """Reserve names exclusively; never overwrite an existing user file."""
    base = safe_name(title)
    for n in range(10000):
        target = directory / f"{base}{f' ({n})' if n else ''}{source.suffix.lower()}"
        try:
            fd = os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            continue
        os.close(fd)
        try:
            os.replace(source, target)
            return target
        except BaseException:
            target.unlink(missing_ok=True)
            raise
    raise OSError("同名文件过多，请更改目录。")


def check_streams(info: dict, mode: str):
    streams = info.get("streams", [])
    video = any(s.get("codec_type") == "video" and not s.get("disposition", {}).get("attached_pic") for s in streams)
    audio = any(s.get("codec_type") == "audio" for s in streams)
    if not audio or (mode == "video" and not video) or (mode != "video" and video):
        raise ValueError("最终文件的音视频轨道不符合要求，未标记完成。")
    if mode == "mp3" and not any(s.get("codec_name") == "mp3" for s in streams):
        raise ValueError("MP3 转换结果校验失败。")


def task_key(url: str, mode: str, height, directory: str) -> str:
    return hashlib.sha256(f"{url}\0{mode}\0{height}\0{directory}".encode()).hexdigest()
