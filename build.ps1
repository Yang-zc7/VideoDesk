param([switch]$SkipPrepare)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (-not (Test-Path -LiteralPath '.venv\Scripts\python.exe')) {
    python -m venv .venv
    if ($LASTEXITCODE) { throw '请先安装 64 位 Python 3.13。' }
}
& .\.venv\Scripts\python.exe -m pip install --index-url https://pypi.org/simple -r requirements.txt
if ($LASTEXITCODE) { throw '依赖安装失败。' }
if (-not $SkipPrepare) {
    & .\.venv\Scripts\python.exe scripts\prepare.py
    if ($LASTEXITCODE) { throw '音视频依赖准备失败，未开始打包。' }
}
& .\.venv\Scripts\python.exe -m pytest -q
if ($LASTEXITCODE) { throw '测试失败，未开始打包。' }
& .\.venv\Scripts\python.exe -m PyInstaller --noconfirm VideoDesk.spec
if ($LASTEXITCODE) { throw '打包失败。' }
Write-Host '构建完成：dist\VideoDesk\VideoDesk.exe。分发时保留整个 VideoDesk 文件夹。'
