# DroneCNN v3 — Low-Cost Acoustic Drone Detection with an ESP32-Class Sensor

Companion repository for:
> **Low-Cost Acoustic Drone Detection with an ESP32-Class Sensor: Self-Noise Diagnosis, Group-Aware Evaluation, and Over-the-Air Results**  
> Yahia Abdeldjallil Benamrouche and Bassem Bensid  
> Abdelhamid Mehri University – Constantine 2, Constantine, Algeria

---

## Repository Structure

```text
dronedetectionv3/
├── DroneCNN_v3_paper_pipeline.ipynb        # End-to-end companion notebook (Tables I–III, Fig. 2)
├── model.py                                # DroneCNN v3 (324,097 params, ~1.25 MB FP32) + weight resolver
├── train_v3_final1.py                      # Leak-free training, val-only calibration & manifest export
├── run_dronecnn_ablation_continuation.py   # Table III ablation harness + Table II OTA scoring
├── run_everything.py                       # End-to-end orchestrator (retrain, OTA, ablations, PDF report)
├── plot_fig2_self_noise.py                 # Standalone Fig. 2 script (quiet-room spectrogram + 256 Hz PSD)
├── drone_cnn_v3_meta.json                  # Validation-calibrated thresholds & unseen-test summary
├── training_results_v3/
│   └── test_predictions_v3.csv             # Per-clip unseen-test predictions (n = 4,668)
├── paper_eval_results_v3/
│   ├── raw_wavs/                           # Archived OTA recordings T-01 … T-08 (Table II, Fig. 2)
│   └── eval_state.json                     # Saved Table III ablation & Table II OTA metrics (internal keys *_054/*_062 = alert/opt-F1 thresholds 0.59/0.72)
├── multi_node_design.md                    # Proposed 10-node solar desert architecture & ~$710 BOM (Sec. V)
├── drone_cnn.pt                            # Trained DroneCNN v3 weights (FP32)
├── firmware/
│   └── uiflow2_m5stick_c+2_code.py         # M5StickC Plus 2 UIFlow2 sketch: 16 kHz PCM16 over UDP :5005
├── server/
│   ├── server.py                           # Live UDP receiver + FastAPI/WebSocket dashboard (gate, notch, median of 3)
│   └── index.html
├── requirements.txt
├── .gitignore
└── LICENSE
```

## Mapping to Paper Tables & Figures

| Paper Artefact | Description | Reproduction Command / Notebook Section |
|---|---|---|
| **Fig. 2** | M5StickC Plus 2 quiet-room self-noise spectrogram & 256 Hz notch PSD (`T-01.wav`) | `python plot_fig2_self_noise.py` or Notebook **§10** |
| **Table I** | Per-category unseen offline test Recall / FAR (n = 4,668) | Notebook **§7b** (runs directly from `training_results_v3/test_predictions_v3.csv`) |
| **Table II** | Over-the-air M5StickC Plus 2 evaluation (scenarios `T-01`–`T-08`) | `python run_everything.py --skip-train --skip-ablations` or Notebook **§8c** |
| **Table III** | Merged-corpus architecture, augmentation, codec & front-end ablations | `python run_dronecnn_ablation_continuation.py --mode ablations` or Notebook **§9b** |
| **Sec. V / Figs. 3–4** | 10-node solar desert architecture, coverage layouts & ~$710 BOM | `multi_node_design.md` |

## Snapshot Note: Paper Manuscript vs. Bundled Leak-Fixed Artefacts

This repository bundles the **post-audit leak-fixed rerun artefacts** (`drone_cnn_v3_meta.json`, `training_results_v3/test_predictions_v3.csv`, `paper_eval_results_v3/eval_state.json`) so all quick-audit cells in `DroneCNN_v3_paper_pipeline.ipynb` and `run_everything.py --report-only` run out of the box without raw audio:

| Snapshot | Unseen Test `n` | Calibrated Thresholds (Alert / Opt-F1) | Offline ROC-AUC | Offline Acc. (Alert / Opt) | Pooled OTA FAR (729 neg. windows) |
|---|---:|---|---:|---|---|
| **Manuscript v1 (`paper-v1.pdf`)** | 2,887 | `0.54` / `0.62` | `0.9934` | `95.88%` / `94.70%` | `0.96%` (7/729) / `0.82%` (6/729) |
| **Bundled leak-fixed rerun** *(adds Al-Emadi + train-only noise pool + expanded Kaggle unknown)* | 4,668 | `0.59` / `0.72` | `0.9967` | `97.51%` / `97.37%` | `0.69%` (5/729) / `0.27%` (2/729) |

All scripts dynamically read `optimal_f1_threshold` and `low_far_alert_threshold` from `drone_cnn_v3_meta.json` rather than hardcoding thresholds.

## Key Methodological & Reproducibility Safeguards

1. **Interval-Disjoint ITU ARIS Lab Validation (`groups.json`):** Uses the official interval-disjoint test split (`split_interval_disjoint.json`) and groups ITU train/validation clips by recording interval so 50%-overlapping 1 s windows cannot straddle Train and Validation.
2. **Train-Only Background Mixing Pool:** Hard-negative background clips mixed behind training drones are drawn strictly from `train_items`, with automated group-overlap assertions across Train, Validation, and Test.
3. **Post-Split Synthetic Mixes (`no_drone_ads_mix`):** In the companion notebook, speech+music hard negatives are synthesized strictly *after* splitting with parent IDs recorded in `split_manifest_v3.json`.
4. **Validation-Only Threshold Calibration:** Both operating thresholds are calibrated strictly on Validation (`low_far_alert_threshold` = lowest threshold with Val FAR ≤ 2.0%; `optimal_f1_threshold` = highest Val F1) and persisted to `drone_cnn_v3_meta.json`.

## Public Datasets

Raw third-party audio is not redistributed here. Download the public corpora separately to rebuild `datasets_v3/`:

- **ITU ARIS Lab Acoustic Drone Dataset (v1.0.0):** Hugging Face [`imm61/itu-aris-lab-acoustic-drone-dataset`](https://huggingface.co/datasets/imm61/itu-aris-lab-acoustic-drone-dataset) (downloaded automatically via `huggingface_hub`)
- **Kaggle Binary Drone Audio Detection:** [`amineipad/drone-sound-audio-detection`](https://www.kaggle.com/datasets/amineipad/drone-sound-audio-detection) (paper Ref. [20])
- **Public YouTube drone recordings (paper Ref. [21]):**
  - `https://youtu.be/gA7-gb7l3Fc`
  - `https://youtu.be/DUTQkbuzxtk`
  - `https://youtu.be/t4FoCnVLgag`
  - `https://youtu.be/QO91wfmHPMo`
- **Al-Emadi Drone Audio Dataset** (included in the expanded leak-fixed split)
- **Negative corpora:** LibriSpeech, FLEURS (Arabic/French), FMA, GTZAN, UrbanSound8K, ESC-50.

## Notes

- Sec. 3 of the notebook (corpus build: slicing, quality filter, SHA-1 dedup, synthetic hum) is a reconstruction of the original preprocessing from the paper's specification; raw third-party audio is not redistributed.
- `eval_state.json` / `report_summary.txt` per-source ITU recall (92.9% / 88.0%) comes from the ablation harness's own offline split (Table III), not from the main unseen test set of Table I (94.5% / 90.1%).
- OTA scoring trims 0.5 s at each end of the playback recordings (T-02 … T-08) before windowing.

## Quickstart

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

- **Quick audit without raw audio (regenerates PDF from bundled `eval_state.json`):**
  ```bash
  python run_everything.py --report-only
  ```
- **Inspect Tables I–III in Jupyter without raw audio:**
  Open `DroneCNN_v3_paper_pipeline.ipynb` and run all cells with the default `RUN_* = False` flags.
- **Full retraining (requires `datasets_v3/`):**
  ```bash
  python train_v3_final1.py --epochs 30
  ```
- **Run Table II ablations + Table III OTA report:**
  ```bash
  python run_dronecnn_ablation_continuation.py --mode ablations
  ```
- **Reproduce Fig. 2 (requires `T-01.wav`):**
  ```bash
  python plot_fig2_self_noise.py --wav paper_eval_results_v3/raw_wavs/T-01.wav
  ```

## Citation

```bibtex
@misc{benamrouche2026dronecnnv3,
  author       = {Yahia Abdeldjallil Benamrouche and Bassem Bensid},
  title        = {Low-Cost Acoustic Drone Detection with an ESP32-Class Sensor: Self-Noise Diagnosis, Group-Aware Evaluation, and Over-the-Air Results},
  year         = {2026},
  howpublished = {GitHub repository},
  url          = {https://github.com/yah04dev/dronedetectionv3}
}
```

## License

MIT License — see `LICENSE`.
