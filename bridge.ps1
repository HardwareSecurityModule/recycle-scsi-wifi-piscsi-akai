param(
  [Parameter(Mandatory=$true)][ValidateSet("Install","Remove","Check")][string]$Action,
  [Parameter(Mandatory=$true)][ValidatePattern('\A[a-z_][a-z0-9_-]*@[a-z0-9][a-z0-9.-]*\z')][string]$Pi,
  [switch]$Writer
)
$ErrorActionPreference="Stop"
$env:PATH="$env:SystemRoot\System32\OpenSSH;$env:SystemRoot\System32;$env:SystemRoot"
$ssh="$env:SystemRoot\System32\OpenSSH\ssh.exe"
$strict=@('-o','ConnectTimeout=8','-o','StrictHostKeyChecking=yes')
$batch=$strict+@('-o','BatchMode=yes')
function Confirm-Bridge {
    $report='{"action":"check","kind":"sample","channel":0}' | & $ssh @batch $Pi 'sudo -n /usr/local/sbin/recycle-reader'
    if($LASTEXITCODE -or !(($report | ConvertFrom-Json).ready)){throw 'Pi check failed. Check SSH login, reader installation, PiSCSI service and disk ID 5.'}
    if($Writer){
        & $ssh @batch $Pi 'test -x /usr/local/sbin/recycle-create && sudo -n -l /usr/local/sbin/recycle-create' | Out-Null
        if($LASTEXITCODE){throw 'Reader ready. Run Set up Pi with Transmit selected to install the RAM creator.'}
    }
    if($Writer){Write-Output 'SSH, reader, disk and RAM creator permission checked. Sampler access starts on transfer.'}
    else {Write-Output 'SSH, reader and disk checked. Sampler access starts on transfer.'}
}
function Connect-Bridge {
    Write-Host 'Compare the SSH fingerprint with your Pi before accepting any new host key.'
    & $ssh -o ConnectTimeout=8 -o StrictHostKeyChecking=ask $Pi 'true'
    if($LASTEXITCODE){throw 'SSH login failed.'}
    & $ssh @batch $Pi 'true'
    if(!$LASTEXITCODE){return}
    $key=Join-Path $HOME '.ssh\id_ed25519'
    if(!(Test-Path $key)){
        if(Test-Path "$key.pub"){throw 'Existing public key has no matching private file. Configure OpenSSH first.'}
        if((Read-Host 'Create a new default SSH key with ssh-keygen? Type YES') -cne 'YES'){throw 'Cancelled.'}
        New-Item -ItemType Directory -Force -Path (Split-Path $key) | Out-Null
        & ssh-keygen.exe -t ed25519 -f $key
        if($LASTEXITCODE){throw 'Key creation failed.'}
    }
    $public=(Get-Content -LiteralPath "$key.pub" -Raw).Trim()
    if($public -notmatch '^ssh-ed25519 ([A-Za-z0-9+/=]+)( |$)'){throw 'Expected an OpenSSH Ed25519 key.'}
    $data=$Matches[1]
    & ssh-keygen.exe -lf "$key.pub"
    if((Read-Host "Authorize this public key for $Pi? Type YES") -cne 'YES'){throw 'Cancelled.'}
    & $ssh @strict $Pi "set -eu; umask 077; mkdir -p .ssh; touch .ssh/authorized_keys; grep -Fq '$data' .ssh/authorized_keys || printf '\n%s\n' 'ssh-ed25519 $data' >> .ssh/authorized_keys"
    if($LASTEXITCODE){throw 'Key installation failed.'}
    & $ssh @batch $Pi 'true'
    if($LASTEXITCODE){throw 'Load your key into ssh-agent, then run setup again.'}
}
function Remove-Bridge {
    $script=@'
set -eu
sudo -v
for part in create reader; do
    target=/usr/local/sbin/recycle-$part
    rule=/etc/sudoers.d/recycle-$part
    if ! sudo test -e "$target" && ! sudo test -e "$rule"; then continue; fi
    printf '%s ALL=(root) NOPASSWD: %s ""\n' "$(id -un)" "$target" | sudo cmp - "$rule"
    if [ "$part" = reader ]; then hash=$1; else hash=$2; fi
    echo "$hash  $target" | sudo sha256sum -c -
done
sudo rm -f /etc/sudoers.d/recycle-create /usr/local/sbin/recycle-create /etc/sudoers.d/recycle-reader /usr/local/sbin/recycle-reader
sudo -k
'@
    $hashes=foreach($part in 'reader','create'){
        $raw=[IO.File]::ReadAllText("$PSScriptRoot\pi_$part.py").Replace([string][char]13,'')
        $digest=[Security.Cryptography.SHA256]::Create().ComputeHash([Text.Encoding]::UTF8.GetBytes($raw))
        [BitConverter]::ToString($digest).Replace('-','').ToLowerInvariant()
    }
    $encoded=[Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($script.Replace([string][char]13,'')))
    & $ssh -t @strict $Pi "echo $encoded | base64 -d | bash -s -- $hashes"
    if($LASTEXITCODE){throw 'Removal failed. Only matching helper versions and permissions can be removed.'}
}
$code=0
try {
    if(!(Test-Path $ssh)){throw 'Install Windows OpenSSH Client first.'}
    if($Action -eq 'Remove'){ Remove-Bridge }
    else {
        if($Action -eq 'Install'){
            Connect-Bridge
            & "$PSScriptRoot\install-reader.ps1" -Pi $Pi
            if($Writer){ & "$PSScriptRoot\install-create.ps1" -Pi $Pi }
        }
        Confirm-Bridge
    }
} catch { Write-Output $_.Exception.Message; $code=1 }
if($Action -ne 'Check'){[void](Read-Host 'Press Enter to return to the launcher')}
exit $code
