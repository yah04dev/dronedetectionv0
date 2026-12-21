# DroneCNN v3 — Low-Cost Acoustic Drone Detection with an ESP32-Class Sensor

Companion repository for:
> **Low-Cost Acoustic Drone Detection with an ESP32-Class Sensor: Self-Noise Diagnosis, Group-Aware Evaluation, and Over-the-Air Results**  
> Yahia Abdeldjallil Benamrouche and Bassem Bensid  
> Abdelhamid Mehri University – Constantine 2, Constantine, Algeria

---

## Repository Structure

```text
dronedetectionv3/
├── DroneCNN_v3_paper_pipeline.ipynb      # End-to-end companion notebook (Tables I–IV, Fig. 2)
├── model.py                              # DroneCNN v3 architecture (324,097 params, ~1.25 MB FP32)
├── train_v3_final1.py                    # Leak-free training, val-only calibration & manifest export
├── run_dronecnn_ablation_continuation.py # Full Table III ablation harness + Table IV OTA scoring
├── run_everything.py                     # End-to-end orchestrator (audit, OTA, ablations)
├── docs/
│   └── multi_node_design.md              # Proposed 10-node solar desert architecture & ~$710 BOM
├── firmware/
│   └── README.md                         # M5StickC Plus 2 UDP streaming spec (place .ino here)
├── server/
│   └── README.md                         # Real-time UDP receiver & front-end spec (place server.py here)
├── requirements.txt
├── .gitignore
└── LICENSE
```

## Key Methodological & Reproducibility Safeguards

1. **Interval-Disjoint ITU ARIS Lab Validation (`groups.json`):** Uses the official interval-disjoint test split (`split_interval_disjoint.json`) **and** maps ITU training/validation clips using `groups.json` recording-interval IDs so 50%-overlapping 1 s clips cannot straddle Train and Validation.
2. **Post-Split Synthetic Mixes (`no_drone_ads_mix`):** In the companion notebook, speech+music hard negatives are synthesized strictly *after* splitting (within Train, Val, and Test separately) with parent recording IDs recorded in `split_manifest_v3.json`.
3. **Train-Only Background Noise Pool:** Background mixing clips are drawn exclusively from `train_items` with automated group-overlap assertions across Train, Validation, Test, and `noise_pool`.
4. **Validation-Only Threshold Calibration:** Both operating thresholds (`optimal_f1_threshold` and `low_far_alert_threshold`) are calibrated strictly on Validation and persisted to `drone_cnn_v3_meta.json` (no hardcoded stale thresholds).
5. **Original vs. Reconstructed Artefacts:**
   - **Included code:** Original model (`model.py`), patched training/ablation scripts (`train_v3_final1.py`, `run_dronecnn_ablation_continuation.py`, `run_everything.py`), and the reproducible companion notebook (`DroneCNN_v3_paper_pipeline.ipynb`, whose Section 3 corpus builder is reconstructed from the paper specification).
   - **Local artefacts to add before final release (if sharing weights/recordings):**
     - `drone_cnn_v3.pt` (~1.25 MB FP32 checkpoint — fits directly in Git without LFS)
     - `drone_cnn_v3_meta.json`, `split_manifest_v3.json`, `ablation_split_manifest_v3.json`
     - `training_results_v3/test_predictions_v3.csv`
     - `paper_eval_results_v3/eval_state.json` and archived OTA recordings `raw_wavs/T-01.wav` … `T-08.wav`
     - Sanitized ESP32 firmware in `firmware/` (with placeholder Wi-Fi SSID/password) and `server/server.py`.

## Hardware Summary & Limitations

- **Experimental prototype:** M5StickC Plus 2 (**ESP32-PICO-V3-02**, **SPM1423** PDM microphone), streaming 16 kHz mono PCM16 over Wi-Fi UDP (port 5005) to a host running a -48 dBFS RMS gate, zero-phase 256 Hz notch filter (`Q = 30`), and causal 3-window median smoother.
- **256 Hz self-noise finding:** A narrowband 256 Hz tone was observed in the sensor's quiet-room recording (`T-01.wav`) and associated with most false positives in the initial audit.
- **Per-window OTA metrics:** Over-the-air metrics are evaluated over overlapping 1.0 s windows (250 ms hop); triggered window counts are therefore window-level alerts rather than independent events.
- **Single-session ITU caveat:** Although the ITU ARIS Lab test set is interval-disjoint, all clips originate from a single continuous 3.12-hour recording session.
- **Proposed 10-node deployment:** Uses an **INMP441** I2S microphone rather than the SPM1423 and requires an independent self-noise audit and multi-node ESP-NOW contention test prior to field deployment (see `docs/multi_node_design.md`).

## Public Datasets

Download the public corpora separately (raw third-party audio is not redistributed here):
- **ITU ARIS Lab Acoustic Drone Dataset (v1.0.0):** Hugging Face `imm61/itu-aris-lab-acoustic-drone-dataset` — DOI: `10.5281/zenodo.22682339` (downloaded automatically via `huggingface_hub`).
- **Kaggle Drone Sound Audio Detection:** `amineipad/drone-sound-audio-detection`
- **Negatives:** LibriSpeech, FLEURS (Arabic/French), FMA, GTZAN, UrbanSound8K, ESC-50.

## Quickstart

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

- **Train & export split manifest + calibrated metadata:**
  ```bash
  python train_v3_final1.py
  ```
- **Run full Table III ablations + Table IV OTA scoring:**
  ```bash
  python run_dronecnn_ablation_continuation.py
  ```
- **Inspect or reproduce via notebook:**
  Open `DroneCNN_v3_paper_pipeline.ipynb` in JupyterLab / VS Code. Leave `RUN_* = False` to regenerate Tables I–IV directly from saved CSV/JSON artefacts, or toggle flags to re-run individual stages.

## License

MIT License — see `LICENSE`.
