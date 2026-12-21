# Real-Time UDP Receiver & Front-End Server

Place your live UDP receiver / FastAPI WebSocket dashboard (`server.py`) in this folder before pushing to GitHub.

**Real-time front-end pipeline (matching Paper Sec. III-D):**
1. Receive 16 kHz mono PCM16 frames on UDP port `5005` into a 1.0 s ring buffer (250 ms hop).
2. Subtract DC offset and apply `-48.0 dBFS` RMS energy gate.
3. Apply zero-phase 256 Hz IIR notch filter (`Q = 30`).
4. Run `DroneCNN` v3 (`model.py`) loaded with `drone_cnn_v3.pt`.
5. Smooth probabilities with a **causal** 3-window median filter and compare against the validation-calibrated alert threshold loaded from `drone_cnn_v3_meta.json`.
