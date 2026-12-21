# Real-Time UDP Receiver & Front-End Server

Place your live UDP receiver / FastAPI WebSocket dashboard (`server.py`) in this folder before pushing to GitHub.

**Real-time front-end pipeline (matching Paper Sec. III-D & Fig. 1):**
1. Receive 16 kHz mono PCM16 frames on UDP port `5005` into a 1.0 s ring buffer evaluated every 250 ms.
2. Subtract DC offset and apply `-48.0 dBFS` RMS energy gate (outputs 0.0 below threshold).
3. Apply zero-phase 256 Hz IIR notch filter (`Q = 30`).
4. Run `DroneCNN` v3 (`model.py`) with `resolve_model_path()` (`drone_cnn_v3.pt`).
5. Smooth probabilities with a **causal** 3-window median filter (alert requires 2 of 3 consecutive windows above threshold) using the validation-calibrated alert threshold from `drone_cnn_v3_meta.json`, and log confirmed detections with a 5 s cooldown.
