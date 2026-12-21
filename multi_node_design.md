# Multi-Node Solar Desert Architecture & Bill of Materials Supplement

Design supplement for *Low-Cost Acoustic Drone Detection with an ESP32-Class Sensor: Self-Noise Diagnosis, Group-Disjoint Evaluation, and Over-the-Air Results* (Sec. V, Figs. 3–4).

> **Engineering Caveats (Design Estimates Only — Not Field-Measured)**
> 1. **Different microphone:** All over-the-air measurements in the paper used an **M5StickC Plus 2** (`ESP32-PICO-V3-02` + **SPM1423** PDM microphone). The proposed field node uses a bare **ESP32** module with an **INMP441** I2S microphone and an LC power-rail filter. An independent quiet-room self-noise audit and notch-frequency check are mandatory before reusing `DroneCNN v3` or the `-48 dBFS` / `256 Hz` front end.
> 2. **Unvalidated multi-node ESP-NOW contention:** Espressif measured ~214 kbps one-to-one in open air [28], leaving only ~10% headroom for three simultaneous 64 kbps IMA-ADPCM senders (192 kbps) on channels 1 and 6. Simultaneous-load packet loss, AES-128 overhead, and channel 11/13 overlap remain to be validated experimentally.
> 3. **Unmeasured detection radii:** The 50 m (after Ghouli [12]) and 100 m (after VolAnti [13]) coverage radii are planning estimates, not measured outdoor ranges for this hardware or desert terrain.
> 4. **Physical-capture security:** Espressif advisory **AR2023-005** [29] documents EMFI bypasses of secure boot and flash encryption on certain ESP32 chips. Assume keys on a physically captured node are extractable; per-node AES-128 keys, monotonic replay counters, and cross-node voting limit blast radius but do not eliminate compromise risk.

---

## 1. End-to-End 4-Stage Architecture (Fig. 3)

| Stage | Components | Function & Data Rate |
|---|---|---|
| **1. Field Perimeter (10 stateless nodes)** | Bare ESP32 + INMP441 I2S mic + LC rail filter + external antenna | 16 kHz mono capture, local RMS gate, 4:1 IMA-ADPCM compression (256 → **64 kbps**), per-node **AES-128** encryption over ESP-NOW |
| **2. RF Bridges (4× USB receivers)** | 4× ESP32 modules on fixed Wi-Fi channels **1, 6, 11, 13** (3, 3, 2, 2 nodes) | Channel load: **192 kbps** (ch. 1: N01–N03; ch. 6: N04–N06) and **128 kbps** (ch. 11: N07–N08; ch. 13: N09–N10); forwarded over USB to gateway |
| **3. Central Gateway (1× SBC)** | Raspberry Pi | **(A)** ADPCM decode + replay-counter check → **(B)** RMS gate, audited notch filter, log-Mel + Δ → **(C)** batched `DroneCNN v3` inference → **(D)** causal median-of-3 + cross-node voting |
| **4. Alert Uplink** | LoRa or 4G modem | Alert-only telemetry (**<100 B**: node IDs, timestamp, confidence) to control center; no raw audio leaves the perimeter |

---

## 2. Node Enclosure & Solar Power Budget

- **Enclosure:** Sealed white aluminum housing with external RF antenna and acoustic vent/membrane for the INMP441 microphone.
- **Thermal shading:** **10–15 W solar panel** mounted directly above the enclosure as a sunshade.
- **Energy storage:** **12 V 7 Ah lead-acid battery** (**84 Wh** nominal; **42 Wh** usable at 50% depth-of-discharge).
- **Autonomy estimate:** At an estimated continuous draw of **0.8–1.0 W**, usable energy provides **~1.8–2.2 days** of autonomy without sun (high-temperature desert derating not yet evaluated).
- **Analog supply conditioning:** LC filter on the INMP441 supply rail to test attenuation of digital/RF-coupled narrowband tones (e.g., 256 Hz).

---

## 3. Planned Coverage Layouts (Fig. 4)

| Layout | Assumed 50 m Radius (after [12]) | Assumed 100 m Radius (after [13]) | Notes |
|---|---:|---:|---|
| **Border-corridor (Fig. 4)** | **7.2 ha** | **15.6 ha** | Linear perimeter along N01–N10 around central gateway |
| **Closed perimeter ring** | **7.9 ha** | **20.6 ha** | Surrounds a fixed outpost or facility |

Because inference runs solely on the Raspberry Pi gateway, the same stateless sensor deployment can be repurposed for other acoustic events (e.g., vehicles, generators, or gunfire [14]) by swapping the gateway classifier after dedicated data collection and over-the-air validation.

---

## 4. Itemized Estimated Bill of Materials (~$710 Total)

| Subsystem | Qty | Est. Unit (USD) | Subtotal (USD) | Key Parts Included |
|---|---:|---:|---:|---|
| Field acoustic node | 10 | ~$53 | ~$530 | Bare ESP32 module, INMP441 I2S mic, LC rail filter, external antenna, sealed white aluminum box, 10–15 W solar panel, solar charge controller, 12 V 7 Ah lead-acid battery, cabling & mounts |
| ESP32 USB-serial RF bridges | 4 | ~$12 | ~$48 | 4× ESP32 receiver boards + antennas + USB cables (channels 1, 6, 11, 13) |
| Central inference gateway & uplink | 1 | ~$132 | ~$132 | Raspberry Pi SBC, power supply/enclosure, SD card, USB hub, LoRa or 4G alert uplink module |
| **Estimated System Total** | **15** | — | **~$710** | Planning estimate; excludes shipping, masts, and field installation |
