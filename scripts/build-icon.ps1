# Windows ICO compilation for the transparent 1254px app.png master.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$assets = Join-Path (Split-Path -Parent $PSScriptRoot) 'assets'
$master = [Drawing.Bitmap]::new((Join-Path $assets 'app.png'))
$sizes = @(16,20,24,32,40,48,64,96,128,256)
$frames = [Collections.Generic.List[byte[]]]::new()
try {
    if ($master.Width -ne 1254 -or $master.Height -ne 1254) { throw 'Check the master icon dimensions.' }
    # Fit the two shapes within a square safe area for Windows shell overlays.
    $bounds = [Drawing.Rectangle]::new(187,267,880,880)
    foreach ($size in $sizes) {
        $frame = [Drawing.Bitmap]::new($size,$size,[Drawing.Imaging.PixelFormat]::Format32bppArgb)
        $g = [Drawing.Graphics]::FromImage($frame)
        $buffer = [IO.MemoryStream]::new()
        try {
            $g.InterpolationMode = [Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
            $g.PixelOffsetMode = [Drawing.Drawing2D.PixelOffsetMode]::HighQuality
            $g.DrawImage($master,[Drawing.Rectangle]::new(0,0,$size,$size),$bounds,[Drawing.GraphicsUnit]::Pixel)
            $frame.Save($buffer,[Drawing.Imaging.ImageFormat]::Png)
            $frames.Add($buffer.ToArray())
        } finally { $g.Dispose(); $frame.Dispose(); $buffer.Dispose() }
    }
} finally { $master.Dispose() }
$writer = [IO.BinaryWriter]::new([IO.File]::Create((Join-Path $assets 'app.ico')))
try {
    $writer.Write([uint16]0)
    $writer.Write([uint16]1)
    $writer.Write([uint16]$sizes.Count)
    $offset = 6 + 16*$sizes.Count
    for ($i=0; $i -lt $sizes.Count; $i++) {
        $writer.Write([byte]($sizes[$i] % 256))
        $writer.Write([byte]($sizes[$i] % 256))
        $writer.Write([uint16]0)
        $writer.Write([uint16]1)
        $writer.Write([uint16]32)
        $writer.Write([int]$frames[$i].Length)
        $writer.Write([int]$offset)
        $offset += $frames[$i].Length
    }
    foreach ($png in $frames) { $writer.Write($png) }
} finally { $writer.Dispose() }
