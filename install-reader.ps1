# One-time setup for Raspberry Pi OS / Debian Trixie ARM64.
param([Parameter(Mandatory=$true)][string]$Pi)
$ErrorActionPreference = 'Stop'
if ($Pi -notmatch '^[a-z_][a-z0-9_-]*@[a-z0-9][a-z0-9.-]*$') {
    throw 'Use user@hostname or user@address'
}
$helper = Join-Path $PSScriptRoot 'pi_reader.py'
$options = @('-o', 'StrictHostKeyChecking=yes', '-o', 'ConnectTimeout=8')
$folder = ssh @options $Pi 'mktemp -d /tmp/recycle.XXXXXXXX'
if ($LASTEXITCODE -ne 0 -or $folder -notmatch '^/tmp/recycle\.[a-zA-Z0-9]{8}$') {
    throw 'Could not create a temporary folder. Verify the SSH host key and login first.'
}
scp @options $helper "${Pi}:$folder/helper"
if ($LASTEXITCODE -ne 0) { throw 'Could not copy the helper' }

$setup = @'
set -eu
cd "$1"
trap 'rm -f helper permission setup.sh; cd /; rmdir "$1" || true' EXIT
. /etc/os-release
if [ "$VERSION_CODENAME" != trixie ] || [ "$(dpkg --print-architecture)" != arm64 ]; then
    echo "This installer requires Debian Trixie arm64." >&2
    exit 1
fi
target=/usr/local/sbin/recycle-reader
rule=/etc/sudoers.d/recycle-reader
sed -i 's/\r$//' helper
python3 -I -c 'compile(open("helper","rb").read(),"helper","exec")'
printf '%s ALL=(root) NOPASSWD: /usr/local/sbin/recycle-reader ""\n' "$(id -un)" > permission
echo 'This allows the reader to pause PiSCSI and read sample RAM.'
cat permission
sudo -v
sudo /usr/sbin/visudo -cf permission
if sudo test -e "$rule"; then sudo cmp permission "$rule"; fi
if sudo test -e "$target" && ! sudo cmp -s helper "$target"; then
    echo "9c343752af88fe45253b59aaad068d154899c996b2bafc9e2aa5d44f0c54d350  $target" | sha256sum -c -
fi
sudo install -o root -g root -m 0755 helper "$target"
sudo install -o root -g root -m 0440 permission "$rule"
sudo -k
printf '%s\n' '{"action":"check","kind":"sample","channel":0}' | sudo -n "$target"
'@
$encoded = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($setup.Replace("`r","")))

ssh -t @options $Pi "echo $encoded | base64 -d > $folder/setup.sh && bash $folder/setup.sh $folder"
if ($LASTEXITCODE -ne 0) { throw 'Setup or verification failed. Check the message above.' }
Write-Host 'ReCycle reader ready.'
