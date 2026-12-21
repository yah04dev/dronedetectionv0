# Multi-Node Solar Desert Architecture & Bill of Materials Supplement

Supplement for *Low-Cost Acoustic Drone Detection with an ESP32-Class Sensor: Self-Noise Diagnosis, Group-Aware Evaluation, and Over-the-Air Results*.

> **Important engineering caveats:**
> 1. **Different microphone:** All over-the-air experiments in the paper were measured on an **M5StickC Plus 2** (ESP32-PICO-V3-02 + **SPM1423** PDM microphone). The proposed field node uses an **INMP441** I2S microphone and requires its own quiet-room self-noise audit before deployment.
> 2. **Unvalidated multi-node ESP-NOW load:** Espressif's ~214 kbps open-environment benchmark is a one-to-one measurement and does not yet prove that three simultaneous transmitting nodes can sustain 192 kbps aggregate ADPCM payload (3 × 64 kbps) on a single channel without packet loss. Simultaneous-load, packet-loss, and link-margin field tests remain future work.
> 3. **Estimated detection radii:** The 50 m and 100 m coverage circles used in corridor and perimeter-ring layouts are planning estimates derived from prior literature, not experimentally measured outdoor detection radii for this hardware.

## Proposed 10-Node Topology

- **Sensor nodes (10×):** ESP32-S3 + INMP441 I2S microphone + solar LiFePO4 power pack. Performs local energy/RMS gating and 4-bit IMA-ADPCM compression (256 kbps PCM16 → 64 kbps) before forwarding over ESP-NOW.
- **Relay bridges (4×):** Solar-powered ESP32 relays extending perimeter / corridor reach.
- **Central gateway (1×):** Receives ESP-NOW frames and forwards streams to the host running `DroneCNN` v3 (324,097 parameters; < 2 ms/window CPU inference).

## Itemized Estimated Bill of Materials (~$710 Total)

| Subsystem | Qty | Est. Unit Cost (USD) | Subtotal (USD) | Notes |
|---|---:|---:|---:|---|
| Acoustic sensor node (ESP32-S3, INMP441 mic, 5 W solar panel, MPPT/charger, LiFePO4 cell, IP65 enclosure + acoustic membrane) | 10 | $53 | $530 | ~$53/node target |
| ESP-NOW solar relay bridges | 4 | $30 | $120 | Outdoor weatherproof housing |
| Gateway receiver + directional antenna | 1 | $60 | $60 | Connects to host inference PC / SBC |
| **Estimated Total** | **15** | — | **~$710** | Excludes host PC & shipping |
