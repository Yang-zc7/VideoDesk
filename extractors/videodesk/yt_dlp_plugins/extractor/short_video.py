"""Public video metadata from Kuaishou's single-work share page."""
import json
import re
from urllib.parse import parse_qs, urlsplit
from urllib.request import HTTPRedirectHandler, build_opener

from yt_dlp.extractor.common import InfoExtractor
from yt_dlp.utils import ExtractorError, int_or_none


class _ShareRedirect(HTTPRedirectHandler):
    max_redirections = 4

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urlsplit(newurl)
        if target.scheme != 'https' or not re.fullmatch(
                r'(?:[a-z0-9-]+\.)*(?:kuaishou\.com|m\.chenzhongtech\.com)', target.netloc):
            raise ExtractorError('Not a single Kuaishou video', expected=True)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _media(url, suffix):
    return (isinstance(url, str) and len(url) < 8192
            and re.fullmatch(r'https://(?:[a-zA-Z0-9-]+\.)+(?:kwaicdn|kwimgs|yximgs|kuaishou|gifshow)\.com/[^\s"\\#\x00-\x1f]+', url)
            and urlsplit(url).path.lower().endswith(suffix))


def _photo(page, video_id):
    match = re.search(r'\bwindow\.INIT_STATE\s*=\s*', page)
    if not match:
        return None
    try:
        state, _ = json.JSONDecoder().raw_decode(page, match.end())
    except (ValueError, RecursionError):
        return None
    if not isinstance(state, dict):
        return None
    # Bucket names vary. Require the public share ID, never a recommended item.
    for entry in state.values():
        if isinstance(entry, dict) and entry.get('result') == 223:
            raise ExtractorError('Kuaishou work unavailable', expected=True)
        if not isinstance(entry, dict) or entry.get('result') != 1:
            continue
        photo = entry.get('photo')
        if not isinstance(photo, dict):
            continue
        share = photo.get('share_info')
        if isinstance(share, str) and parse_qs(share).get('photoId') == [video_id]:
            return photo


class VideoDeskKuaishouIE(InfoExtractor):
    _VALID_URL = r'https://(?:(?:(?:www|c|m)\.)?kuaishou\.com/(?:short-video|fw/photo)|v\.kuaishou\.com)/(?P<id>[A-Za-z0-9_-]{3,80})/?(?:[?#]|$)'

    def _real_extract(self, url):
        video_id = self._match_id(url)
        short = urlsplit(url).hostname == 'v.kuaishou.com'
        share = url if short else f'https://c.kuaishou.com/fw/photo/{video_id}'
        # Fetch only the public share page, without a browser session or credentials.
        try:
            with build_opener(_ShareRedirect()).open(share, timeout=12) as response:
                target = urlsplit(response.url)
                page = response.read(4 * 1024 * 1024).decode('utf-8', 'replace')
        except OSError as error:
            status = getattr(error, 'code', None)
            reason = f'HTTP Error {status}' if status else 'connection failed'
            if 'timed out' in str(error).lower():
                reason = 'request timed out'
            raise ExtractorError(f'Kuaishou share page: {reason}', expected=True) from None
        path = re.fullmatch(r'/(?:fw/photo|short-video)/([A-Za-z0-9_-]{3,80})/?', target.path)
        if (target.scheme != 'https' or not path or not re.fullmatch(
                r'(?:[a-z0-9-]+\.)*(?:kuaishou\.com|m\.chenzhongtech\.com)', target.netloc)
                or (not short and path[1] != video_id)):
            raise ExtractorError('Not a single Kuaishou video', expected=True)
        video_id = path[1]
        photo = _photo(page, video_id)
        if not photo:
            raise ExtractorError('No public Kuaishou video found', expected=True)
        if (photo.get('photoStatus') not in (0, None) or photo.get('allowDownload') in (False, 0)
                or photo.get('disableDownload') or photo.get('isPrivate') or photo.get('hasDrm')):
            raise ExtractorError('Kuaishou restricted video', expected=True)

        formats = []
        width, height = int_or_none(photo.get('width')), int_or_none(photo.get('height'))
        for i, item in enumerate(photo.get('mainMvUrls') or []):
            src = item.get('url') if isinstance(item, dict) else None
            if isinstance(src, str) and src.startswith('http://'):
                src = 'https://' + src[7:]
            if _media(src, '.mp4'):
                formats.append(dict(url=src, ext='mp4', format_id=f'mp4-{i}',
                                    width=width, height=height, source_preference=-i))

        manifest = photo.get('manifest')
        groups = manifest.get('adaptationSet') if isinstance(manifest, dict) else []
        for group in groups or []:
            if not isinstance(group, dict) or group.get('drm') or group.get('encrypted'):
                continue
            for rep in group.get('representation') or []:
                if (not isinstance(rep, dict) or rep.get('hidden') or rep.get('mute')
                        or rep.get('drm') or rep.get('encrypted') or not _media(rep.get('url'), ('.mp4', '.m3u8'))):
                    continue
                w, h = int_or_none(rep.get('width')), int_or_none(rep.get('height'))
                if not w or not h or any((f['width'], f['height']) == (w, h) for f in formats):
                    continue
                if urlsplit(rep['url']).path.lower().endswith('.mp4'):
                    formats.append(dict(url=rep['url'], ext='mp4', format_id=f'mp4-{w}x{h}',
                                        width=w, height=h, fps=int_or_none(rep.get('frameRate'))))
                    continue
                playlist = self._download_webpage(rep['url'], video_id, fatal=False,
                                                  note='Checking public HLS video')
                if (not playlist or not playlist.startswith('#EXTM3U') or '#EXT-X-ENDLIST' not in playlist
                        or '#EXT-X-KEY' in playlist or '#EXT-X-SESSION-KEY' in playlist):
                    continue
                formats.append(dict(url=rep['url'], ext='mp4', format_id=f'hls-{w}x{h}',
                                    width=w, height=h, protocol='m3u8_native',
                                    fps=int_or_none(rep.get('frameRate')), vcodec=rep.get('videoCodec')))
        if not formats:
            raise ExtractorError('No public Kuaishou video found', expected=True)
        return dict(id=video_id, title=photo.get('caption') or video_id, uploader=photo.get('userName'),
                    duration=int_or_none(photo.get('duration'), scale=1000), formats=formats,
                    http_headers={'Referer': 'https://c.kuaishou.com/'})
