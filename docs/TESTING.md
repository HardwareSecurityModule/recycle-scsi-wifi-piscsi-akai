# S2000 and S3000XL community test

**Experimental receive only. Neither model has been tested on physical hardware.** The original S3000 (without XL) is outside this test. A report of the first failed step is useful. Please stop there.

## Before you start

- Check the requirements in [START.txt](START.txt). You need your own Windows ReCycle 2.0, an initiator-capable PiSCSI setup and SCSI2Pi 6.3 s2pexec. Use sampler ID 6, LUN 0, SysEx channel 0, Pi initiator 7 and exactly one PiSCSI hard disk at ID 5, LUN 0 with 512-byte sectors.
- Back up RAM and disk. Use a disposable test session with one very short, recognisable mono sound. Aim for 256 to 2,048 frames. The limit is 8,192 frames (about 186 ms at 44.1 kHz). Note the sample length and rate.
- Leave the Akai idle in normal MIDI mode with no MIDI or disk activity. Each real read pauses disk emulation. Do not change sounds or disconnect while a read is running.
- Windows installs alongside 0.2.4. Pi setup replaces the shared bridge profile and removes the bridge's RAM creation permission. Resolve any pending transfers in the old version before changing profiles. Keep your original hostname and keys.

## Run the test

1. Compare the downloaded ZIP's SHA-256 using PowerShell `Get-FileHash .\ReCycle-PiSCSI-0.3.0-alpha-win64.zip`. Extract everything, run the unsigned Setup.exe and open **ReCycle-PiSCSI Alpha 0.3**. Close any running copy of ReCycle first.
2. Select your **physical sampler** in the launcher before **Set up Pi**. Check the yellow warning names your model and Transmit is disabled. Leave Offline simulator off. Enable **Log activity**. Follow the SSH setup steps in START.txt, including fingerprint verification.
3. Run **Check Pi**. This checks the restricted login, installed profile and disk. Click **Launch ReCycle**. Inside ReCycle select **AKAI S3000XL via SCSI** for either model, virtual bus, ID 6. A green Verify tick only confirms the virtual adapter.
4. Choose **Receive**. This is the first real hardware check. Compare the list with sampler RAM. Record the device identification and count in the launcher before selecting a sound. If identification fails, report the INQUIRY text. Do not switch profiles to bypass the check.
5. Receive one short sound. Allow up to three minutes. Compare its length, sample rate, beginning, end and playback at low volume. Packet checksums alone cannot confirm correct pitch or waveform. Confirm the original disk is available afterward. Do not attempt Transmit.
6. On error, record the launcher message. Wait for disk activity to finish and check the original disk before doing anything else. If disk restoration failed, stop and follow [SECURITY.md](../SECURITY.md). To return to an S1000, reconnect the correct hardware with equipment powered down, then select S1000, choose permissions and run Set up Pi again.

## Report back

Copy this into a [GitHub issue](https://github.com/HardwareSecurityModule/recycle-scsi-wifi-piscsi-akai/issues) or your group reply.

- Model and OS version, Pi board, PiSCSI and s2pexec versions
- Check Pi result and INQUIRY text
- Sample count expected / shown
- Mono frames and rate expected / received, playback quality
- Disk restored, yes / no / unknown
- First error and last few relevant PI command lines from View log

Remove personal paths, addresses, names and identifiers. Never share passwords, keys, captures, audio or your session folder.

## Protocol references

The test uses [Akai extended headers](https://lakai.sourceforge.net/docs/s2800_sysex.html), [S2000 family notes](https://lakai.sourceforge.net/docs/s2000_sysex.html) and [S3000XL MIDI over SCSI observations](https://audiocontrol.org/blog/reverse-engineering-akai-s3000xl-midi-over-scsi/). Model identification, header layout and sample dump behaviour still need confirmation on each device.
