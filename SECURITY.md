# Security and migration for the ReCycle-PiSCSI

## Access model

Set up Pi and Uninstall PiSCSI bridge use your existing administrator login and sudo interactively. Review the host fingerprint independently. Run setup only from a trusted Windows installation. It runs the local provision.py with administrator privileges on the Pi. The installer never sends the Windows private key.

Check Pi, Receive and Transmit log in as recycle. OpenSSH uses a dedicated Ed25519 key, no agent, no user SSH configuration and strict host checking. The key is stored without a passphrase in the current Windows user's LocalAppData folder. Protect this account and its backups. Version 0.2.4 creates a dedicated key for each hostname. Use the same name each time. Setup migrates a matching legacy key, so earlier versions can no longer connect. Compromising the Windows user may also expose other SSH credentials.

The Pi uses a root-owned home, login shell, authorized_keys and helper files. The authorized key includes restrict and a forced command. The login shell accepts fixed requests only. The sudoers policy allows the absolute helper paths with no arguments. Helpers consume validated JSON over standard input. No generic SCSI endpoint is exposed. Setup refuses an unrelated account, conflicting rule, changed managed files or a different public key.

The reader can pause disk emulation and read RAM. Optional creation access can interrupt disk emulation and create samples and programs. A key holder can use these capabilities independently of ReCycle dialogs. Repeated requests can disrupt the sampler. Writes may leave partial data on failure. Keep backups and use a trusted network. The 0.2.4 installer and login have been tested on one Pi. Recovery relies on fault-injection tests. It has no independent security audit.

## 0.3.0 community test

The Pi reader is configured for one model at setup. For S2000 or S3000XL, setup removes the managed creator and its sudo rule. The reader checks SCSI INQUIRY before Akai mode commands on each experimental read. Device identification can be inaccurate. The S1000 path assumes the correct device at ID 6. Always select the real model and confirm the SCSI configuration before setup. See [TESTING.md](docs/TESTING.md) for limits and switching back.

## Upgrading from 0.1 or 0.2.x

1. Keep the old installation available and close ReCycle. Install 0.3.0 alongside it.
2. Transmit is enabled by default for S1000. For a staged migration, clear it before using Set up Pi. Verify Check Pi, then test Receive while the sampler is idle. Only enable Transmit and repeat setup when you want to grant creation access.
3. To revoke write access, clear Enable Transmit and repeat Set up Pi. Clearing the box alone affects the launcher preference.
4. After successful migration, review legacy grants separately. The new installer intentionally leaves the old recycle-reader, recycle-create and akaisds-s1000 rules under the old administrator untouched. Do not remove shared permissions until their dependants are known.
5. To revoke both managed capabilities use Uninstall PiSCSI bridge with the original key available and no active sessions. This checks the installation fingerprint and removes the dedicated account, rule and managed files. It does not remove PiSCSI, the disk, the local private key or the old administrator grants. If the key is lost or compromised ask the Pi administrator to disable that account and review all authorized systems immediately.

## Further hardware acceptance testing

Test installation on a spare Pi first. Confirm the account has no supplementary groups. Inspect sudo -l -U recycle as administrator. Confirm read-only setup lacks a write grant and normal login is unavailable. Verify Check Pi and one short Receive, then opt in to a new RAM item and verify it. Revoke the write permission and check it again. Verify uninstall and the original disk and service state. Never interrupt a transfer on an unbacked sampler.

OpenSSH key restrictions are documented in [sshd(8)](https://manpages.debian.org/trixie/openssh-server/sshd.8.en.html). See [sudoers(5)](https://manpages.debian.org/trixie/sudo/sudoers.5.en.html) for command argument matching and NOPASSWD.

## Recovery in 0.2.4 and 0.3.0

A pending Windows marker blocks another submission in the same session folder. The Pi serializes bus use and retains the most recent write receipt in /var/lib/recycle-bridge. Receipts include sample names, the program, and hashes if audio verification was enabled. The disk fingerprint covers the reported path and geometry, not the full image. A receipt records a completed operation, not a guarantee that RAM survived a later reboot. Only the most recent receipt is kept. A different client or installation can replace it.

1. If a reply is lost, wait for the transfer to finish. Do not power-cycle the sampler or use the disk. Select **Check Pi** using the same address and installation. It reads the Pi status without issuing sampler commands.
2. A matching completed receipt resolves the pending result. Otherwise inspect the S1000 and confirm the original disk before acknowledging an unknown outcome. The acknowledgement does not write, verify or remove partial samples. A busy helper may need time to finish.
3. If the Pi service did not return, stop all disk activity. The administrator can check `systemctl is-active piscsi` and `scsictl -i 5 -c show`. Only when no transfer or disk operation is running and the original image is available should an administrator use the recorded recovery operation below on the Pi. It takes the bridge lock, attempts to start PiSCSI, attaches the recorded image only to an empty bus and checks the disk details. It cannot recover RAM, reset a wedged sampler or restore a damaged image.

```sh
sudo /usr/bin/python3 -I -c 'import runpy; runpy.run_path("/usr/local/lib/recycle-bridge/read")["recover_disk"]()'
```

If the managed setup was interrupted, repeat the **same operation** with the original key and Transmit setting. A root-only journal lets setup finish the saved plan. An interrupted older installer without a journal requires manual inspection. Never edit the manifest to bypass validation. Uninstall leaves the Windows key, captures and any Pi recovery records intact.

### Previous administrator grants

Review `sudo -l` as the original administrator. If the 0.1 commands are no longer needed, the optional [legacy rule maintenance script](tools/legacy_rules.py) can check, disable or restore just the two exact legacy ReCycle rules. Copy the reviewed script to the Pi and use `sudo python3 -I legacy_rules.py check` first. Use `disable` only after confirming none of your clients depend on them. The script archives matching rules under /var/lib and refuses changed rules or competing copies. Use `restore` to reverse this. It never changes the AkaiSDS rule or the administrator's normal sudo access.

Report security concerns privately to the repository owner. Keep keys, audio captures, Pi addresses, full logs and disk images out of public issues.
