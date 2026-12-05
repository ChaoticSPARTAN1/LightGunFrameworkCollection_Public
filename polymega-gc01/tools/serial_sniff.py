"""Passive listener for the gun's FTDI serial port.  Never transmits.

Usage:
  python tools/serial_sniff.py --scan                 # 1.5 s at each common baud
  python tools/serial_sniff.py --baud 115200 --secs 20 [--log captures/x.bin]
Options: --no-dtr / --no-rts leave the modem lines de-asserted.
"""
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from pmgun.serialport import SerialPort, find_gun_port  # noqa: E402

BAUDS = [9600, 19200, 38400, 57600, 115200, 230400, 250000, 460800, 500000, 921600, 1000000, 2000000, 3000000]


def show(ts, data):
    hx = " ".join("%02X" % b for b in data)
    asc = "".join(chr(b) if 32 <= b < 127 else "." for b in data)
    print("%8.3f  %-48s |%s|" % (ts, hx, asc), flush=True)


def listen(port, baud, secs, dtr, rts, log=None):
    sp = SerialPort(port, baud, dtr=dtr, rts=rts, timeout_ms=10)
    t0 = time.time()
    total = 0
    f = open(log, "ab") if log else None
    last_ms = None
    try:
        while time.time() - t0 < secs:
            ms = sp.modem_status()
            if ms != last_ms:
                print("%8.3f  modem lines: %s" % (time.time() - t0,
                      " ".join("%s=%d" % kv for kv in ms.items())), flush=True)
                last_ms = ms
            d = sp.read(4096)
            if d:
                total += len(d)
                for i in range(0, len(d), 16):
                    show(time.time() - t0, d[i:i + 16])
                if f:
                    f.write(d)
    finally:
        sp.close()
        if f:
            f.close()
    return total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--secs", type=float, default=10)
    ap.add_argument("--scan", action="store_true")
    ap.add_argument("--no-dtr", action="store_true")
    ap.add_argument("--no-rts", action="store_true")
    ap.add_argument("--log")
    a = ap.parse_args()
    port = a.port or find_gun_port()
    if not port:
        print("gun serial port not found")
        return 1
    print("port", port, "dtr", not a.no_dtr, "rts", not a.no_rts)
    if a.scan:
        for b in BAUDS:
            print("--- baud %d" % b, flush=True)
            n = listen(port, b, a.secs if a.secs != 10 else 1.5, not a.no_dtr, not a.no_rts)
            print("    %d bytes" % n)
    else:
        n = listen(port, a.baud, a.secs, not a.no_dtr, not a.no_rts, a.log)
        print("total %d bytes" % n)
    return 0


if __name__ == "__main__":
    sys.exit(main())
