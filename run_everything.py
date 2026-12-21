#!/usr/bin/env python3
"""
run_everything.py — End-to-End Paper Pipeline Orchestrator
1. Verifies leak-free safeguards in train_v3_final1.py
2. Retrains DroneCNN v3 (or loads existing drone_cnn_v3.pt with --skip-train)
3. Scores Over-the-Air WAVs (T-01..T-08 -> Paper Table III)
4. Runs full Table II ablations via run_dronecnn_ablation_continuation.py
5. Generates Paper Tables II & III summary PDF (dynamic validation thresholds)
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
import numpy as np
import soundfile as sf
import torch
from scipy.signal import filtfilt, iirnotch

from model import CLIP_SAMPLES, SAMPLE_RATE, DroneCNN, resolve_model_path

HERE = Path(__file__).resolve().parent
OUT_ROOT = HERE / "paper_eval_results_v3"
RAW_WAV_DIR = (
    OUT_ROOT / "raw_wavs"
    if (OUT_ROOT / "raw_wavs").exists()
    else (HERE / "paper_eval_results_v2" / "raw_wavs")
)
GRAPHS_DIR = OUT_ROOT / "graphs"
STATE_JSON = OUT_ROOT / "eval_state.json"
PDF_PATH = OUT_ROOT / "Paper_Tables_II_III_Final.pdf"

THR_OPT = 0.72    # Overwritten dynamically from drone_cnn_v3_meta.json
THR_ALERT = 0.59  # Overwritten dynamically from drone_cnn_v3_meta.json
RMS_GATE_DBFS = -48.0
NOTCH_HZ = 256.0
NOTCH_Q = 30.0
HOP_SAMPLES = int(SAMPLE_RATE * 0.25)  # 250 ms hop
EDGE_TRIM_SEC = 0.50

NOTCH_B, NOTCH_A = iirnotch(NOTCH_HZ, NOTCH_Q, fs=SAMPLE_RATE)


def log(msg: str):
    print(msg, flush=True)


def load_thresholds():
    global THR_OPT, THR_ALERT
    meta_path = HERE / "drone_cnn_v3_meta.json"
    if meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        THR_OPT = float(meta.get("optimal_f1_threshold", THR_OPT))
        THR_ALERT = float(meta.get("low_far_alert_threshold", THR_ALERT))
        log(f"[META] Loaded thresholds from {meta_path.name}: Alert={THR_ALERT:.2f}, Opt-F1={THR_OPT:.2f}")
    else:
        log(f"[META] {meta_path.name} not found; using defaults Alert={THR_ALERT:.2f}, Opt-F1={THR_OPT:.2f}")


def preflight(require_dataset: bool = True):
    log("=" * 72)
    log("STEP 0: PREFLIGHT CHECKS")
    log("=" * 72)

    script_path = HERE / "train_v3_final1.py"
    if not script_path.exists():
        log("[FATAL] train_v3_final1.py not found!")
        sys.exit(1)

    content = script_path.read_text(encoding="utf-8")
    if "LEAK FIX" not in content and "train-only hard negatives" not in content and "train_items" not in content:
        log("[FATAL] train_v3_final1.py does not appear to contain the leak-free split fix!")
        sys.exit(1)
    log("[OK] train_v3_final1.py verified.")

    if require_dataset:
        ds_dir = HERE / "datasets_v3"
        if not ds_dir.exists():
            log("[FATAL] datasets_v3/ folder not found! Build corpus or pass --skip-train / --report-only.")
            sys.exit(1)
        subs = [p.name for p in ds_dir.iterdir() if p.is_dir()]
        if not any("kaggle" in s and s.startswith("drone") for s in subs):
            log("[FATAL] drone_kaggle folder missing in datasets_v3/!")
            sys.exit(1)
        log(f"[OK] datasets_v3/ looks valid ({len(subs)} category folders).")


def retrain(epochs: int = 30):
    log("\n" + "=" * 72)
    log("STEP 1: RETRAINING DRONECNN V3 (Leak-Free Split)")
    log("=" * 72)
    res = subprocess.run(
        [sys.executable, "train_v3_final1.py", "--epochs", str(epochs)],
        cwd=HERE,
        text=True,
    )
    if res.returncode != 0:
        log("[FATAL] Training failed!")
        sys.exit(res.returncode)
    load_thresholds()


def _wilson_ci(k: int, n: int, z: float = 1.96):
    if n <= 0:
        return 0.0, 0.0
    p = k / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2.0 * n)) / denom
    half = (z * np.sqrt((p * (1.0 - p) + z * z / (4.0 * n)) / n)) / denom
    return round(max(0.0, center - half) * 100.0, 2), round(min(1.0, center + half) * 100.0, 2)


@torch.no_grad()
def evaluate_ota_wav(wav: np.ndarray, model: torch.nn.Module, device: torch.device, trim_edges: bool = True) -> dict:
    """Scores a continuous OTA WAV using the paper front end (-48 dBFS gate, 256 Hz notch, causal median-3)."""
    if wav.ndim > 1:
        wav = wav.mean(axis=1)
    wav = wav.astype(np.float32)

    if trim_edges and len(wav) > int((2 * EDGE_TRIM_SEC + 2.0) * SAMPLE_RATE):
        edge = int(EDGE_TRIM_SEC * SAMPLE_RATE)
        wav = wav[edge:-edge]

    n_samples = len(wav)
    if n_samples < CLIP_SAMPLES:
        wav = np.pad(wav, (0, CLIP_SAMPLES - n_samples))
        n_samples = len(wav)

    starts = list(range(0, n_samples - CLIP_SAMPLES + 1, HOP_SAMPLES))
    raw_probs, rms_list, gated_flags = [], [], []
    batch_wavs, batch_idx = [], []

    for idx, s in enumerate(starts):
        seg = wav[s : s + CLIP_SAMPLES].copy()
        seg -= float(np.mean(seg))
        rms = float(np.sqrt(np.mean(seg * seg)) + 1e-12)
        rms_db = float(20.0 * np.log10(rms))
        rms_list.append(rms_db)

        if rms_db < RMS_GATE_DBFS:
            gated_flags.append(True)
            raw_probs.append(0.0)
        else:
            gated_flags.append(False)
            raw_probs.append(None)
            seg_f = filtfilt(NOTCH_B, NOTCH_A, seg).astype(np.float32)
            batch_wavs.append(seg_f)
            batch_idx.append(idx)

    model.eval()
    for i in range(0, len(batch_wavs), 64):
        chunk = np.stack(batch_wavs[i : i + 64])
        t = torch.from_numpy(chunk).to(device)
        p = torch.sigmoid(model(t, apply_spec_aug=False)).cpu().numpy()
        for j, val in enumerate(p):
            raw_probs[batch_idx[i + j]] = float(val)

    raw_arr = np.array(raw_probs, dtype=np.float32)
    # Causal 3-window median smoother
    final_probs = np.zeros_like(raw_arr)
    for i in range(len(raw_arr)):
        w = raw_arr[max(0, i - 2) : i + 1]
        final_probs[i] = float(np.median(w))

    n = len(final_probs)
    gated_count = int(sum(gated_flags))
    alerts_al = int(np.sum(final_probs >= THR_ALERT))
    alerts_op = int(np.sum(final_probs >= THR_OPT))
    rate_al = (alerts_al / max(1, n)) * 100.0
    rate_op = (alerts_op / max(1, n)) * 100.0

    # Keep legacy keys (alerts_054/rate_054/alerts_062/rate_062) for JSON compatibility
    # while storing dynamic thresholds in state["thresholds"].
    return {
        "n": n,
        "rms_mean": float(np.mean(rms_list)) if rms_list else -99.0,
        "rms_median": float(np.median(rms_list)) if rms_list else -99.0,
        "gated_count": gated_count,
        "gated_pct": (gated_count / max(1, n)) * 100.0,
        "alerts_054": alerts_al,
        "rate_054": rate_al,
        "ci_054": list(_wilson_ci(alerts_al, n)),
        "alerts_062": alerts_op,
        "rate_062": rate_op,
        "ci_062": list(_wilson_ci(alerts_op, n)),
    }


def run_ota_scoring(device: torch.device):
    log("\n" + "=" * 72)
    log("STEP 2: SCORING OVER-THE-AIR WAVs (Paper Table III)")
    log("=" * 72)

    ckpt = resolve_model_path(HERE)
    if not ckpt.exists():
        log(f"[SKIP] Model checkpoint not found at {ckpt}. Place drone_cnn_v3.pt in repo root.")
        return

    model = DroneCNN().to(device)
    model.load_state_dict(torch.load(ckpt, map_location=device, weights_only=True))
    model.eval()

    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    state = json.loads(STATE_JSON.read_text(encoding="utf-8")) if STATE_JSON.exists() else {}
    t4 = state.setdefault("table4", {})

    scenarios = {
        "T-01": "Quiet room (0 m)",
        "T-02": "Speech playback (0 m)",
        "T-03": "Music / broadcast (0 m)",
        "T-04": "Other negatives (0 m)",
        "T-05": "Drone, near (0.3-0.5 m)",
        "T-06": "Drone, mid (3 m)",
        "T-07": "Drone, far (8 m)",
        "T-08": "Drone + 2 voices (0.3-0.5 m)",
    }

    scored = 0
    for sid, title in scenarios.items():
        fp = RAW_WAV_DIR / f"{sid}.wav"
        if not fp.exists():
            log(f"  [SKIP] {sid} ({title}) not found in {RAW_WAV_DIR}")
            continue
        wav, _ = sf.read(str(fp), dtype="float32")
        res = evaluate_ota_wav(wav, model, device, trim_edges=(sid != "T-01"))
        t4[sid] = {"title": title, "full": res}
        scored += 1
        log(
            f"  [{sid}] {title:28s} | n={res['n']:4d} | Gated={res['gated_pct']:5.1f}% | "
            f"Thr{THR_ALERT:.2f}={res['rate_054']:.2f}% | Thr{THR_OPT:.2f}={res['rate_062']:.2f}%"
        )

    state["table4"] = t4
    state["thresholds"] = {"opt": THR_OPT, "alert": THR_ALERT}
    STATE_JSON.write_text(json.dumps(state, indent=2), encoding="utf-8")
    log(f"[OK] Scored {scored} OTA WAV file(s) -> {STATE_JSON}")


def run_ablations(ablation_epochs: int = 20, skip_train_ablations: bool = False):
    log("\n" + "=" * 72)
    log("STEP 3: RUNNING FULL ABLATIONS (Paper Table II)")
    log("=" * 72)
    cmd = [
        sys.executable,
        "run_dronecnn_ablation_continuation.py",
        "--mode",
        "ablations",
        "--ablation-epochs",
        str(ablation_epochs),
    ]
    if skip_train_ablations:
        cmd.append("--skip-train-ablations")
    res = subprocess.run(cmd, cwd=HERE, text=True)
    if res.returncode != 0:
        log("[FATAL] Ablation harness failed!")
        sys.exit(res.returncode)


def generate_pdf():
    log("\n" + "=" * 72)
    log("STEP 4: GENERATING PAPER TABLES II & III PDF REPORT")
    log("=" * 72)

    if not STATE_JSON.exists():
        log(f"[FATAL] {STATE_JSON} not found. Run OTA/ablation steps or restore saved eval_state.json.")
        sys.exit(1)

    state = json.loads(STATE_JSON.read_text(encoding="utf-8"))
    thr_state = state.get("thresholds", {})
    thr_al = float(thr_state.get("alert", THR_ALERT))
    thr_op = float(thr_state.get("opt", THR_OPT))

    t3 = state.get("table3", {})
    t4 = state.get("table4", {})

    GRAPHS_DIR.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.family": "serif", "font.size": 9})

    with PdfPages(str(PDF_PATH)) as pdf:
        # --- PAGE 1: PAPER TABLE III (Over-the-Air Results) ---
        fig = plt.figure(figsize=(11.0, 8.0), dpi=200)
        fig.text(0.04, 0.94, "TABLE III: OVER-THE-AIR RESULTS (M5StickC Plus 2, 16 kHz UDP)", fontsize=13, fontweight="bold")
        fig.text(0.04, 0.90, f"Validation-Calibrated Thresholds: Low-FAR Alert={thr_al:.2f} | Opt-F1={thr_op:.2f}", fontsize=9, color="#475569")

        order_ota = [
            ("T-01", "Quiet room (no playback)", "—"),
            ("T-02", "Speech playback", "0.3–0.5 m"),
            ("T-03", "Music / broadcast", "0.3–0.5 m"),
            ("T-04", "Other negatives", "0.3–0.5 m"),
            ("T-05", "Drone playback, near", "0.3–0.5 m"),
            ("T-06", "Drone playback, mid", "3 m"),
            ("T-07", "Drone playback, far", "8 m"),
            ("T-08", "Drone + 2 voices", "0.3–0.5 m"),
        ]

        rows = []
        for sid, name, dist in order_ota:
            if sid in t4:
                d = t4[sid]["full"]
                rows.append([
                    sid, name, dist, str(d["n"]), f"{d['rms_mean']:.1f}",
                    f"{d['gated_pct']:.1f}%",
                    str(d["alerts_054"]), f"{d['rate_054']:.2f}%",
                    str(d["alerts_062"]), f"{d['rate_062']:.2f}%",
                ])
            else:
                rows.append([sid, name, dist, "-", "-", "-", "-", "-", "-", "-"])

        ax = fig.add_axes([0.04, 0.12, 0.92, 0.72])
        ax.axis("off")
        tb = ax.table(
            cellText=rows,
            colLabels=[
                "ID", "Scenario", "Dist.", "n", "RMS", "Gated",
                f"Alerts ({thr_al:.2f})", f"Rate ({thr_al:.2f})",
                f"Alerts ({thr_op:.2f})", f"Rate ({thr_op:.2f})",
            ],
            loc="center", cellLoc="center", bbox=[0, 0, 1, 1],
        )
        tb.auto_set_font_size(False)
        tb.set_fontsize(8.0)
        pdf.savefig(fig)
        plt.close(fig)

        # --- PAGE 2: PAPER TABLE II (Ablations) ---
        fig = plt.figure(figsize=(11.0, 8.0), dpi=200)
        n_test = state.get("offline_test_n", "?")
        fig.text(0.04, 0.94, f"TABLE II: ABLATION STUDY (Offline Test n={n_test} @ Thr={thr_al:.2f} & Pooled OTA FAR)", fontsize=12.5, fontweight="bold")

        order_abl = [
            "DroneCNN v3 (full)",
            "w/o delta channel",
            "GAP, no temporal stats",
            "w/o 256 Hz hum injection",
            "w/o RMS gate + notch (median on)",
            "w/o gate + notch + median (raw)",
            "ADPCM round-trip input",
            "Baseline CNN, merged data",
        ]

        rows_abl = []
        for v in order_abl:
            d = t3.get(v, {})
            auc_s = f"{d['auc']:.4f}" if isinstance(d.get("auc"), (int, float)) else "—"
            rf_s = (
                f"{d['rec']:.1f} / {d['far']:.2f}"
                if isinstance(d.get("rec"), (int, float)) and isinstance(d.get("far"), (int, float))
                else "—"
            )
            ota_al = f"{d['ota_far_054']:.2f}%" if isinstance(d.get("ota_far_054"), (int, float)) else "—"
            ota_op = f"{d['ota_far_062']:.2f}%" if isinstance(d.get("ota_far_062"), (int, float)) else "—"
            rows_abl.append([v, auc_s, rf_s, ota_al, ota_op])

        ax2 = fig.add_axes([0.04, 0.12, 0.92, 0.72])
        ax2.axis("off")
        tb2 = ax2.table(
            cellText=rows_abl,
            colLabels=[
                "Variant", "Offline AUC", "Offline Rec./FAR (%)",
                f"OTA FAR @ {thr_al:.2f}", f"OTA FAR @ {thr_op:.2f}",
            ],
            loc="center", cellLoc="center", bbox=[0, 0, 1, 1],
        )
        tb2.auto_set_font_size(False)
        tb2.set_fontsize(8.5)
        pdf.savefig(fig)
        plt.close(fig)

    log(f"[OK] Final PDF saved to: {PDF_PATH}")


def main():
    parser = argparse.ArgumentParser(description="End-to-end DroneCNN v3 evaluation orchestrator")
    parser.add_argument("--skip-train", action="store_true", help="Skip retraining and use existing drone_cnn_v3.pt")
    parser.add_argument("--skip-ota", action="store_true", help="Skip re-scoring OTA WAVs")
    parser.add_argument("--skip-ablations", action="store_true", help="Skip Table II ablation harness")
    parser.add_argument("--skip-train-ablations", action="store_true", help="Load existing ablation checkpoints instead of retraining")
    parser.add_argument("--report-only", action="store_true", help="Only regenerate PDF from saved eval_state.json")
    parser.add_argument("--epochs", type=int, default=30, help="Epochs for main DroneCNN v3 training")
    parser.add_argument("--ablation-epochs", type=int, default=20, help="Epochs for ablation variants")
    args = parser.parse_args()

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    log(f"[INIT] Device: {device.type.upper()} | Output: {OUT_ROOT}")

    load_thresholds()
    if args.report_only:
        generate_pdf()
        return

    need_ds = (not args.skip_train) or (not args.skip_ablations)
    preflight(require_dataset=need_ds)

    if not args.skip_train:
        retrain(epochs=args.epochs)
    else:
        log("[SKIP] Training skipped (--skip-train).")

    if not args.skip_ota:
        run_ota_scoring(device)
    else:
        log("[SKIP] OTA scoring skipped (--skip-ota).")

    if not args.skip_ablations:
        run_ablations(ablation_epochs=args.ablation_epochs, skip_train_ablations=args.skip_train_ablations)
    else:
        log("[SKIP] Ablations skipped (--skip-ablations).")

    generate_pdf()
    log("[DONE] Pipeline complete.")


if __name__ == "__main__":
    main()
