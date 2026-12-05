# Serial port notes (FT231X, `0403:6015`)

The raw logs named below are kept privately with the test PC's other captures and are not part of the public release. Date: 2026-12-04. Result first, then how it was found.

## Result

- 115200 baud, 8N1. The gun is silent unless spoken to.
- Host sends single command bytes. Gun replies `[command] [payload length] [payload]`,
  about 40 µs after the byte arrives.
- `01` → `01 03 <buttons> <stick X> <stick Y>` is the input state. See the README for the bit map.
- `E0 00` is the reply to an unknown command (type `E0`, zero-length payload).

## Step 1: passive listening (nothing transmitted)

| Test | Result | Log |
|---|---|---|
| 1.5 s each at 13 baud rates, 9600 to 3,000,000; DTR/RTS off | 0 bytes | `serial_scan_idle_nodtr.txt` |
| Same, DTR/RTS asserted | 0 bytes | `serial_scan_idle_dtr.txt` |
| 40 s at 115200 while every button was pressed | 0 bytes; CTS/DSR/RI/DCD unchanged | `serial_buttons_115200_run1.txt` |
| 4-minute demo run, listen-only, buttons pressed throughout | 0 bytes | |
| 30 s after command `02` had been sent, buttons pressed | 0 bytes | `explore_04_listen_after_02.log` |

## Step 2: one retail-Sinden query

Frame `AA 65 00 00 00 00 BB` ("firmware version" in the retail Sinden protocol).

| Line speed | Reply | Log |
|---|---|---|
| 115200 | `E0 00 E0 00 E0 00` | `probe_version_115200.txt` |
| 19200 | `09 09 89 FF` | `probe_version_19200.txt` |

This was first misread as a slower gun. The next step settled it.

## Step 3: the FTDI chip as a logic analyser

A small script (not published, because it can transmit arbitrary bytes) puts the
FT231X into synchronous bit-bang mode through the
FTDI library that ships with the driver. It transmits a UART waveform on TXD with
exact timing and samples RXD at 307 kHz. Volatile; no FTDI EEPROM call is made.

Replaying the same frame at 19200 (`scope_version_19200.txt`) showed the gun's
reply as a repeating unit of low 52 µs, high 35 µs, low 78 µs, high 9 µs. Those are
exact multiples of 8.68 µs, the bit time at **115200 baud**, and decode to `E0 00`.
The gun was answering each garbled byte it received with `E0 00`. So:

- the gun's UART is 115200;
- it reacts to single bytes, not to 7-byte Sinden frames;
- the earlier 115200 reply (three `E0 00`) was one per non-zero byte: `AA`, `65`, `BB`.

## Step 4: single bytes

Re-sending only bytes already sent (`explore_01_known_bytes.log`):
`AA`, `65`, `BB`, `E0` → `E0 00` each; `00` → nothing.

Scan from `01` upward (`explore_02_single_byte_scan.log`):

| Byte | Reply | Notes |
|---|---|---|
| `01` | `01 03 00 77 7A` | Stable on repeats |
| `02` | nothing | Parser still in sync afterwards |
| `03` | nothing at first | The next eight `AA` sync-check bytes drew no reply. After a 1.5 s pause, one more `AA` returned `03 00 E0 00 E0 00 E0 00` |

Reading of the `03` event: `03 00` is an acknowledgement and three `AA` were rejected,
so six `AA` were consumed as parameters, and the acknowledgement took more than about
0.2 s to appear. That is how a command that stores something behaves, although a
plain delay would look the same. **The scan was stopped there. `02`, `03` and the
untested bytes `04`..`FF` must not be sent blind again.**

Afterwards the gun still answered `01` identically and worked normally (`explore_03_recheck.log`).

## Step 5: identifying the controls

`01`'s payload `00 77 7A` looked like a button byte plus a centred 8-bit stick.
Polling `01` for 45 s while each control was pressed three times over
(`explore_05_poll_01_presses.log`, 2,814 polls at 63 Hz, no malformed replies):

- Trigger: `0x10`, three clean presses each round.
- Side buttons, in the order pressed: `0x01`, `0x02`, `0x08`, `0x04`.
- Stick up: Y rises to about 210. Down: Y falls to about 46. Left: X falls to about 40. Right: X rises to about 194.
- Stick click: `0x40` (the stick wobbles a little while clicked).
- Full circles of the stick trace X 35 to 194 and Y 45 to 210.

## Retail Sinden protocol, for comparison

From the MIT-licensed `schlarpc/sindenrs` project's notes (facts only, no code copied):
115200 8N1; host frames `AA cmd p1 p2 p3 p4 BB`; button reports `FE s1 s2 96` after
command 50; position is command 40. Retail guns also need a SHA-256
challenge-response with vendor secrets before streaming. The GC01 uses none of this:
no framing, no handshake, no authentication for reading inputs.
