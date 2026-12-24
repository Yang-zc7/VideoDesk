# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
root = Path(SPECPATH)
a = Analysis(['run.py'], pathex=[str(root)],
    binaries=[(str(root / 'bin' / name), 'bin') for name in ('yt-dlp.exe','ffmpeg.exe','ffprobe.exe','deno.exe')],
    datas=[(str(root / 'extractors/videodesk/yt_dlp_plugins/extractor/short_video.py'), 'extractors/videodesk/yt_dlp_plugins/extractor'),
           (str(root / 'assets'), 'assets'), (str(root / 'docs'), 'docs'), (str(root / 'licenses'), 'licenses'), (str(root / 'dependencies.json'), '.')],
    hiddenimports=[], hookspath=[], hooksconfig={}, runtime_hooks=[], excludes=['tkinter','pytest'], noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='VideoDesk', version=str(root / 'version_info.txt'), debug=False, bootloader_ignore_signals=False,
    strip=False, upx=False, console=False, disable_windowed_traceback=False, icon=str(root / 'assets' / 'app.ico'))
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name='VideoDesk')
