param(
    [int]$X,
    [int]$Y,
    [int]$W,
    [int]$H
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

Add-Type -AssemblyName System.Drawing
Add-Type -AssemblyName System.Runtime.WindowsRuntime
Add-Type @"
using System.Runtime.InteropServices;
public class DpiHelper {
    [DllImport("user32.dll")]
    public static extern bool SetProcessDPIAware();
}
"@
[DpiHelper]::SetProcessDPIAware() | Out-Null

[Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType=WindowsRuntime] | Out-Null
[Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime] | Out-Null

$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and
    $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
})[0]

function Await($op, $type) {
    $t = $asTaskGeneric.MakeGenericMethod($type).Invoke($null, @($op))
    $t.Wait()
    return $t.Result
}

if ($W -lt 20 -or $H -lt 10) { exit 0 }

$raw = New-Object System.Drawing.Bitmap($W, $H)
$gRaw = [System.Drawing.Graphics]::FromImage($raw)
$gRaw.CopyFromScreen($X, $Y, 0, 0, (New-Object System.Drawing.Size($W, $H)))
$gRaw.Dispose()

# Upscale 3x so small timer digits (e.g. 1:04, 0:44, 7:14) are crisp for OCR
$scaled = New-Object System.Drawing.Bitmap(($W * 3), ($H * 3))
$gScaled = [System.Drawing.Graphics]::FromImage($scaled)
$gScaled.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
$gScaled.DrawImage($raw, 0, 0, ($W * 3), ($H * 3))
$gScaled.Dispose()
$raw.Dispose()

$ms = New-Object System.IO.MemoryStream
$scaled.Save($ms, [System.Drawing.Imaging.ImageFormat]::Png)
$scaled.Dispose()
$ms.Position = 0

$ras = [System.IO.WindowsRuntimeStreamExtensions]::AsRandomAccessStream($ms)
$dec = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($ras)) ([Windows.Graphics.Imaging.BitmapDecoder])
$bmp = Await ($dec.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
$eng = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if ($eng) {
    $res = Await ($eng.RecognizeAsync($bmp)) ([Windows.Media.Ocr.OcrResult])
    Write-Output $res.Text
}
$ms.Dispose()
