# MESA-PiSCSI for Windows XP | 0.1.0 alpha

Start with **Test 1**. You can help even if you have no sampler or Pi.
The most useful first result is whether MESA itself finds the virtual
sampler and opens SINE. Stop at the first unexpected result and report it.

This is a community test of Akai MESA II PC 1.5 with the S2000 and S3000XL.
On 16 December 2026, the 32-bit diagnostic and simulated file exchange
passed on a modern Windows development PC. We have not confirmed the
original MESA application, an XP VM or a physical sampler with this build.

## What runs where

- **XP guest** means the Windows XP virtual machine. MESA loads an
  application-local wnaspi32.dll. It presents one virtual SCSI adapter
  and a sampler at ID 6. No XP Python, ASPI driver installer or SSH client
  is required for the bridge. Keep XP disconnected from the internet.
- **Host** means the modern Windows x64 PC running the VM. Host.cmd uses
  the included Python runtime. The VM exchanges requests and responses
  through one shared folder. The host alone connects to the Pi over SSH.
- **Pi** means an existing, working PiSCSI installation on the SCSI bus.
  Only Test 4 uses it. Wi-Fi on the host is sufficient.

The bridge handles sample lists and short mono sample reads. Discovery,
status and the empty program list are simulated even in live mode.
Program editing, uploads, disk browsing, writes and multis are unsupported.
Do not use MESA disk, save, delete or edit commands during testing.

## Get the right files

Download the release assets from
https://github.com/HardwareSecurityModule/recycle-scsi-wifi-piscsi-akai/releases/tag/mesa-v0.1.0-alpha

- MESA-PiSCSI-XP-0.1.0-alpha.zip contains both the Host and XP folders.
- MESA-PiSCSI-XP-0.1.0-alpha-guest.iso is an optional virtual CD holding
  just the XP files and instructions. The ZIP alone is sufficient.
- Each file has a matching .sha256 file. The builds are unsigned.
  Use these assets instead of GitHub's automatic source downloads.
  Supply your own MESA II PC 1.5 software. The guest CD contains no Akai
  installer, manuals, operating system or sampler content.

On the modern host, put each download and its checksum in the same folder.
Open PowerShell there. Run the following for the ZIP. For the CD, replace
the filename on the first line with the full ISO filename.

~~~powershell
$file = "MESA-PiSCSI-XP-0.1.0-alpha.zip"
$expected = ((Get-Content "$file.sha256" -Raw).Trim() -split '\s+')[0]
(Get-FileHash $file -Algorithm SHA256).Hash -eq $expected
~~~

Expect True. Stop if the result is False or a file is missing. Extract the
whole ZIP to a writable local folder, for example C:\MesaBridge. Keep
Host and its runtime together. No compiler or separate Python install
is needed to test the release.

## Test 1 - check the DLL inside XP

1. Take a VM snapshot. Keep the host relay closed. No physical SCSI
   adapter needs to be passed through to XP.
2. Copy the contents of the ZIP's XP folder to C:\MesaTest inside XP.
   Alternatively, attach the guest ISO to the VM's virtual optical drive.
   Open the CD in XP and copy its files to C:\MesaTest. Eject the CD.
   Run the files from the writable folder. Clear the Read-only attribute
   on the copied INI if Windows retained it from the CD.
3. In XP Explorer, turn off Tools > Folder Options > View > Hide extensions
   for known file types. Confirm you have Check.cmd, Check.exe,
   wnaspi32.dll and MESA-XP.ini together. Open the INI in Notepad.
   The default settings are

~~~ini
[Bridge]
Model=S3000XL
Drive=
~~~

4. Leave Drive empty. Double-click Check.cmd. Look for PASS and a new
   mesa-aspi.log in C:\MesaTest. Press a key to close the console.
   The diagnostic checks both numbered ASPI exports, discovery, sample
   headers, 512 audio bytes and rejection of unsupported requests.
   Deliberate failures in this diagnostic log are normal.
5. Optionally change Model to S2000 and repeat. Save the existing file
   using ANSI text. Keep this test folder separate from MESA.

A PASS confirms that the DLL loads and the diagnostic can read SINE.
It does not establish that MESA uses the DLL.

## Test 2 - find the simulated sampler in MESA

1. Install your own MESA II PC 1.5 in XP if needed. From the original
   Akai media, open mesa2pc\mesa2v15\mesa_Installer and run setup.exe.
   On extracted media the top folder may already be mesa2v15. Keep the
   default destination and the sampler and wave editors. The original
   installer predates XP. If setup fails, record the exact message and
   stop. Do not replace XP system DLLs.
2. Close MESA. Find the actual Mesa.exe using the shortcut's Properties
   and Target. Back up any wnaspi32.dll and MESA-XP.ini already beside
   that EXE in a separate folder.
3. Copy just wnaspi32.dll and MESA-XP.ini from C:\MesaTest into the
   folder containing Mesa.exe. Keep the original Akai SCSI plug-in.
   Never copy the bridge into Windows, System32 or the plug-in folder.
4. Edit the copy beside Mesa.exe. Set Model=S2000 or Model=S3000XL.
   Leave Drive= empty. Save, then launch MESA. Restart MESA after any
   INI change.
5. Check the sampler list. If needed choose Sampler > Find Sampler.
   Look for your model at ID 6. Open MesaSamplerExplorer from the
   Windows menu and click Memory. Look for SINE, then try to open
   it in the wave editor. Expect a short 256-frame mono waveform at
   44,100 Hz. Use the waveform view to check it. It is very brief.
6. Check for a fresh mesa-aspi.log beside Mesa.exe. This is the log to
   report. A log beside Check.exe belongs to Test 1. If discovery works
   but Memory is empty, record both results and stop there.

## Test 3 - check the VM shared folder with simulated audio

1. Close MESA. On the modern host run Host\Host.cmd as a normal user.
   Enter the same model as the INI. At the LIVE prompt just press Enter.
   Expect SIMULATOR and the path to Host\Exchange. Leave this window open.
2. Use the VM's shared-folder settings. Share only the printed Exchange
   folder with this trusted VM, give it the name MesaExchange and allow
   read/write access. Never share the parent Host folder or SSH keys.
   The read-only sampler connection still needs to write request files.
3. Use guest tools compatible with your XP VM. In XP, open My Computer >
   Tools > Map Network Drive, choose an unused M: and browse to the
   shared folder. For VirtualBox the usual location is
   \\VBOXSVR\MesaExchange. For VMware try
   \\vmware-host\Shared Folders\MesaExchange. The shared folder must
   be the root of the mapped drive. A different free letter also works.
   Avoid exposing an XP network share to your LAN.
4. In XP, create a small text file at the root of M:. Check that it
   appears on the host in Exchange. Delete that test file. If this
   fails, fix shared-folder permissions or guest tools first.
5. In MESA-XP.ini beside Mesa.exe change the last line to Drive=M:
   using your actual uppercase drive letter. Keep the INI beside
   Check.exe unchanged. Start MESA and repeat Test 2, steps 5 and 6.
6. Look for "Catalog received" and "Received 256 frames" in the host
   console. These messages prove the relay was used. Discovery alone
   and a SINE with no host activity can both come from local simulation.
7. Close MESA first. When idle, press Ctrl+C on the host to stop the
   relay. Only run one MESA instance and one relay per Exchange folder.

## Test 4 - optional live reads from an S2000 or S3000XL

**Only proceed after Tests 1-3 pass.** Use a backed-up test setup.
Every live read temporarily stops PiSCSI disk emulation. Even a trusted
guest can initiate repeated reads while the relay is armed.

### Check prerequisites

- Windows x64 host with Windows OpenSSH Client and .NET Framework 4.8.
- S2000 or S3000XL with OS 2.00 or later at ID 6, LUN 0, SysEx channel 0.
  No S1000, original S3000 or other models in this test.
- Initiator-capable PiSCSI board, initiator ID 7, Debian Trixie arm64,
  Python 3, PiSCSI service, scsictl and SCSI2Pi 6.3 s2pexec installed
  at /usr/local/bin/s2pexec. Exactly one PiSCSI hard disk on ID 5,
  LUN 0 with 512-byte sectors. Record its image and capacity beforehand.
- Back up RAM and disk. Confirm the drives are ready. Close DAWs, MIDI
  monitors, ReCycle and other sampler tools. Keep the sampler idle in
  normal MIDI mode. Do not change cabling while equipment is powered.

### Prepare the restricted reader on the host

If the 0.3.0 reader is already set up for this exact model, hostname and
Windows account, skip setup. Otherwise use the separate Windows launcher
from https://github.com/HardwareSecurityModule/recycle-scsi-wifi-piscsi-akai/releases/tag/v0.3.0-alpha

**Set up Pi replaces the active bridge profile and removes managed S1000
write access.** Resolve pending transfers first. Skip this test if you
want to keep a working Pi setup unchanged.

1. Verify and extract the ReCycle-PiSCSI 0.3.0 Windows ZIP on the host.
   Run Setup.exe. Open ReCycle-PiSCSI Alpha 0.3 from Start. You only need
   its Pi setup controls. Leave the ReCycle executable field alone.
2. Select the real physical model. Check Transmit is disabled and
   Offline simulator is off. Enter the administrator address using the
   form pi@piscsi.local. Use your own username and hostname throughout.
3. Select Set up Pi. Verify the SSH fingerprint against your Pi. Enter
   passwords only in the setup terminal. This provisions the restricted
   recycle login and a host-side key. Run Check Pi and wait for success.
   This checks login, profile and disk configuration. Close the launcher.
   Never copy credentials into XP or Exchange.

### Read one sample

1. Prepare one distinctive short mono sound, ideally 256-2,048 frames.
   The limit is 8,192 frames. Record its name, length and rate. Avoid
   long sounds in the test bank since MESA may request their headers.
2. Close MESA. Confirm the model and mapped drive beside Mesa.exe.
   Start Host.cmd. Enter the model, type LIVE and enter the same
   administrator address used in setup. The relay uses the restricted
   key. When disk activity has finished, type IDLE to arm the relay.
3. Start MESA. Use Memory as in Test 2. Compare the names and count
   against RAM. Open one small sample and compare frame count, rate,
   beginning, end and playback at low volume. Check the host messages.
   Allow up to three minutes for a read. Do not disconnect, close the
   app, edit the sound or use the disk during a transfer.
4. After completion, confirm the original disk is available again.
   If a read fails, stop. Check disk ID 5 and the original image before
   retrying. If restoration failed, use the 0.3.0 SECURITY.md recovery
   instructions. Never initiate a disk operation to test an error.
5. Close MESA and stop the idle relay. Change Drive= back to blank to
   return to the offline test.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Check.cmd fails | Copy all four XP files to a writable folder. Leave Drive blank. Record any missing DLL or missing entry point message verbatim. |
| MESA opens but no log appears | Check the shortcut target, file extensions, write permissions and original SCSI plug-in. Look beside Mesa.exe. |
| ID 6 appears but no SINE | Try Memory and record the first error. The plug-in may use an unsupported command. |
| Host stays quiet | Verify the INI next to Mesa.exe, mapped drive root and model. Restart MESA. Repeat the text-file test. |
| Wrong model or INQUIRY error | Check physical model, ID and installed profile. Do not change profiles to bypass the identity check. |
| Relay stopped or timed out | Wait for the Pi operation to finish. Check disk restoration first. Close both ends. Remove only stale mesa.req, mesa.tmp, mesa.res and reply.tmp from Exchange. Responses can contain audio. |
| SSH check fails | Use the original Windows account and exact hostname. Retry Check Pi in the 0.3 launcher. Verify fingerprints independently before trusting a changed key. |

## Report results

Open https://github.com/HardwareSecurityModule/recycle-scsi-wifi-piscsi-akai/issues
and include the following. A failure at Test 1 or 2 is useful by itself.

- MESA-PiSCSI 0.1.0 alpha, XP service pack, VM software and guest tools version
- MESA version, selected model, and physical model and OS if used
- Last successful step, first failing step and exact error
- Check PASS, discovery at ID 6, Memory list, waveform and host results
- For live reads, expected and actual frame counts and disk restoration
- Relevant lines from mesa-aspi.log beside Mesa.exe and host output

Redact usernames, paths, network addresses and identifiers. Do not post
passwords, keys, Exchange contents, recordings or Akai software.

## Remove or roll back

Close MESA, stop the idle host relay and disconnect the VM share. Remove
the two bridge files you added beside Mesa.exe and restore any originals.
Delete C:\MesaTest and the extracted host folder when no longer needed.
Keep any logs you want first. If you used a VM snapshot, you can restore
it instead. Guest removal has no effect on the Pi.

Only if you provisioned the Pi and want to remove its shared bridge,
use Uninstall PiSCSI bridge in the 0.3 launcher with the original key
available. Other clients using the managed bridge will lose access.
To restore an earlier model, reconnect the correct hardware with power
off, choose that model and its permissions, and run Set up Pi again.
