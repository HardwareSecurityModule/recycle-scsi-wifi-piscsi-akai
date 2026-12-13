param([Parameter(Mandatory=$true)][string]$Pi)
$ErrorActionPreference='Stop'
Write-Host 'This installer now provisions the restricted recycle account.'
Write-Host 'Existing administrator grants are unchanged.'
if((Read-Host 'Grant reader and RAM creation permissions. Type YES to continue') -cne 'YES'){throw 'Cancelled'}
uv run --no-project --python 3.12 python -I "$PSScriptRoot\..\src\bridge\admin.py" Install $Pi write
if($LASTEXITCODE){throw 'Bridge setup failed.'}
