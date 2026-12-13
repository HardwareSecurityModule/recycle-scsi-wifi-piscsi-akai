param([Parameter(Mandatory=$true)][string]$Pi)
$ErrorActionPreference='Stop'
Write-Host 'This installer now provisions the restricted recycle account.'
Write-Host 'Existing administrator grants are unchanged.'
if((Read-Host 'Set read-only access and revoke any managed writer. Type YES to continue') -cne 'YES'){throw 'Cancelled'}
uv run --no-project --python 3.12 python -I "$PSScriptRoot\..\src\bridge\admin.py" Install $Pi read
if($LASTEXITCODE){throw 'Bridge setup failed.'}
