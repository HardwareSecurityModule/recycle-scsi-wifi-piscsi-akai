# Security and migration for the private 0.2 alpha

## Access model

Set up Pi and Uninstall PiSCSI bridge use your existing administrator login and sudo interactively. Review the host fingerprint independently. Run setup only from a trusted Windows installation. It runs the local provision.py with administrator privileges on the Pi. The installer never sends the Windows private key.

Check Pi, Receive and Transmit log in as recycle. OpenSSH uses a dedicated Ed25519 key, no agent, no user SSH configuration and strict host checking. The key is stored without a passphrase in the current Windows user's LocalAppData folder. Protect this account and its backups. The same dedicated key is used for each Pi configured by that Windows account. Compromising the Windows user may also expose other SSH credentials.

The Pi uses a root-owned home, login shell, authorized_keys and helper files. The authorized key includes restrict and a forced command. The login shell accepts fixed requests only. The sudoers policy allows the absolute helper paths with no arguments. Helpers consume validated JSON over standard input. No generic SCSI endpoint is exposed. Setup refuses an unrelated account, conflicting rule, changed managed files or a different public key.

The reader can pause disk emulation and read RAM. Optional creation access can interrupt disk emulation and create samples and programs. A key holder can use these capabilities independently of ReCycle dialogs. Repeated requests can disrupt the sampler. Writes may leave partial data on failure. Keep backups and use a trusted network. This alpha has had a code review, offline tests and a read-only hardware test. It has no independent security audit.

## Moving from 0.1

1. Keep the old installation available and close ReCycle. Install 0.2 alongside it.
2. Transmit is enabled by default in 0.2.1. For a staged migration, clear it before using Set up Pi. Verify Check Pi, then test Receive while the sampler is idle. Only enable Transmit and repeat setup when you want to grant creation access.
3. To revoke write access, clear Enable Transmit and repeat Set up Pi. Clearing the box alone affects the launcher preference.
4. After successful migration, review legacy grants separately. The new installer intentionally leaves the old recycle-reader, recycle-create and akaisds-s1000 rules under the old administrator untouched. Do not remove shared permissions until their dependants are known.
5. To revoke both managed capabilities use Uninstall PiSCSI bridge with the original key available and no active sessions. This checks the installation fingerprint and removes the dedicated account, rule and managed files. It does not remove PiSCSI, the disk, the local private key or the old administrator grants. If the key is lost or compromised ask the Pi administrator to disable that account and review all authorized systems immediately.

## Hardware acceptance before distribution

Test installation on a spare Pi first. Confirm the account has no supplementary groups. Inspect sudo -l -U recycle as administrator. Confirm read-only setup lacks a write grant and normal login is unavailable. Verify Check Pi and one short Receive, then opt in to a new RAM item and verify it. Revoke the write permission and check it again. Verify uninstall and the original disk and service state. Never interrupt a transfer on an unbacked sampler.

OpenSSH key restrictions are documented in [sshd(8)](https://manpages.debian.org/trixie/openssh-server/sshd.8.en.html). See [sudoers(5)](https://manpages.debian.org/trixie/sudo/sudoers.5.en.html) for command argument matching and NOPASSWD.
