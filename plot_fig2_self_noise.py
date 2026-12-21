#!/usr/bin/env python3
"""
plot_fig2_self_noise.py — Reproduces Fig. 2 of the paper:
M5StickC Plus 2 quiet-room self-noise spectrogram and Welch PSD
before and after the zero-phase 256 Hz IIR notch filter (Q = 30).
"""
import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
try:
    import soundfile as sf
except ImportError:
    sf = None
    from scipy.io import wavfile as _wavfile
from scipy.signal import filtfilt, iirnotch, spectrogram, welch


def main():
    parser = argparse.ArgumentParser(description="Plot Fig. 2: Sensor self-noise spectrogram & PSD")
    parser.add_argument(
        "--wav",
        type=Path,
        default=Path("paper_eval_results_v3/raw_wavs/T-01.wav"),
        help="Path to quiet-room recording T-01.wav",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("paper_eval_results_v3/graphs/fig2_self_noise.pdf"),
        help="Output figure path (.pdf or .png)",
    )
    parser.add_argument("--seconds", type=float, default=5.0, help="Duration displayed in spectrogram (s)")
    parser.add_argument("--notch-hz", type=float, default=256.0, help="Notch center frequency (Hz)")
    parser.add_argument("--notch-q", type=float, default=30.0, help="Notch quality factor Q")
    args = parser.parse_args()

    wav_path = args.wav
    if not wav_path.exists():
        fallback = Path("paper_eval_results_v2/raw_wavs/T-01.wav")
        if fallback.exists():
            wav_path = fallback
        else:
            raise FileNotFoundError(f"Quiet-room recording not found at {args.wav} or {fallback}")

    if sf is not None:
        wav, sr = sf.read(str(wav_path), dtype="float32")
    else:
        sr, raw = _wavfile.read(str(wav_path))
        if np.issubdtype(raw.dtype, np.integer):
            wav = raw.astype(np.float32) / float(np.iinfo(raw.dtype).max)
        else:
            wav = raw.astype(np.float32)
    if wav.ndim > 1:
        wav = wav.mean(axis=1)
    wav = wav - float(np.mean(wav))

    n_seg = min(len(wav), int(args.seconds * sr))
    seg = wav[:n_seg]

    b, a = iirnotch(args.notch_hz, args.notch_q, fs=sr)
    seg_notched = filtfilt(b, a, seg).astype(np.float32)

    f_sp, t_sp, sxx = spectrogram(seg, fs=sr, nperseg=1024, noverlap=768)
    f_psd, p_raw = welch(seg, fs=sr, nperseg=min(4096, len(seg)))
    _, p_not = welch(seg_notched, fs=sr, nperseg=min(4096, len(seg_notched)))

    plt.rcParams.update({"font.family": "serif", "font.size": 9})
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.5, 3.6), dpi=200)

    mask_sp = f_sp <= 1500.0
    pcm = ax1.pcolormesh(
        t_sp,
        f_sp[mask_sp],
        10.0 * np.log10(np.maximum(sxx[mask_sp], 1e-14)),
        shading="gouraud",
        cmap="magma",
    )
    ax1.axhline(args.notch_hz, color="cyan", linestyle="--", linewidth=1.0, label=f"{args.notch_hz:.0f} Hz")
    ax1.set_xlabel("Time (s)")
    ax1.set_ylabel("Frequency (Hz)")
    ax1.set_title(f"Quiet-Room Spectrogram ({wav_path.name}, {n_seg/sr:.1f} s)")
    ax1.legend(loc="upper right", fontsize=8)
    fig.colorbar(pcm, ax=ax1, label="Power (dB/Hz)")

    mask_psd = f_psd <= 1200.0
    ax2.plot(f_psd[mask_psd], 10.0 * np.log10(np.maximum(p_raw[mask_psd], 1e-14)), label="Raw sensor audio", linewidth=1.1)
    ax2.plot(
        f_psd[mask_psd],
        10.0 * np.log10(np.maximum(p_not[mask_psd], 1e-14)),
        label=f"After {args.notch_hz:.0f} Hz notch (Q={args.notch_q:.0f})",
        linewidth=1.1,
        alpha=0.9,
    )
    for h in (1, 2, 3):
        ax2.axvline(h * args.notch_hz, color="#64748B", linestyle=":", linewidth=0.8)
    ax2.set_xlabel("Frequency (Hz)")
    ax2.set_ylabel("PSD (dB/Hz)")
    ax2.set_title("Power Spectral Density (Raw vs. Notched)")
    ax2.grid(alpha=0.25)
    ax2.legend(loc="upper right", fontsize=8)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(str(args.out))
    plt.close(fig)
    print(f"[OK] Saved Fig. 2 -> {args.out}")


if __name__ == "__main__":
    main()
