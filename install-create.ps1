# One-time setup for Raspberry Pi OS / Debian Trixie ARM64.
param([Parameter(Mandatory=$true)][string]$Pi)
$ErrorActionPreference = 'Stop'
if ($Pi -notmatch '^[a-z_][a-z0-9_-]*@[a-z0-9][a-z0-9.-]*$') {
    throw 'Use user@hostname or user@address'
}
$helper = Join-Path $PSScriptRoot 'pi_create.py'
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
target=/usr/local/sbin/recycle-create
rule=/etc/sudoers.d/recycle-create
sed -i 's/\r$//' helper
python3 -I -c 'compile(open("helper","rb").read(),"helper","exec")'
printf '%s ALL=(root) NOPASSWD: /usr/local/sbin/recycle-create ""\n' "$(id -un)" > permission
echo 'Allow this account to pause PiSCSI and create new samples and programs in RAM.'
cat permission
test -x /usr/local/sbin/recycle-reader
sudo -v
sudo /usr/sbin/visudo -cf permission
if sudo test -e "$rule"; then sudo cmp permission "$rule"; fi
if sudo test -e "$target" && ! sudo cmp -s helper "$target"; then
    echo "2aad85c5df9387e4ecd8f86f2f15d2a52c99c7b7902c4c474e817018e72871dc  $target" | sha256sum -c - ||
    echo "e1b776a82ba446d7e5d2cfc9217bfe274de3499e8f099d90052ede8c4014fad0  $target" | sha256sum -c -
fi
sudo install -o root -g root -m 0755 helper "$target"
sudo install -o root -g root -m 0440 permission "$rule"
sudo -k
sudo -n -l "$target"
'@
$encoded = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($setup.Replace("`r","")))

ssh -t @options $Pi "echo $encoded | base64 -d > $folder/setup.sh && bash $folder/setup.sh $folder"
if ($LASTEXITCODE -ne 0) { throw 'Setup or verification failed. Check the message above.' }
Write-Host 'ReCycle RAM creator installed.'
