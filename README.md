# ReCycle-PiSCSI

**[Official PiSCSI repository on GitHub](https://github.com/PiSCSI/piscsi)** · [Windows prerelease](https://github.com/HardwareSecurityModule/recycle-scsi-wifi-piscsi-S1000/releases) · [Setup guide](START.txt) · [Security](SECURITY.md)

**[S2000 and S3000XL community test guide](TESTING.md)** - 0.3.0 adds two untested, receive-only profiles for short mono samples up to 8,192 frames. Select your physical model before Pi setup. Original S3000 excluded. [Previous S1000 release](https://github.com/HardwareSecurityModule/recycle-scsi-wifi-piscsi-S1000/releases/tag/v0.2.4-alpha).

## S1000

Send samples and sliced loops from ReCycle 2.0 on Windows to a real Akai S1000 over Wi-Fi. Receive samples back into ReCycle, or turn a sliced loop into a playable Akai program with a separate keyboard assignment for each slice.

```text
ReCycle 2.0  →  private ASPI DLL  ⇄  SSH over Wi-Fi  ⇄  Raspberry Pi  ⇄  SCSI  ⇄  Akai S1000
```

The launcher runs a separate copy of your installed ReCycle executable with a 32-bit ASPI adapter. The bridge translates ReCycle's S3000XL requests for the S1000. Neither ReCycle nor any commercial sample content is distributed here.

> [!WARNING]
> **0.3.0 is an experimental Windows x64 prerelease.** Back up the sampler and disk. Live transfers pause PiSCSI disk emulation. Keep the Akai idle in normal MIDI mode, with no disk or MIDI activity. Transmit is enabled by default and creates new RAM items without a second confirmation. It never saves them to disk. An interrupted transfer may leave partial items.

## Tested configuration

| Component | Requirements |
| --- | --- |
| PC | Windows x64, Windows OpenSSH Client, .NET Framework 4.8, your own ReCycle 2.0 installation |
| Pi | Debian Trixie arm64, Python 3, PiSCSI service with `scsictl`, SCSI2Pi 6.3 `/usr/local/bin/s2pexec`, initiator-capable adapter |
| SCSI | S1000 ID 6, LUN 0, SysEx channel 0, Pi initiator ID 7, one 512-byte sector hard disk on ID 5 |
| Audio | Mono, up to 447,429 frames per sample. Use new names and no template. Stereo and other sampler models are untested. |

## First transfer

1. Download the Windows ZIP and checksum from [Releases](https://github.com/HardwareSecurityModule/recycle-scsi-wifi-piscsi-S1000/releases). Compare the SHA-256 with `Get-FileHash`, extract the complete archive and run **Setup.exe**. The build is unsigned. Python is included.
2. Close ReCycle. Open **ReCycle-PiSCSI Alpha 0.3**, locate your original ReCycle.exe and enter the Pi administrator address, for example `pi@piscsi.local`. For a hardware-free trial choose **Offline simulator**.
3. Choose **Set up Pi** and verify the SSH fingerprint. Clear **Enable Transmit** before setup for receive-only permission. Setup uses sudo to provision a restricted account. **Upgrading from 0.2.3 requires this step** and replaces the shared login key. Use the same hostname for future connections.
4. Select **Check Pi**, then **Launch ReCycle**. In Sampler Settings choose **AKAI S3000XL via SCSI**, the PiSCSI virtual bus and **ID 6**. Verify tests the virtual adapter. **Receive** reads the real sampler.
5. Try a short mono sound. For mapped slices turn off **Transmit As One Sample**. Wait for **Sent** or **Verified** in the launcher before using the sampler. Select the new program and play the indicated MIDI notes.

**Sent** means the RAM operation and program checks completed. **Verified** also compares the audio, sample rate and playback range. Optional audio verification and logging start off. Logs contain command metadata. Local capture files contain audio. Enable automatic removal if you do not want to keep successful captures.

## Recovery and limits

If the connection drops, **do not resend**. Check Pi looks for a matching receipt and original disk. If it cannot confirm the operation, inspect RAM and disk ID 5 before acknowledging an unknown outcome. See [Recovery and migration](SECURITY.md). The earlier long-sample mismatch above the current size limit remains unresolved.

Earlier hardware tests confirmed mono transfers in both directions and four slices mapped to MIDI notes 36–39. See [hardware notes and developer workflow](DEVELOPMENT.md), [0.2.3 audit](AUDIT-0.2.3.md) and [release notes](CHANGELOG.md). Interrupted transfers are simulated in tests.

## Build on Windows x64

Use Windows PowerShell, the .NET Framework compiler, Git and uv. Run from the project root.

```powershell
uv pip install --target .tools ziglang==0.13.0
uv run --no-project --python 3.12 python -B package_alpha.py
```

The packager expects the uv-managed Windows CPython layout, including zlib1.dll. It runs offline Python tests, builds and tests the x86 DLL with a synthetic SINE, checks the temporary Windows installation and produces the ZIP and checksum in `dist`. No connected sampler is required to build.

## License

Original bridge code is licensed under [Apache License 2.0](LICENSE). See [NOTICE](NOTICE) and [third-party notices](licenses/). This independent project is unaffiliated with the makers of ReCycle, Akai, PiSCSI or SCSI2Pi. Bring your own software and hardware.
