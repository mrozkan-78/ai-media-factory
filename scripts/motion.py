"""Görsel sahne hareketleri: ffmpeg zoompan (klasik) + 2.5D paralaks (yerel derinlik modeli, ücretsiz).

Paralaks: Depth-Anything V2 Small (Apache-2.0, models/depth-anything-v2-small) ile derinlik haritası çıkarılır;
her karede yakın pikseller uzaktakilerden daha fazla kaydırılır/büyütülür → kamera gerçekten hareket ediyormuş hissi.
GPU (torch grid_sample) ile kare üretimi. Model/GPU yoksa çağıran zoompan'a düşer (log uyarısı).
"""
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

from common import ROOT

ZOOMPAN = ["zoom_in", "zoom_out", "push_fast", "pan_right", "pan_left", "rise", "shake"]
# kamera yolları: (dx, dy, dolly) her biri u=0..1 için fonksiyon; birimler: tuval genişliğinin oranı
PARALLAX = {
    "parallax_in": lambda u: (0.0, 0.0, 1.0 * u),            # kameraya doğru ilerleme (dolly-in)
    "parallax_out": lambda u: (0.0, 0.0, 1.0 * (1 - u)),
    "parallax_left": lambda u: (-1.0 * (u - 0.5), 0.0, 0.35),  # yanal kayma (truck)
    "parallax_right": lambda u: (1.0 * (u - 0.5), 0.0, 0.35),
    "parallax_rise": lambda u: (0.0, -0.8 * (u - 0.5), 0.3),   # kamera yükselir (pedestal)
    "parallax_orbit": lambda u: (0.8 * np.sin(np.pi * (u - 0.5)), 0.25 * np.cos(np.pi * u), 0.5),
}
MOTIONS = ZOOMPAN + list(PARALLAX)
DEPTH_MODEL = ROOT / "models" / "depth-anything-v2-small"


def is_parallax(m):
    return m in PARALLAX


@lru_cache(maxsize=1)
def _depth_pipe():
    import torch
    from transformers import pipeline
    return pipeline("depth-estimation", model=str(DEPTH_MODEL), device=0 if torch.cuda.is_available() else -1)


def depth_map(img: Image.Image, cache: Path) -> np.ndarray:
    """0 (uzak) .. 1 (yakın) derinlik, img boyutunda float32. Önbellek: cache (.npy)."""
    if cache.exists():
        return np.load(cache)
    small = img.copy()
    small.thumbnail((768, 768))
    d = _depth_pipe()(small)["predicted_depth"]
    d = d.squeeze().float().cpu().numpy()
    d = (d - d.min()) / (d.max() - d.min() + 1e-6)  # DA-V2: büyük değer = yakın
    d = np.array(Image.fromarray((d * 255).astype(np.uint8)).resize(img.size, Image.BICUBIC), dtype=np.float32) / 255
    np.save(cache, d.astype(np.float16))
    return d


def parallax_frames(img: Image.Image, depth: np.ndarray, kind: str, n: int, W: int, H: int, strength=1.0):
    """img: 9:16 tuval (2x olabilir). n kare (W×H, uint8 RGB numpy) üretir."""
    import torch
    import torch.nn.functional as F
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    src = torch.from_numpy(np.array(img.convert("RGB"), dtype=np.uint8)).to(dev).permute(2, 0, 1)[None].float() / 255
    dep = torch.from_numpy(depth.astype(np.float32)).to(dev)[None, None]
    # derinliği hafif yumuşat (kenar yırtılmasını azaltır)
    dep = F.avg_pool2d(dep, 9, stride=1, padding=4)
    dep = F.interpolate(dep, size=(H, W), mode="bilinear", align_corners=False)[0, 0]
    ys, xs = torch.meshgrid(torch.linspace(-1, 1, H, device=dev), torch.linspace(-1, 1, W, device=dev), indexing="ij")
    path = PARALLAX[kind]
    near = dep - 0.35  # odak düzlemi: arka plan neredeyse sabit, yakın plan daha çok hareket eder
    base_zoom = 1.12   # kenarların görünmemesi için temel büyütme
    amp = 0.065 * strength   # yanal kayma genliği (normalize koordinatta)
    dz = 0.10 * strength     # dolly büyütme genliği
    for i in range(n):
        u = i / max(n - 1, 1)
        u = u * u * (3 - 2 * u) * 0.85 + u * 0.15  # yumuşak hızlanma/yavaşlama
        dx, dy, dl = path(u)
        z = base_zoom + dz * dl * (0.6 + near)  # yakın pikseller daha çok büyür
        gx = xs / z - dx * amp * (near + 0.35)
        gy = ys / z - dy * amp * (near + 0.35)
        grid = torch.stack([gx, gy], -1)[None]
        out = F.grid_sample(src, grid, mode="bilinear", padding_mode="reflection", align_corners=False)
        yield (out[0].permute(1, 2, 0).clamp(0, 1) * 255).byte().cpu().numpy()
