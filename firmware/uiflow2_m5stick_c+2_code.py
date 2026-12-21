import M5
from M5 import Widgets, Mic, Speaker
import network
import socket
import struct
import time

# ===================== EDIT ONLY THESE 3 LINES =====================
WIFI_SSID = "wifi"
WIFI_PASS = "wifipass"
SERVER_IP = "192.168.1.9"   # Your PC's IPv4 (from 2_ALLOW_FIREWALL_ADMIN.bat)
# ===================================================================

SERVER_PORT = 5005
SAMPLE_RATE = 16000
CHUNK_BYTES = 1024           # 512 samples * 2 bytes (16-bit PCM) = 32 ms per packet

M5.begin()
M5.Display.setRotation(3)
Widgets.fillScreen(0x000000)

lbl_status = Widgets.Label("Starting...", 8, 8, 1.0, 0xFFFF00, 0x000000, Widgets.FONTS.DejaVu12)
lbl_ip     = Widgets.Label("IP: --", 8, 30, 1.0, 0xFFFFFF, 0x000000, Widgets.FONTS.DejaVu12)
lbl_target = Widgets.Label("DST: %s:%d" % (SERVER_IP, SERVER_PORT), 8, 50, 1.0, 0xFFFFFF, 0x000000, Widgets.FONTS.DejaVu12)
lbl_pkts   = Widgets.Label("PKTS: 0", 8, 70, 1.0, 0x00FFFF, 0x000000, Widgets.FONTS.DejaVu12)
lbl_lvl    = Widgets.Label("LVL: 0", 8, 92, 1.0, 0x00FF00, 0x000000, Widgets.FONTS.DejaVu12)

wlan = network.WLAN(network.STA_IF)
wlan.active(True)
try:
    wlan.config(pm=wlan.PM_NONE)  # Disable Wi-Fi sleep for steady 24/7 streaming
except Exception:
    pass


def ensure_wifi():
    if wlan.isconnected():
        return True
    lbl_status.setColor(0xFFFF00, 0x000000)
    lbl_status.setText("Connecting WiFi...")
    try:
        wlan.connect(WIFI_SSID, WIFI_PASS)
    except Exception:
        pass
    for _ in range(30):
        if wlan.isconnected():
            lbl_status.setColor(0x00FF00, 0x000000)
            lbl_status.setText("STREAMING 24/7")
            lbl_ip.setText("IP: " + wlan.ifconfig()[0])
            return True
        time.sleep_ms(300)
    lbl_status.setColor(0xFF3333, 0x000000)
    lbl_status.setText("WIFI LOST - RETRY")
    return False


# Disable speaker (shares I2S bus with onboard SPM1423 PDM mic)
Speaker.end()
time.sleep_ms(50)

# Raw audio config (noise_filter_level=0 keeps propeller harmonics intact)
Mic.config(sample_rate=SAMPLE_RATE, noise_filter_level=0)
Mic.begin()

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
target_addr = (SERVER_IP, SERVER_PORT)

# Double-buffer for continuous zero-gap DMA capture
bufs = [bytearray(CHUNK_BYTES), bytearray(CHUNK_BYTES)]
active = 0
pkt_count = 0
last_ui = time.ticks_ms()

ensure_wifi()

# Start first DMA capture
Mic.record(bufs[active], SAMPLE_RATE, False)

while True:
    M5.update()

    if not wlan.isconnected():
        ensure_wifi()
        continue

    nxt = 1 - active

    # Queue next DMA buffer while current one finishes (2 = queue full)
    Mic.record(bufs[nxt], SAMPLE_RATE, False)
    while Mic.isRecording() > 1:
        time.sleep_ms(1)

    # Stream raw 16-bit signed PCM packet to PC server
    try:
        sock.sendto(bufs[active], target_addr)
        pkt_count += 1
    except OSError:
        pass

    # Refresh display every 1 second so screen drawing never drops audio frames
    now = time.ticks_ms()
    if time.ticks_diff(now, last_ui) >= 1000:
        peak = 0
        b = bufs[active]
        for i in range(0, CHUNK_BYTES, 32):
            v = abs(struct.unpack_from("<h", b, i)[0])
            if v > peak:
                peak = v
        lbl_pkts.setText("PKTS: %d" % pkt_count)
        lbl_lvl.setText("LVL: %d" % peak)
        last_ui = now

    active = nxt
