from pathlib import Path
import torch
import torch.nn as nn
import torchaudio

SAMPLE_RATE = 16000
CLIP_SAMPLES = 16000
N_MELS = 96


class DroneCNN(nn.Module):
    """
    DroneCNN v3 — Compact Acoustic Drone Detector (324,097 parameters, ~1.25 MB FP32).

    Architecture overview:
      1. High-resolution spectral front end: n_fft=1024 (15.6 Hz bin spacing for rotor
         harmonics), n_mels=96, f_min=80 Hz, f_max=7500 Hz, hop_length=256 (63 frames/s
         at 16 kHz).
      2. 2-channel input [normalized Log-Mel, normalized Temporal Delta Log-Mel] paired
         with [Mean, Std, Max] temporal statistics pooling over frequency summaries to
         separate quasi-stationary rotor harmonics from bursty speech, music, and birds.
      3. Training-only GPU-vectorized SpecAugment (max time mask <= 13%/mask) and
         SpatialDropout2D regularization.
    """

    def __init__(self, sample_rate: int = 16000, n_mels: int = 96):
        super().__init__()
        self.sample_rate = sample_rate
        self.n_mels = n_mels

        self.mel = torchaudio.transforms.MelSpectrogram(
            sample_rate=sample_rate,
            n_fft=1024,
            hop_length=256,   # 16 ms hop -> 63 frames for 1.0 s @ 16 kHz
            n_mels=n_mels,
            f_min=80.0,
            f_max=7500.0,
        )
        self.to_db = torchaudio.transforms.AmplitudeToDB(stype="power", top_db=80.0)

        self.features = nn.Sequential(
            # Block 1: (B, 2, 96, 63) -> (B, 32, 48, 31)
            nn.Conv2d(2, 32, kernel_size=3, padding=1, bias=False),
            nn.BatchNorm2d(32),
            nn.ReLU(inplace=True),
            nn.MaxPool2d(2),

            # Block 2: (B, 32, 48, 31) -> (B, 64, 24, 15) + SpatialDropout2D
            nn.Conv2d(32, 64, kernel_size=3, padding=1, bias=False),
            nn.BatchNorm2d(64),
            nn.ReLU(inplace=True),
            nn.MaxPool2d(2),
            nn.Dropout2d(0.15),

            # Block 3: (B, 64, 24, 15) -> (B, 128, 12, 7) + SpatialDropout2D
            nn.Conv2d(64, 128, kernel_size=3, padding=1, bias=False),
            nn.BatchNorm2d(128),
            nn.ReLU(inplace=True),
            nn.MaxPool2d(2),
            nn.Dropout2d(0.20),

            # Block 4: (B, 128, 12, 7) -> (B, 160, 12, 7) (preserves time axis)
            nn.Conv2d(128, 160, kernel_size=3, padding=1, bias=False),
            nn.BatchNorm2d(160),
            nn.ReLU(inplace=True),
        )

        # Temporal Stats Pooling: [Mean, Std, Max] => 160 * 3 = 480 features
        self.classifier = nn.Sequential(
            nn.Dropout(0.35),
            nn.Linear(160 * 3, 96),
            nn.ReLU(inplace=True),
            nn.Dropout(0.25),
            nn.Linear(96, 1),
        )

    @staticmethod
    def _temporal_delta(spec: torch.Tensor) -> torch.Tensor:
        padded = nn.functional.pad(spec, (1, 1), mode="replicate")
        return 0.5 * (padded[:, :, 2:] - padded[:, :, :-2])

    @staticmethod
    def _spec_augment(
        x: torch.Tensor,
        freq_mask_max: int = 10,
        time_mask_max: int = 8,
        num_masks: int = 2,
    ) -> torch.Tensor:
        """
        Proportional GPU-vectorized SpecAugment (applied only during training).
        Masks are filled with 0.0 (exact standardized mean) on both channels.
        """
        B, _, F_bins, T_steps = x.shape
        device = x.device
        f_idx = torch.arange(F_bins, device=device).view(1, 1, F_bins, 1)
        t_idx = torch.arange(T_steps, device=device).view(1, 1, 1, T_steps)
        out = x.clone()

        max_f0 = max(1, F_bins - freq_mask_max)
        max_t0 = max(1, T_steps - time_mask_max)
        for _ in range(num_masks):
            fw = torch.randint(0, freq_mask_max + 1, (B, 1, 1, 1), device=device)
            f0 = torch.randint(0, max_f0, (B, 1, 1, 1), device=device)
            out = out.masked_fill((f_idx >= f0) & (f_idx < f0 + fw), 0.0)

            tw = torch.randint(0, time_mask_max + 1, (B, 1, 1, 1), device=device)
            t0 = torch.randint(0, max_t0, (B, 1, 1, 1), device=device)
            out = out.masked_fill((t_idx >= t0) & (t_idx < t0 + tw), 0.0)
        return out

    def extract_features(self, x: torch.Tensor) -> torch.Tensor:
        if x.ndim == 3 and x.shape[1] == 1:
            x = x.squeeze(1)
        x = x.float()
        spec = self.to_db(self.mel(x).clamp(min=1e-10))  # (B, 96, 63)

        mean = spec.mean(dim=(-2, -1), keepdim=True)
        std = spec.std(dim=(-2, -1), keepdim=True).clamp(min=1e-5)
        spec_norm = (spec - mean) / std

        delta = self._temporal_delta(spec_norm)
        d_std = delta.std(dim=(-2, -1), keepdim=True).clamp(min=1e-5)
        delta_norm = delta / d_std

        return torch.stack([spec_norm, delta_norm], dim=1)  # (B, 2, 96, 63)

    def forward(self, x: torch.Tensor, apply_spec_aug: bool = True) -> torch.Tensor:
        inp = self.extract_features(x)
        if self.training and apply_spec_aug:
            inp = self._spec_augment(inp, freq_mask_max=10, time_mask_max=8, num_masks=2)

        feat = self.features(inp)  # (B, 160, F', T')

        # Blend mean + max over frequency, preserve full temporal axis T'
        freq_summary = 0.5 * feat.mean(dim=2) + 0.5 * feat.amax(dim=2)  # (B, 160, T')

        t_mean = freq_summary.mean(dim=-1)
        t_std = freq_summary.std(dim=-1, unbiased=False)
        t_max = freq_summary.amax(dim=-1)

        pooled = torch.cat([t_mean, t_std, t_max], dim=1)  # (B, 480)
        return self.classifier(pooled).squeeze(-1)


DroneCNNv3 = DroneCNN


def resolve_model_path(root: Path | str = ".") -> Path:
    """Resolve DroneCNN v3 weights, preferring drone_cnn_v3.pt with legacy fallback."""
    base = Path(root)
    primary = base / "drone_cnn_v3.pt"
    legacy = base / "drone_cnn.pt"
    if primary.exists():
        return primary
    if legacy.exists():
        return legacy
    return primary
