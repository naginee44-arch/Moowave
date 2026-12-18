param(
    [int]$X = 0,
    [int]$Y = 0,
    [int]$W = 0,
    [int]$H = 0,
    [switch]$Invert,
    [switch]$Server
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
[Console]::InputEncoding = [System.Text.Encoding]::UTF8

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

$script:eng = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()

function Invoke-OcrRect([int]$rx, [int]$ry, [int]$rw, [int]$rh, [bool]$inv) {
    if ($rw -lt 20 -or $rh -lt 10 -or -not $script:eng) { return "" }
    $raw = New-Object System.Drawing.Bitmap($rw, $rh)
    $gRaw = [System.Drawing.Graphics]::FromImage($raw)
    $gRaw.CopyFromScreen($rx, $ry, 0, 0, (New-Object System.Drawing.Size($rw, $rh)))
    $gRaw.Dispose()

    $pad = if ($inv) { 24 } else { 0 }
    $sw = $rw * 3
    $sh = $rh * 3
    $scaled = New-Object System.Drawing.Bitmap(($sw + $pad * 2), ($sh + $pad * 2))
    $gScaled = [System.Drawing.Graphics]::FromImage($scaled)
    if ($inv) {
        $gScaled.Clear([System.Drawing.Color]::White)
    }
    $gScaled.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
    if ($inv) {
        $cm = New-Object System.Drawing.Imaging.ColorMatrix
        $cm.Matrix00 = -1; $cm.Matrix11 = -1; $cm.Matrix22 = -1
        $cm.Matrix40 = 1;  $cm.Matrix41 = 1;  $cm.Matrix42 = 1
        $ia = New-Object System.Drawing.Imaging.ImageAttributes
        $ia.SetColorMatrix($cm)
        $destRect = New-Object System.Drawing.Rectangle($pad, $pad, $sw, $sh)
        $gScaled.DrawImage($raw, $destRect, 0, 0, $rw, $rh, [System.Drawing.GraphicsUnit]::Pixel, $ia)
        $ia.Dispose()
    } else {
        $gScaled.DrawImage($raw, 0, 0, $sw, $sh)
    }
    $gScaled.Dispose()
    $raw.Dispose()

    $ms = New-Object System.IO.MemoryStream
    $scaled.Save($ms, [System.Drawing.Imaging.ImageFormat]::Png)
    $scaled.Dispose()
    $ms.Position = 0

    $ras = [System.IO.WindowsRuntimeStreamExtensions]::AsRandomAccessStream($ms)
    $dec = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($ras)) ([Windows.Graphics.Imaging.BitmapDecoder])
    $bmp = Await ($dec.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
    $res = Await ($script:eng.RecognizeAsync($bmp)) ([Windows.Media.Ocr.OcrResult])
    $ms.Dispose()
    return ($res.Text -replace "`r?`n", " ")
}

if ($Server) {
    [Console]::Out.WriteLine("___OCR_READY___")
    [Console]::Out.Flush()
    while ($true) {
        $line = [Console]::In.ReadLine()
        if ($null -eq $line -or $line -eq "QUIT") { break }
        $parts = $line.Trim().Split(' ')
        if ($parts.Length -ge 4) {
            try {
                $invFlag = ($parts.Length -ge 5 -and $parts[4] -eq '1')
                $txt = Invoke-OcrRect ([int]$parts[0]) ([int]$parts[1]) ([int]$parts[2]) ([int]$parts[3]) $invFlag
                [Console]::Out.WriteLine($txt)
            } catch {
                [Console]::Out.WriteLine("")
            }
        } else {
            [Console]::Out.WriteLine("")
        }
        [Console]::Out.WriteLine("___OCR_DONE___")
        [Console]::Out.Flush()
    }
} else {
    Write-Output (Invoke-OcrRect $X $Y $W $H ([bool]$Invert))
}
