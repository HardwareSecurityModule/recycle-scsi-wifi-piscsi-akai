# Sampler backlog

The goal is to cover every direct SCSI sampler family in ReCycle 2.0. This page tracks planned work. See the [README](../README.md) for what runs today.

## Next hardware test - E-mu ESI-2000

A tester has an ESI-2000 available. ReCycle's reference lists the ESI-32 and ESI-4000. Treat the ESI-2000 as a separate compatibility investigation. Do not select an Akai profile for this hardware.

- [ ] Capture ReCycle's E-mu and Generic SMDI requests locally, with the physical adapter disconnected. Compare discovery, catalog and receive sequences.
- [ ] Record the ESI-2000 firmware and read its SCSI INQUIRY identity. Keep the Pi helper read-only and reject other devices before any model-specific commands.
- [ ] Test the appropriate E-mu or Generic SMDI profile. Compare a known sample number, name, rate, length and PCM with a reference. Check that PiSCSI restores the original disk after success, cancellation and failure.
- [ ] Test stereo and longer sounds separately. Record the largest successful transfer and firmware version.
- [ ] Before enabling Transmit, check for occupied sample slots and existing mappings. Use a backed-up test bank, a blank preset and an unused range. Confirm one sample by readback before trying a sliced loop. Document how the keys map.

## Coverage by family

Each row needs its own hardware results. ReCycle support alone does not establish bridge compatibility.

| Target | Status | Next check |
| --- | --- | --- |
| Akai S1000 | Hardware tested | Keep receive, new RAM items and mapped slices covered. Reproduce the large-sample verification failure above the current limit. |
| Akai S2000, S3000XL | [Community test](TESTING.md) | Collect identification, catalog and short mono Receive results separately for each device. Keep writes disabled. |
| Akai S3200XL, CD3000XL | Planned | Compare each identity and header with the XL reader before adding a profile. |
| E-mu ESI-2000 | **Next**, hardware available | Follow the checklist above. |
| E-mu ESI-32, ESI-4000 | Planned | Test OS 3.00 or later. Verify sample numbers and preset behaviour on each model. |
| E-mu EIV (E4), e-64, e-6400, E-Synth and compatible EOS variants | Planned | Check the generic E-mu EOS Sampler profile on EOS 4.00 or later. Record the actual model even if detection is generic. |
| Generic SMDI | Planned | Add the profile manually and test audio transfers by sample number. No automatic discovery, Verify or preset mapping expected. |
| Extended SMDI | Planned | Add manually. Check key mapping in the current preset separately from the basic audio transfer. |
| Kurzweil K2000, K2500, K2600 and rack versions | Planned | Trace the two-way MIDI control traffic alongside SCSI audio. Test stereo independently. |
| Yamaha A3000 | Planned | Test OS 2.00 or later with MIDI and SCSI. Verify bank selection and slice placement. |

## Additional Windows compatibility research

ReCycle's Windows version omits some SCSI paths available on Macintosh. The S1000 bridge already translates another profile. Assess whether a similar approach is practical for these targets.

- [ ] Akai S1100 and remaining S1000, S2000, S3000 and CD3000 family variants including the original S3000, S3200, CD3000, PB and i models. Check each machine's actual SCSI option, response format and firmware.
- [ ] Roland S-760. Investigate the missing Windows SCSI profile and the two-way MIDI dependency of the Macintosh implementation.

## Scope and evidence

The source for this inventory is the ReCycle 2.0 *Sampler and File Format Reference*, printed pages 10, 16, 20, 23, 26, 29-31, 33, 36, 38-39 and 42-43. It ships with ReCycle. The ESI-2000 is an additional community target.

Akai S5000/S6000 use file export in ReCycle. Ensoniq EPS, EPS-16+, ASR-10, ASR-88 and Generic SDS use MIDI. File formats and MIDI-only workflows are outside this SCSI backlog.

For each new profile, keep a small synthetic offline test and record the physical model, OS, transport, successful operations and known failures. Share redacted command metadata only. Keep recordings, credentials and private disk images local.
