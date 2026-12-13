param([string]$Install = "C:\ReCycle", [string]$Pi, [switch]$Capture, [switch]$Send)
$ErrorActionPreference='Stop'
$dir=Join-Path (Split-Path -Parent $PSScriptRoot) 'build'
if (!(Test-Path "$dir\wnaspi32.dll")) { throw "Run build.ps1 first" }
if (Get-Process -Name ReCycle -ErrorAction SilentlyContinue) { throw "Close ReCycle before launching the diagnostic copy." }
Copy-Item -LiteralPath "$Install\ReCycle.exe" -Destination "$dir\ReCycle.exe"
if ($Send -and (!$Pi -or $Capture)) {throw 'Use -Send with -Pi and without -Capture'}
$oldReview=$env:RECYCLE_REVIEW
$oldCapture=$env:RECYCLE_CAPTURE
$oldPi=$env:RECYCLE_PI
$oldPython=$env:RECYCLE_PYTHON
try {
    $env:RECYCLE_PI=$null
    if ($Pi) {
        if ($Pi -notmatch '^[a-z0-9_][a-z0-9_.-]*@[a-z0-9][a-z0-9.-]*$') {throw "Expected user@host"}
        $env:RECYCLE_PYTHON=uv python find 3.12
        if ($LASTEXITCODE) {throw 'Python 3.12 required'}
        $env:RECYCLE_PI=$Pi
        Write-Host "S1000 receive via $Pi. Keep the sampler idle during Receive."
    } else {Write-Host "Offline simulator"}
    $env:RECYCLE_CAPTURE=$null
    $env:RECYCLE_REVIEW=$null
    if ($Send) {
        $env:RECYCLE_REVIEW='1'
        $env:RECYCLE_CAPTURE='1'
        Write-Host 'Transmit writes to RAM without asking again. Back up RAM and disk, keep the Akai idle and wait for the result in the session folder.'
    }
    if ($Capture) {
        $env:RECYCLE_CAPTURE='1'
        Write-Host 'Transmit captures locally only. No sampler writes.'
    }
    Start-Process -FilePath "$dir\ReCycle.exe" -WorkingDirectory $dir
} finally {
    $env:RECYCLE_REVIEW=$oldReview
    $env:RECYCLE_CAPTURE=$oldCapture
    $env:RECYCLE_PI=$oldPi
    $env:RECYCLE_PYTHON=$oldPython
}
Write-Output "Trace file: $dir\aspi.log"
