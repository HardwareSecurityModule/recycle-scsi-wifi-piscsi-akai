# ReCycle-PiSCSI

**[Official PiSCSI repository on GitHub](https://github.com/PiSCSI/piscsi)**

32-bit ASPI adapter for ReCycle 2.0 on Windows. The isolated copy uses the S3000XL profile at ID 6. In live mode it reads sample names and audio from a physical S1000 through SSH and PiSCSI. In offline mode it simulates SINE.

## Private Windows alpha 0.2.3

For a packaged install see [START.txt](START.txt). Extract the complete ZIP and run Setup.exe.
The C# Windows Forms launcher installs per user. It copies the user's ReCycle.exe into its session
directory at launch. The system ASPI driver and original executable are unchanged. The package
includes its own Python runtime. Run Set up Pi once to provision the restricted account. See [Security and migration](SECURITY.md).

The Windows launcher defaults to Receive and Transmit. The launcher displays a standing warning. Transmit writes new RAM items without an extra prompt and shows the result in the launcher, with popups only on errors. Checking the Pi or launching saves the selected mode. Use Set up Pi to change the actual account permissions.
Each mono sample is limited to 447,429 frames pending further testing. The alpha uses single-request
reads. The experimental range reader is only exercised by tests. The historical one-time recovery
mechanism mentioned below is absent from the alpha. Never use a duplicate name.

### Building on Windows x64

Use Python 3.12 x64, Zig 0.13.0 in .tools/ziglang, Windows PowerShell and the .NET Framework 4.8
compiler. Run these commands from a clean checkout.

~~~powershell
uv pip install --target .tools ziglang==0.13.0
uv run --no-project --python 3.12 python -B package_alpha.py
~~~

The packager expects the Windows CPython layout with Lib, DLLs, LICENSE.txt and zlib1.dll used by
the tested uv-managed interpreter. It compiles a synthetic SINE fixture, runs offline tests,
stages only selected files, and produces a ZIP plus SHA-256 file in dist. No developer build folder,
local settings, ReCycle binaries or captured PCM should be distributed. This private test package
is unsigned. Review third-party redistribution terms and notices and select a project license
before publication.

Hardware findings below refer to the development bridge. The packaged launcher, fresh Pi setup,
helper removal and recovery from real failures still require hardware acceptance testing.
For the alpha, keep the fixed IDs documented in START.txt.

## Developer workflow for live receive

1. The tested setup uses S1000 ID 6, LUN 0, SysEx channel 0, Pi initiator ID 7 and one ordinary 512-byte sector PiSCSI disk on ID 5. Use an initiator-capable adapter. Record the original image and capacity with scsictl -i 5 -c show. Use normal MIDI mode and keep the sampler idle during every request. Close other MIDI applications.
2. On the Pi, use the existing PiSCSI service with scsictl and SCSI2Pi 6.3 s2pexec in /usr/local/bin. The developer workflow needs Windows OpenSSH, uv and Python 3.12. Set up the dedicated account with the installer below. Running the reader installer revokes managed write permission. Any holder of the bridge key can interrupt emulation and read samples. The existing AKAISDS helper and its permissions are independent.
3. Close ReCycle before building or launching the isolated copy. In this project directory, run these PowerShell commands with the address of your Pi. Skip the first command only if the 0.2 bridge is already provisioned.

~~~powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\install-reader.ps1 -Pi pi@piscsi.local
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\build.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\run.ps1 -Pi pi@piscsi.local
~~~

4. Dismiss Open Sound File. Choose AKAI S3000XL via SCSI, bus ReCycle trace [PiSCSI virtual], ID 6. Verify checks the virtual identity locally. Choose Sampler > Receive to request a fresh catalog, then select a sample. Allow several seconds for each read. ReCycle may pause during SSH. Do not access the disk while a transfer is running.

Omit -Pi from run.ps1 for offline mode. The original executable and system directories are untouched. Both copies may share ReCycle preferences. Close the isolated copy and launch your usual installed executable to return to normal operation.

## Transmit to S1000 RAM

The default live launch above remains read-only. The writer installer provisions both helpers and grants the recycle account permission to run the RAM creator. Use it once, then launch with the second command. The launcher warning applies to every Transmit in the session.

~~~powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\install-create.ps1 -Pi pi@piscsi.local
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\run.ps1 -Pi pi@piscsi.local -Send
~~~

Use Transmit As One Sample, mono, no template, and an unused name. ReCycle adds a numeric suffix to the sample. Its transfer completes locally first. The bridge submits the completed transfer automatically. Keep the Akai idle and backed up. Wait for Sent or Verified in the launcher before another operation. No acknowledgement from ReCycle alone proves a physical write. The sampler can be left with a partial item on failure. Inspect RAM before retrying. No automatic retry, deletion or disk save is performed.

-Capture instead of -Send records only to the PC. Both options retain local audio in ignored build/transmit-*.rcp files. Inspect a completed file using Python 3.12 and send.py with the file path as its only argument. The optional --create user@host CLI argument explicitly sends the capture without the GUI prompt. Do not use it on an unreviewed file.

The desktop decodes full XL SDATA, raw sample chunks, PDATA and KDATA into new S1000 items. The Pi chooses new destinations from fresh catalogs, refuses duplicate names and selects an unused MIDI program number. Optional audio verification compares PCM, playback range and rate. It defaults off. Program name/number, group count, note ranges and zone assignments are always checked. It does not compare every synthesis parameter. Stereo, templates and other profiles have not been tested on hardware. Program templates are not listed.

13 December 2026: the first SDATA allocated the RCTEST sample and returned a MIDI ACK. The first writer expected Akai REPLY and stopped before audio. The corrected writer accepted both responses. A one-use administrator ticket permitted recovery of only the newly allocated slot after matching its original fingerprint and the approved replacement. Recovery verified all 147745 frames (295490 bytes) from ReCycle's captured RCTEST     1 and created RCTEST at MIDI program 1 (zero-based) with one keygroup on note 36. Disk ID 5 was restored. This physical test used the captured transfer and the CLI. The subsequent RCSHORT test below verified the integrated confirmation flow.

## Read-only boundaries and recovery

In read-only mode the DLL answers identity and mode commands locally. It passes only a list request or an encoded sample name to receive.py. The Pi independently permits check, list and get only. No raw SCSI command, sample upload, deletion, program edit or disk write can be forwarded from ReCycle. The Pi pauses disk emulation, changes communication modes and restores normal MIDI mode and the original disk in cleanup. Each list and selected sample is a separate transaction. The desktop converts shared S1000 fields into a 192-byte XL header, zeroes internal addresses and unsupported fields, and buffers the whole sample for ReCycle's range reads. It refuses duplicate or missing names. Live failures do not substitute offline audio.

If communication fails, wait for cleanup and check normal MIDI mode, systemctl is-active piscsi and scsictl -i 5 -c show before retrying. Confirm the original path, capacity and sector size. A crash or power outage may require manual restoration. Inspect build/aspi.log for Pi read failed, Live S1000 catalog and Live S1000 index. Traces can contain short outbound payloads. The Pi reads s2pexec output using explicit-length hex to avoid 6.3 truncating binary output to the formatted log length.

## Tests and hardware findings

build.ps1 uses project-local Zig and runs the offline x86 tests. The ignored build/SINE.wav is optional. Without the verified capture the build generates a test tone. Run Python tests with uv run --no-project --python 3.12 python -m unittest test_reader. To replay ReCycle's receive sequence on idle hardware using the x86 test client, set RECYCLE_PI to the SSH destination and RECYCLE_PYTHON to the full Python 3.12 executable path, then run .\build\probe.exe SINE STAB1 with those sample names resident. The SINE comparison requires the verified local WAV. Probe and ReCycle entries share build/aspi.log and have distinct process IDs.

13 December 2026: the x86 probe read seven resident samples through the live DLL. SINE (256 frames) matched all 512 reference bytes. STAB1 returned 103808 frames (207616 bytes, FNV-1a e8075148). The Pi service was active again with the original disk on ID 5. The following sections describe earlier offline tests.
## Observed on Windows, 13 December 2026

ReCycle 2.0.0.45 resolves the two ASPI functions dynamically. Its three SendASPI32Command call sites perform caller cleanup (cdecl). The initial stdcall prototype crashed after scanning devices. The corrected build reached Open Sound File and logged adapter inquiry followed by device-type requests for IDs 0 through 6 on LUN 0, with success for ID 6. These are ASPI management requests. Look for EXEC lines to identify actual SCSI commands. The smoke test deliberately generates example EXEC lines only in test.log.

## Windows sampler profile

The installed Sampler and File Format Reference (printed page 10, PDF page 12) lists only S2000, S3000XL, S3200XL and CD3000XL for Windows SCSI. A shared display string for S1000 via SCSI exists in the executable, but changing an ASPI device name does not register a new ReCycle sampler driver.

With S3000XL selected and the virtual S1000 at 6:0, Verify sent two TEST UNIT READY commands, 09 00 01 01 00 00 (bulk mode), 12 00 00 00 24 00 (INQUIRY), two more readiness checks and 09 00 00 00 00 00 (normal mode). No Akai SysEx followed. The Windows matcher checks processor device type 3, vendor AKAI EMI and an accepted model string. The simulator therefore presents the XL identity for further tracing. This does not establish S1000 compatibility. Any future hardware bridge must validate each request and translate model-specific data formats before enabling writes.

On 13 December 2026 the tester confirmed a green Verify tick in ReCycle 2.0.0.45 using S3000XL via SCSI with the virtual AKAI EMI / S3000XL SAMPLER at adapter 0, ID 6, LUN 0. The trace at 19:01:20 showed the same seven commands above, all returning ASPI status 01. Verification required no sample data or SysEx exchange in this trace. The physical S1000 was offline from the simulator.

## Receive test

On 13 December 2026 ReCycle requested the sample catalog using F0 47 00 04 48 F7 via 0C, polled 0D and read the original eight-byte empty reply via 0E. The simulator now returns a 20-byte reply listing SINE. Use Sampler > Receive to select it. Look for 0A or 2B header requests and 0C audio requests inside the outbound SysEx payloads.

This workstation uses the verified 256-frame mono S1000 capture in ignored build/SINE.wav. The build checks its SHA-256 and embeds only its PCM. Without that file the build generates a synthetic tone. The x86 client tests both header forms, split bulk reads, invalid offsets, and byte equality. These checks do not prove that ReCycle itself accepts the entire transfer.

### Confirmed ReCycle receive, 13 December 2026

At 19:04:29-32 the tester confirmed SINE loaded in ReCycle 2.0.0.45 via the virtual S3000XL. The actual ReCycle trace showed a 20-byte catalog response, a 2B request for 192 header bytes at offset 0 (397-byte SysEx response), then an RSPACK request for 256 frames. ReCycle read all 512 PCM bytes with 0E 00 00 02 00 80, without a preceding bulk-length poll. All requests succeeded. The simulator supplied local PCM and a synthetic XL header. No live Pi connection or upload was tested.

A future S1000 backend must map the XL 2B request to S1000 0A, convert the returned header to the XL layout, and serve the requested audio independently of whether ReCycle polls the bulk length.


### Live ReCycle confirmation

13 December 2026: the user opened STAB1 in ReCycle 2.0.0.45 via the live S1000. The application's own ASPI trace showed seven catalog entries, a translated 397-byte header reply, then twelve 16384-byte reads and one 11008-byte read, all successful (207616 bytes total). The original disk was present afterward.

### Large transfer investigation, 13 December 2026

ReCycle captured 623561 frames for RCTEST1. The hardware allocated sample RCTEST1    1. PCM verification stopped the transfer before the program and keygroup were written. Two separate reads were identical. The first 589752 frames (72 blocks of 16382 bytes) matched the source. The final 2612 frames matched the source beginning at frame 589752, a displacement of 31197 frames. The operator subsequently moved the start marker to 42000. The transfer boundary suggests a transport issue but does not identify which direction is affected. Keep strict verification and do not overwrite this sample.

The project has an experimental reader using explicit frame offsets and 32-frame overlap. As of this test it has only passed offline tests and is not deployed. The Pi is still using the previously verified single RSPACK reader. Test short recordings first.

### Integrated Receive and Transmit success, 13 December 2026

The running ReCycle application received 103808 frames from index 4 of a five-sample catalog. ReCycle transmitted 147745 frames as RCSHORT    1. The confirmation workflow verified all 295490 PCM bytes against ReCycle's outgoing capture, plus program RCSHORT (zero-based MIDI number 1) and a single keygroup on note 36. The Pi service and original disk on ID 5 were restored. This confirms the short transfer path only. The large RCTEST1 discrepancy remains open.

## Sliced loop playback on the S1000

For a sliced loop, turn off **Transmit As One Sample** and use a fresh program name with no template. Check the MIDI notes and sample names in the launcher after the transfer completes, then select the program on the S1000 and play the listed notes.

The RCDRUM hardware test verified four samples and four keygroups in RAM (zero-based MIDI program 1). Slices 1 through 4 mapped to MIDI notes 36, 37, 38 and 39 respectively. The operator confirmed that each key played its own slice independently.

## RCLONG single-sample test

The S1000 RAM verifier confirmed 447429 frames (894858 PCM bytes), one keygroup and MIDI program 2 (zero-based). The operator confirmed playback and successful Receive in ReCycle. The local trace did not capture a separate post-send Receive checksum. This test is below the first RCTEST1 mismatch at frame 589752.

## Restricted bridge hardware test, 13 December 2026

The packaged 0.2.0 read-only installer created the dedicated recycle account on Debian Trixie arm64. It belonged only to its own group. The bundled client passed Check Pi. The gateway rejected the write capability check and an unsupported operation. The restricted reader returned seven S1000 sample names. PiSCSI was active after the transfer with the original 650 MiB image on ID 5, LUN 0. No sampler write or audio download was attempted. The existing admin grants remain unchanged. The new Windows GUI, optional writer, revocation and removal still need end-to-end testing.

## Restricted writer hardware test

The operator confirmed Receive and Transmit in 0.2.1 using the restricted account. Version 0.2.2 moved the warning to the launcher. Version 0.2.3 adds optional audio readback and command logging. See START.txt for log contents and privacy.
