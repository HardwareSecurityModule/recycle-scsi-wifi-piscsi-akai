# ReCycle-PiSCSI 0.2.3 security and reliability audit

13 December 2026 · Windows x64 and Debian Trixie arm64 · source revision `56a8b2b`

**Recommendation**  Keep this as a private alpha. Prioritize recovery from interrupted installation and uncertain hardware writes before wider distribution. The operational checks did not show a compromised installation. This review cannot establish that the software is free of vulnerabilities.

## Findings in priority order

### 1. High · A lost reply can leave RAM and disk state unknown

[send.py](https://github.com/HardwareSecurityModule/recycle-scsi-wifi-piscsi-akai/blob/cfe31b43f9dbc1975fa9729a58115933dbe27f89/send.py#L78) waits up to 600 seconds for the local SSH process. [pi_create.py](https://github.com/HardwareSecurityModule/recycle-scsi-wifi-piscsi-akai/blob/cfe31b43f9dbc1975fa9729a58115933dbe27f89/pi_create.py#L142) ignores SIGHUP, holds a Pi-side lock and stops disk emulation. A local timeout or broken connection cannot establish whether the Pi finished, partially wrote RAM, or restarted emulation. [review.py](https://github.com/HardwareSecurityModule/recycle-scsi-wifi-piscsi-akai/blob/cfe31b43f9dbc1975fa9729a58115933dbe27f89/review.py#L48) reports a generic failure. There is no durable remote completion record. Multiple client workers can also overwrite the same last-transfer status, even though the Pi lock prevents simultaneous bus operations.

**Evidence**  A simulated SSH timeout produced a generic transfer failure. Four simulated writer exceptions during service stop, upload, normal-mode reset and restart all reached the restoration code. Attempting restoration cannot guarantee it succeeds. A power failure or forcibly killed process could bypass cleanup entirely. No live interruption was performed.

**Action**  Give each operation an ID and record progress and completion on the Pi. Show an unknown outcome until the client reconciles that ID, the service and the disk. Block overlapping submissions and never retry writes automatically. Add recovery independent of the transfer process and test on a spare disk.

**If it happens now**  Keep the sampler idle. Do not resend, power-cycle or load from disk. Check whether the helper is still working, verify the PiSCSI service and original image on ID 5, and inspect the sampler's sample and program lists before deciding what to do.

### 2. High · An interrupted upgrade can prevent recovery through setup

[provision.py](https://github.com/HardwareSecurityModule/recycle-scsi-wifi-piscsi-akai/blob/cfe31b43f9dbc1975fa9729a58115933dbe27f89/provision.py#L83) requires a complete matching installation on entry. It removes the authorized key before replacing managed files and writes the manifest last. Removal similarly deletes the account before all files are gone. A failure between steps can leave neither a usable installation nor an accepted starting state.

**Reproduced**  In a temporary directory with account management, privilege checks and system commands mocked, a simulated failure on the first file replacement left authorized_keys missing. A second setup attempt failed checking that file. The real Pi was unchanged.

**Action**  Stage and validate the complete new version first, preserve known-good files and policy, and support an administrator recovery path for interrupted updates and removal. Test failure at each step. If setup currently gets stuck, use the original admin login for recovery and preserve the local key and existing files. Do not disable ownership or manifest checks.

### 3. Medium · Legacy permissions remain active on the tested Pi

The dedicated recycle account had only the reader and creator grants, with no command arguments. The old pi administrator account also retained passwordless access to recycle-reader, recycle-create and akaisds-s1000. Revoking write access through the new launcher leaves the legacy writer available to that account. This is a migration issue on this installation, not a default grant to new users.

**Action**  Identify clients that still use the older bridge. Retire only obsolete sudo rules and helpers after checking dependencies and preserving a rollback path. Review the separate AkaiSDS grant independently. No grants were removed.

### 4. Medium · Successful writes can leave stale status

[review.py](https://github.com/HardwareSecurityModule/recycle-scsi-wifi-piscsi-akai/blob/cfe31b43f9dbc1975fa9729a58115933dbe27f89/review.py#L61) publishes the common status file before writing the per-transfer result. In a synthetic successful send with the final status write denied, the last message stayed at Sending, no new result JSON was saved and one error dialog appeared. A separate run with a previous result file demonstrated that old content can remain. Real captures normally have unique names.

**Action**  Record the individual outcome first and update the summary independently. Show operation ID, timestamp and stale status. Distinguish a failed local save from a failed sampler transfer. Do not repeat a send solely because the report failed.

### 5. Medium · Local settings can misrepresent an active session

[Launcher.cs](https://github.com/HardwareSecurityModule/recycle-scsi-wifi-piscsi-akai/blob/cfe31b43f9dbc1975fa9729a58115933dbe27f89/Launcher.cs#L153) sets Transmit in the child environment at launch. The checkbox can change while ReCycle is running. Clearing it does not revoke the current process's ability to transmit. Verification and logging, by contrast, use live marker files. [Setup.cs](https://github.com/HardwareSecurityModule/recycle-scsi-wifi-piscsi-akai/blob/cfe31b43f9dbc1975fa9729a58115933dbe27f89/Setup.cs#L32) also only creates a shortcut if missing, so a normal upgrade can reopen an older build.

**Action**  Show the active session permissions separately, disable launch-only switches during that session or label them for next launch, and update shortcuts owned by the installer. Verify the installed version and restart ReCycle when changing modes. To revoke the managed writer on the Pi, run setup again with Transmit disabled.

### 6. Medium · Distribution, key recovery and retained audio

The Windows alpha is unsigned. A local checksum detects file differences but cannot authenticate an untrusted download. [admin.py](https://github.com/HardwareSecurityModule/recycle-scsi-wifi-piscsi-akai/blob/cfe31b43f9dbc1975fa9729a58115933dbe27f89/admin.py#L35) uses one unattended key across configured hosts. The installer compares the authorized public key during removal, so losing the local key can require administrator recovery. The Windows account, Administrators and SYSTEM have access to the private key. The installed package retains local audio captures even when activity logging is off. Logs and captures have no retention ceiling.

**Action**  Sign releases, publish authenticated checksums and review runtime notices. Provide per-host credentials, rotation and documented administrative revocation. Offer a capture retention setting and bounded log rotation. Never publish a working session directory.

### 7. Known verification limit

With Verify audio off, Sent confirms completion and program checks, not a byte-for-byte audio comparison. The 447,429-frame cap remains appropriate pending an explanation for the older mismatch at frame 589,752. Keep the distinction visible. Test maximum-size mono transfers with verification enabled and larger sliced jobs on spare hardware before raising limits.

## Evidence and limits

- The ZIP SHA-256 matched its local sidecar. All 26 installed payload files matched the ZIP. All three live Pi scripts matched the release source after newline normalization.
- PiSCSI was active with the existing 650 MiB disk at ID 5, LUN 0. The recycle account had only its own group. The gateway, reader, creator, authorized key and sudo rule were root-owned without group or other write permissions.
- All 30 Python tests passed. The packaged installer and launcher self-test passed in a temporary directory. Fault scenarios used synthetic data, mocks and temporary files. The user reported successful live use. This audit did not transfer samples, interrupt the real Pi, alter permissions or independently verify PCM.
- No penetration testing, dependency vulnerability scan, kernel or firmware audit, power-loss test or independent third-party review was performed.

## Reference checks

The [Debian sudoers manual](https://manpages.debian.org/trixie/sudo/sudoers.5.en.html) documents the empty argument-list restriction. The [OpenSSH server manual](https://manpages.debian.org/trixie/openssh-server/sshd.8.en.html) describes forced commands and restricted keys. The [Python subprocess documentation](https://docs.python.org/3.12/library/subprocess.html#subprocess.run) describes client-side timeout handling.
