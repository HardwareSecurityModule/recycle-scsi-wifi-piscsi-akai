param(
  [Parameter(Mandatory=$true)][ValidateSet("Install","Remove","Check","Resolve")][string]$Action,
  [Parameter(Mandatory=$true)][ValidatePattern('\A[a-z_][a-z0-9_-]*@[a-z0-9][a-z0-9.-]*\z')][string]$Pi,
  [ValidateSet("S1000","S2000","S3000XL")][string]$Model="S1000",
  [switch]$Writer
)
$ErrorActionPreference="Stop"
$permission=if($Writer){'write'}else{'read'}
$python="$PSScriptRoot\runtime\python.exe"
if(!(Test-Path $python)){throw 'Run setup from the complete alpha package.'}
& $python -I -B "$PSScriptRoot\admin.py" $Action $Pi $permission $Model
$code=$LASTEXITCODE
if($Action -notin 'Check','Resolve'){[void](Read-Host 'Press Enter to return to the launcher')}
exit $code
