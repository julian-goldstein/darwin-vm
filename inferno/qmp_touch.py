#!/usr/bin/env python3
# Agent touch control for the Inferno iPhone (iPhone 11, 828x1792) via QMP.
# Usage: qmp_touch.py tap X Y | swipe X1 Y1 X2 Y2 | press home|power|voldown|volup
import socket, json, sys, time
SOCK = "/tmp/inferno_qmp.sock"
W, H = 828, 1792

def conn():
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); s.settimeout(6); s.connect(SOCK)
    f = s.makefile("rw")
    json.loads(f.readline())  # greeting
    f.write(json.dumps({"execute": "qmp_capabilities"}) + "\n"); f.flush(); json.loads(f.readline())
    return s, f

def send(f, events):
    f.write(json.dumps({"execute": "input-send-event", "arguments": {"events": events}}) + "\n"); f.flush()
    return json.loads(f.readline())

def absev(x, y):
    x = max(0, min(W, x)); y = max(0, min(H, y))
    return [{"type": "abs", "data": {"axis": "x", "value": int(x / W * 32767)}},
            {"type": "abs", "data": {"axis": "y", "value": int(y / H * 32767)}}]

def tap(f, x, y):
    send(f, absev(x, y) + [{"type": "btn", "data": {"button": "left", "down": True}}])
    time.sleep(0.09)
    send(f, absev(x, y) + [{"type": "btn", "data": {"button": "left", "down": False}}])

def swipe(f, x1, y1, x2, y2, steps=14, dur=0.45):
    send(f, absev(x1, y1) + [{"type": "btn", "data": {"button": "left", "down": True}}])
    time.sleep(0.05)
    for i in range(1, steps + 1):
        x = x1 + (x2 - x1) * i / steps; y = y1 + (y2 - y1) * i / steps
        send(f, absev(x, y)); time.sleep(dur / steps)
    send(f, absev(x2, y2) + [{"type": "btn", "data": {"button": "left", "down": False}}])

def key(f, name, down):
    send(f, [{"type": "key", "data": {"down": down, "key": {"type": "qcode", "data": name}}}])

def screenshot(f, path):
    # try PNG first (newer QEMU), fall back to PPM
    f.write(json.dumps({"execute": "screendump", "arguments": {"filename": path, "format": "png"}}) + "\n"); f.flush()
    r = json.loads(f.readline())
    if "error" in r:
        f.write(json.dumps({"execute": "screendump", "arguments": {"filename": path}}) + "\n"); f.flush()
        r = json.loads(f.readline())
    return r

if __name__ == "__main__":
    s, f = conn()
    c = sys.argv[1]
    if c == "tap":
        tap(f, float(sys.argv[2]), float(sys.argv[3]))
    elif c == "swipe":
        swipe(f, *map(float, sys.argv[2:6]))
    elif c == "home":        # swipe up from bottom = go Home
        swipe(f, W/2, H-10, W/2, H*0.45, dur=0.35)
    elif c == "shot":
        out = sys.argv[2] if len(sys.argv) > 2 else "/tmp/iphone.png"
        print(screenshot(f, out))
    else:
        print("unknown", c); sys.exit(1)
    print("done", c)
