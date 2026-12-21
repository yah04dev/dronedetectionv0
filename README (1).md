# ESP32 / M5StickC Plus 2 UDP Audio Streaming Firmware

Place your sanitized Arduino / PlatformIO sketch (e.g., `m5stickc_plus2_udp_mic.ino`) in this folder before pushing to GitHub.

**Protocol specification (matching Paper Sec. III-A & III-D):**
- **Hardware:** M5StickC Plus 2 (`ESP32-PICO-V3-02`, **SPM1423** PDM microphone)
- **Format:** 16 kHz, mono, 16-bit signed PCM (`PCM_16`, little-endian)
- **Transport:** Raw UDP frames sent continuously to `<SERVER_IP>:5005`
- **Security check before committing:** Replace your real Wi-Fi SSID, password, and LAN IP with placeholders (`YOUR_WIFI_SSID`, `YOUR_WIFI_PASSWORD`, `192.168.1.100`).
