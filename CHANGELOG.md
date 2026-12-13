## ReCycle-PiSCSI 0.2.4 alpha

Wireless transfers between ReCycle 2.0 for Windows and an Akai S1000 through PiSCSI. Includes a Windows launcher, private ASPI DLL, Python runtime and Pi setup tools. Supply your own installed ReCycle and compatible PiSCSI hardware.

**Download the Windows ZIP and its SHA-256 file.** Extract the entire ZIP and read START.txt before running Setup.exe. This prerelease is unsigned and experimental.

### What changed

- Operation IDs, retained Pi receipts and Check Pi recovery after a lost SSH reply. No automatic resend.
- Resumable Pi installation, per-host SSH keys, and separate read and RAM creation permissions.
- Launch settings lock while ReCycle is open. Upgrades refresh the managed Start menu shortcut.
- Optional removal of successful audio captures, rotating activity logs and independent result recording.

### Before you upgrade

Close ReCycle, back up sampler RAM and disk, then run **Set up Pi** from the new launcher. Use your usual hostname. This replaces the old shared login key. Earlier clients will lose access. Legacy administrator sudo rules are unchanged.

Transmit defaults on and writes to RAM directly. Live operations pause disk emulation. Use normal MIDI mode, S1000 ID 6, initiator 7, one hard disk on ID 5 and mono samples up to 447,429 frames. Optional audio verification defaults off. Never retry a transfer with an unknown outcome until you have checked RAM and the original disk.

### Testing

The automated Windows and simulated recovery tests pass. Upgrading the Pi helpers and checking the new login and disk succeeded on one live setup. No hardware transfer was attempted with this release during those checks. Real interruption recovery, fresh Pi setup and uninstallation still need field testing.
