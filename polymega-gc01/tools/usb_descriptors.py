"""Read-only USB descriptor dump for the Polymega light gun (Windows).

Asks the gun's built-in hub (through the stock Windows hub driver) for the
device and configuration descriptors of the devices on its ports.  Nothing is
written to the gun: these are the same standard GET_DESCRIPTOR requests Windows
already issued when the gun was plugged in.  No driver swap, no libusb.

Usage:  python tools/usb_descriptors.py [hub-instance-id-substring]
Default hub match: VID_1A40&PID_0101 (the hub inside the gun).
"""
import ctypes
import ctypes.wintypes as wt
import subprocess
import sys

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
k32.CreateFileW.restype = wt.HANDLE
k32.CreateFileW.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, ctypes.c_void_p,
                            wt.DWORD, wt.DWORD, wt.HANDLE]
k32.DeviceIoControl.argtypes = [wt.HANDLE, wt.DWORD, ctypes.c_void_p, wt.DWORD,
                                ctypes.c_void_p, wt.DWORD,
                                ctypes.POINTER(wt.DWORD), ctypes.c_void_p]
k32.CloseHandle.argtypes = [wt.HANDLE]

GENERIC_WRITE = 0x40000000
FILE_SHARE_RW = 3
OPEN_EXISTING = 3
INVALID = wt.HANDLE(-1).value


def ctl(fn):  # CTL_CODE(FILE_DEVICE_USB=0x22, fn, METHOD_BUFFERED, FILE_ANY_ACCESS)
    return (0x22 << 16) | (fn << 2)


IOCTL_GET_NODE_INFORMATION = ctl(258)
IOCTL_GET_NODE_CONNECTION_INFORMATION_EX = ctl(274)
IOCTL_GET_DESCRIPTOR_FROM_NODE_CONNECTION = ctl(260)

SPEED = {0: "low", 1: "full", 2: "high", 3: "super"}


def ioctl(h, code, buf):
    n = wt.DWORD(0)
    ok = k32.DeviceIoControl(h, code, buf, len(buf), buf, len(buf), ctypes.byref(n), None)
    if not ok:
        raise OSError(ctypes.get_last_error(), "DeviceIoControl 0x%X failed" % code)
    return n.value


def get_descriptor(h, port, dtype, index, length, langid=0):
    # USB_DESCRIPTOR_REQUEST: ULONG ConnectionIndex; SetupPacket{bm,bReq,wValue,wIndex,wLength}; data[]
    buf = ctypes.create_string_buffer(12 + length)
    ctypes.memmove(buf, port.to_bytes(4, "little") + bytes([0, 0])
                   + ((dtype << 8) | index).to_bytes(2, "little")
                   + langid.to_bytes(2, "little") + length.to_bytes(2, "little"), 12)
    n = ioctl(h, IOCTL_GET_DESCRIPTOR_FROM_NODE_CONNECTION, buf)
    return buf.raw[12:n]


def get_string(h, port, idx):
    if not idx:
        return ""
    try:
        d = get_descriptor(h, port, 3, idx, 255, 0x0409)
        return d[2:d[0]].decode("utf-16-le", "replace")
    except OSError as e:
        return "<err %s>" % e


CLASS = {0x00: "per-interface", 0x01: "Audio", 0x02: "CDC", 0x03: "HID", 0x08: "Mass Storage",
         0x09: "Hub", 0x0A: "CDC-Data", 0x0E: "Video", 0xEF: "Misc (IAD)", 0xFF: "Vendor"}
VS_SUB = {1: "VS_INPUT_HEADER", 4: "VS_FORMAT_UNCOMPRESSED", 5: "VS_FRAME_UNCOMPRESSED",
          6: "VS_FORMAT_MJPEG", 7: "VS_FRAME_MJPEG", 13: "VS_COLORFORMAT", 3: "VS_STILL_IMAGE_FRAME"}
VC_SUB = {1: "VC_HEADER", 2: "VC_INPUT_TERMINAL", 3: "VC_OUTPUT_TERMINAL", 4: "VC_SELECTOR_UNIT",
          5: "VC_PROCESSING_UNIT", 6: "VC_EXTENSION_UNIT"}


def hexs(b):
    return " ".join("%02X" % x for x in b)


def dump_config(h, port, cfg, out):
    i = 0
    cur_class = cur_sub = None
    while i + 2 <= len(cfg):
        ln, ty = cfg[i], cfg[i + 1]
        if ln < 2:
            break
        d = cfg[i:i + ln]
        if ty == 2:
            out("  CONFIG: wTotalLength=%d bNumInterfaces=%d bmAttributes=0x%02X MaxPower=%dmA"
                % (int.from_bytes(d[2:4], "little"), d[4], d[7], d[8] * 2))
        elif ty == 0x0B:
            out("  IAD: first_if=%d count=%d class=%02X/%02X/%02X (%s) '%s'"
                % (d[2], d[3], d[4], d[5], d[6], CLASS.get(d[4], "?"), get_string(h, port, d[7])))
        elif ty == 4:
            cur_class, cur_sub = d[5], d[6]
            out("  INTERFACE %d alt %d: eps=%d class=%02X/%02X/%02X (%s) '%s'"
                % (d[2], d[3], d[4], d[5], d[6], d[7], CLASS.get(d[5], "?"), get_string(h, port, d[8])))
        elif ty == 5:
            a = d[3] & 3
            out("    ENDPOINT 0x%02X %s %s maxpkt=0x%04X interval=%d"
                % (d[2], "IN" if d[2] & 0x80 else "OUT", ("ctrl", "iso", "bulk", "int")[a],
                   int.from_bytes(d[4:6], "little"), d[6]))
        elif ty == 0x24 and cur_class == 0x0E:
            sub = d[2]
            name = (VC_SUB if cur_sub == 1 else VS_SUB).get(sub, "sub%d" % sub)
            extra = ""
            if cur_sub == 2 and sub in (5, 7) and ln >= 26:
                w = int.from_bytes(d[5:7], "little")
                hh = int.from_bytes(d[7:9], "little")
                nint = d[25]
                ivals = [int.from_bytes(d[26 + 4 * k:30 + 4 * k], "little") for k in range(nint)] if nint else \
                    [int.from_bytes(d[26:30], "little"), int.from_bytes(d[30:34], "little")]
                extra = " %dx%d fps=%s" % (w, hh, ",".join("%.1f" % (1e7 / v) for v in ivals if v))
            elif cur_sub == 1 and sub == 6 and ln >= 24:
                guid = d[4:20]
                extra = " unit=%d guid=%s numControls=%d" % (d[3], guid.hex(), d[20])
            elif cur_sub == 1 and sub == 5:
                extra = " unit=%d bmControls=%s" % (d[3], hexs(d[8:8 + d[7]]))
            elif cur_sub == 1 and sub == 2:
                extra = " terminal=%d type=0x%04X" % (d[3], int.from_bytes(d[4:6], "little"))
                if ln >= 18:
                    extra += " cam_bmControls=%s" % hexs(d[15:15 + d[14]])
            out("    CS_INTERFACE %s%s  [%s]" % (name, extra, hexs(d)))
        else:
            out("    desc type 0x%02X: [%s]" % (ty, hexs(d)))
        i += ln


def main():
    match = sys.argv[1] if len(sys.argv) > 1 else "VID_1A40&PID_0101"
    ps = ("Get-PnpDevice -PresentOnly | Where-Object { $_.InstanceId -like '*%s*' } | "
          "ForEach-Object { $_.InstanceId }" % match)
    ids = subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                         capture_output=True, text=True).stdout.split()
    if not ids:
        print("No present hub matching", match)
        return 1
    lines = []
    out = lambda s: (lines.append(s), print(s))
    for inst in ids:
        path = "\\\\?\\" + inst.replace("\\", "#") + "#{f18a0e88-c30c-11d0-8815-00a0c906bed8}"
        out("HUB %s" % inst)
        h = k32.CreateFileW(path, GENERIC_WRITE, FILE_SHARE_RW, None, OPEN_EXISTING, 0, None)
        if h == INVALID:
            out("  cannot open hub: error %d" % ctypes.get_last_error())
            continue
        try:
            buf = ctypes.create_string_buffer(76)
            ioctl(h, IOCTL_GET_NODE_INFORMATION, buf)
            nports = buf.raw[4 + 2]  # USB_HUB_DESCRIPTOR.bNumberOfPorts
            out("  ports: %d" % nports)
            for port in range(1, nports + 1):
                cbuf = ctypes.create_string_buffer(35 + 32 * 30)
                ctypes.memmove(cbuf, port.to_bytes(4, "little"), 4)
                try:
                    ioctl(h, IOCTL_GET_NODE_CONNECTION_INFORMATION_EX, cbuf)
                except OSError as e:
                    out(" PORT %d: %s" % (port, e))
                    continue
                raw = cbuf.raw
                dd = raw[4:22]
                speed = raw[23]
                status = int.from_bytes(raw[31:35], "little")
                if status == 0:
                    out(" PORT %d: empty" % port)
                    continue
                vid = int.from_bytes(dd[8:10], "little")
                pid = int.from_bytes(dd[10:12], "little")
                out(" PORT %d: %04X:%04X bcdUSB=%04X bcdDevice=%04X class=%02X/%02X/%02X maxpkt0=%d speed=%s configs=%d"
                    % (port, vid, pid, int.from_bytes(dd[2:4], "little"), int.from_bytes(dd[12:14], "little"),
                       dd[4], dd[5], dd[6], dd[7], SPEED.get(speed, speed), dd[17]))
                out("  DEVICE DESCRIPTOR: [%s]" % hexs(dd))
                out("  iManufacturer='%s' iProduct='%s' iSerial='%s'"
                    % (get_string(h, port, dd[14]), get_string(h, port, dd[15]), get_string(h, port, dd[16])))
                try:
                    head = get_descriptor(h, port, 2, 0, 9)
                    total = int.from_bytes(head[2:4], "little")
                    cfg = get_descriptor(h, port, 2, 0, total)
                    dump_config(h, port, cfg, out)
                    out("  RAW CONFIG (%d bytes): %s" % (len(cfg), hexs(cfg)))
                except OSError as e:
                    out("  config descriptor: %s" % e)
        finally:
            k32.CloseHandle(h)
    return 0


if __name__ == "__main__":
    sys.exit(main())
