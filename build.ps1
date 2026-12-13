param([string]$Compiler)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$zig = if ($Compiler) { $Compiler } else { ".\.tools\ziglang\zig.exe" }
if (!(Test-Path $zig)) {
    uv pip install --target .tools ziglang==0.13.0
    if ($LASTEXITCODE) { throw "Compiler setup failed" }
}
New-Item -ItemType Directory -Force build | Out-Null
# The original captured audio stays local. Fresh clones get a synthetic test tone.
$fixture = ".\build\SINE.wav"
if (Test-Path $fixture) {
    if ((Get-FileHash $fixture).Hash -ne '7B65092AC9B5D71A6511CEB12FB2E8014BC06EEA53899C8E488CBDF3A7739458') {
        throw "Unexpected SINE.wav. Expected the verified 256-frame S1000 capture."
    }
    $pcm = [IO.File]::ReadAllBytes((Resolve-Path $fixture).Path)[44..555]
    Write-Output "Using verified S1000 SINE capture"
} else {
    $pcm = foreach ($i in 0..255) {
        [BitConverter]::GetBytes([int16](32767 * [Math]::Sin(2 * [Math]::PI * $i / 256)))
    }
}
Set-Content -Encoding ascii -Path build\sine.inc -Value ($pcm -join ',')
$cc = @("cc","-target","x86-windows-gnu","-std=c11","-Wall","-Wextra","-Werror","-O2","-s")
& $zig @cc -shared aspi.c wnaspi32.def -o build\wnaspi32.dll
if ($LASTEXITCODE) { throw "DLL build failed" }
& $zig @cc test.c -o build\test.exe
if ($LASTEXITCODE) { throw "Test build failed" }
& .\build\test.exe
if ($LASTEXITCODE) { throw "ASPI tests failed" }
& $zig @cc probe.c -o build\probe.exe
if ($LASTEXITCODE) { throw "Live probe build failed" }
