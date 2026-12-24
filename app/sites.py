"""Site links and optional, explicitly selected Netscape cookies."""
from __future__ import annotations

import re
import time
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

SITES = {
    "抖音": ("douyin.com", "iesdouyin.com"),
    "TikTok": ("tiktok.com",),
    "哔哩哔哩": ("bilibili.com", "b23.tv"),
    "Instagram": ("instagram.com",),
    "小红书": ("xiaohongshu.com", "xhslink.com", "rednote.com"),
    "YouTube": ("youtube.com", "youtu.be"),
    "快手": ("kuaishou.com", "gifshow.com"),
    "西瓜视频": ("ixigua.com",),
    "优酷": ("youku.com",),
    "Facebook": ("facebook.com", "fb.watch"),
    "Vimeo": ("vimeo.com",),
}


def matches(host, roots):
    return bool(re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)*", host)) and any(
        host == root or host.endswith("." + root) for root in roots)


def site_for(url):
    try:
        u = urlsplit(url)
        if u.scheme != "https" or u.username is not None or u.port is not None or "\\" in u.netloc:
            return None
        return next((name for name, roots in SITES.items() if matches(u.hostname or "", roots)), None)
    except ValueError:
        return None


def douyin_post(url):
    return bool(re.fullmatch(r"https://www\.douyin\.com/video/[0-9]{10,22}", url or ""))


def douyin_link(url):
    return douyin_post(url) or bool(re.fullmatch(
        r"https://v\.douyin\.com/[A-Za-z0-9_-]{3,80}/?(?:\?[^\s#]*)?", url or ""))


def kuaishou_post(url):
    match = re.fullmatch(
        r"https://(?:(?:www|c|m)\.)?kuaishou\.com/(?:short-video|fw/photo)/([A-Za-z0-9_-]{3,80})/?(?:[?#][^\s]*)?",
        url or "")
    return match[1] if match else None


def kuaishou_link(url):
    return bool(kuaishou_post(url) or re.fullmatch(
        r"https://v\.kuaishou\.com/[A-Za-z0-9_-]{3,80}/?(?:[?#][^\s]*)?", url or ""))


def youtube_video(url):
    """Return only the single-video URL. Ignore playlists, time and sharing tags."""
    if site_for(url) != "YouTube":
        return None
    u = urlsplit(url)
    host = u.hostname
    if host == "youtu.be":
        video = u.path.removeprefix("/").removesuffix("/")
    elif host in ("youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"):
        if u.path in ("/watch", "/watch/"):
            ids = parse_qs(u.query, keep_blank_values=True).get("v", [])
            video = ids[0] if len(ids) == 1 else ""
        else:
            match = re.fullmatch(r"/(?:shorts|embed|live)/([A-Za-z0-9_-]{11})/?", u.path)
            video = match[1] if match else ""
    else:
        return None
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", video):
        return "https://www.youtube.com/watch?v=" + video


def normalize(url):
    if url.startswith("http://"):
        secure = "https://" + url[7:]
        if site_for(secure) == "抖音" or youtube_video(secure):
            url = secure
    site = site_for(url)
    if not site:
        return url
    u = urlsplit(url)
    host, path = u.hostname, u.path
    if site == "西瓜视频" and re.fullmatch(r"/(?:video/)?[0-9]+", path):
        # Some Ixigua extractors consume the last digit when there is no suffix.
        return u._replace(path=path + "/").geturl()
    if site == "抖音":
        video = re.fullmatch(r"/(?:share/)?video/([0-9]{10,22})/?", path)
        query = parse_qs(u.query)
        for vid in ([video[1]] if video else []) + [
                query.get(key, [""])[0] for key in ("modal_id", "aweme_id", "item_id", "vid")]:
            if re.fullmatch(r"[0-9]{10,22}", vid):
                return "https://www.douyin.com/video/" + vid
    if site == "小红书":
        note = re.fullmatch(r"/(?:explore|discovery/item|user/profile/[^/]+)/([a-f0-9]{24})/?", path)
        if note:
            return u._replace(netloc="www.xiaohongshu.com", path="/explore/" + note[1]).geturl()
    if site == "优酷" and host == "m.youku.com":
        video = re.fullmatch(r"/video/id_([A-Za-z0-9=_-]+)(?:\.html)?/?", path)
        if video:
            return u._replace(netloc="v.youku.com", path="/v_show/id_" + video[1] + ".html").geturl()
    if site == "Facebook" and host in ("m.facebook.com", "web.facebook.com"):
        return u._replace(netloc="www.facebook.com").geturl()
    if site == "YouTube":
        return youtube_video(url) or url
    return url


class CookieError(ValueError):
    """Safe to show to the user. Never include raw file content."""


def read_cookies(path: Path, site: str) -> bytes:
    limit = 2 * 1024 * 1024
    if str(path).startswith("\\\\") or path.suffix.lower() != ".txt" or not path.is_file():
        raise CookieError("请选择本机的 .txt 文件。")
    with path.open("rb") as f:
        raw = f.read(limit + 1)
    return filter_cookies(raw, site)


def filter_cookies(raw: bytes, site: str) -> bytes:
    if len(raw) > 2 * 1024 * 1024:
        raise CookieError("文件超过 2 MB，请只导出当前网站的 Cookie。")
    lines = raw.decode("utf-8-sig").splitlines()
    if not lines or lines[0].strip() not in ("# Netscape HTTP Cookie File", "# HTTP Cookie File"):
        raise CookieError("文件格式不对。请导出 Netscape 格式的 cookies.txt，不能使用 JSON 或网页文本。")
    expired = False
    result = []
    now = time.time()
    for line in lines[1:]:
        prefix = "#HttpOnly_" if line.startswith("#HttpOnly_") else ""
        line = line.removeprefix("#HttpOnly_")
        if not line or line.startswith("#"):
            continue
        domain, sub, scope, secure, expiry, name, value = line.split("\t")
        domain = domain.lower()
        if not matches(domain.removeprefix("."), SITES[site]):
            continue
        if sub not in ("TRUE", "FALSE") or secure not in ("TRUE", "FALSE") or not scope.startswith("/"):
            raise ValueError
        if not re.fullmatch(r"[0-9]{0,12}", expiry) or not re.fullmatch(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+", name):
            raise ValueError
        if re.search(r"[\x00-\x1f\x7f;]", value + scope):
            raise ValueError
        if int(expiry or 0) and int(expiry) <= now:
            expired = True
            continue
        # Never widen a host-only cookie or allow transmission over HTTP.
        if sub == "TRUE" and not domain.startswith("."):
            raise ValueError
        if sub == "FALSE":
            domain = domain.removeprefix(".")
        result.append("\t".join((prefix + domain, sub, scope, "TRUE", expiry or "0", name, value)))
    if not result:
        if expired:
            raise CookieError(f"{site}的 Cookie 已过期。请在浏览器确认能播放后重新导出。")
        raise CookieError(f"文件中没有{site}的 Cookie，请核对网站后重新选择。")
    return ("# Netscape HTTP Cookie File\n" + "\n".join(result) + "\n").encode("utf-8")
