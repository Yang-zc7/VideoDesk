$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (-not (Test-Path -LiteralPath '.venv\Scripts\python.exe')) {
    python -m venv .venv
    if ($LASTEXITCODE) { throw '需要开发者先安装 64 位 Python 3.13。最终用户无需安装 Python。' }
}
& .\.venv\Scripts\python.exe -m pip install --index-url https://pypi.org/simple -r requirements.txt
if ($LASTEXITCODE) { throw 'Python 依赖安装失败，请检查网络后重试。' }
$requiredTools = @('yt-dlp.exe', 'ffmpeg.exe', 'ffprobe.exe', 'deno.exe')
$missingTools = @($requiredTools | Where-Object { -not (Test-Path -LiteralPath (Join-Path 'bin' $_) -PathType Leaf) })
if (-not (Test-Path -LiteralPath 'dependencies.json' -PathType Leaf) -or $missingTools.Count -gt 0) {
    & .\.venv\Scripts\python.exe scripts\prepare.py
    if ($LASTEXITCODE) { throw '下载依赖失败，请检查网络后重新运行本脚本。' }
}
& .\.venv\Scripts\python.exe run.py
