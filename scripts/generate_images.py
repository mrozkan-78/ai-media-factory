"""script.json'daki 'ai' sahneleri için yerel YZ görselleri üretir (SDXL; FLUX token gelince eklenecek).

  python scripts/generate_images.py <proje> [--only s01a,s03c] [--seeds 2]
Çıktı: <proje>/ai/<id>_<n>.png ve ai/manifest.json (prompt, seed, model). Var olan görsel yeniden üretilmez.
Model: models/sdxl-base (Stability AI, CreativeML OpenRAIL++-M — ticari kullanım serbest).
"""
import argparse
import json
import time
from pathlib import Path

import torch
from diffusers import DPMSolverMultistepScheduler, StableDiffusionXLPipeline

from common import ROOT, get_logger, load_script, save_json

log = get_logger("ai_images")
MODEL = ROOT / "models" / "sdxl-base"
W, H = 768, 1344  # SDXL'in yerel 9:16'ya yakın çözünürlüğü


def load_pipe():
    pipe = StableDiffusionXLPipeline.from_pretrained(MODEL, torch_dtype=torch.float16, variant="fp16",
                                                     use_safetensors=True)
    pipe.scheduler = DPMSolverMultistepScheduler.from_config(pipe.scheduler.config, use_karras_sigmas=True)
    pipe.enable_model_cpu_offload()  # 8 GB VRAM için
    pipe.vae.enable_tiling()
    return pipe


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("--only", default="")
    ap.add_argument("--seeds", type=int, default=1)
    ap.add_argument("--steps", type=int, default=30)
    a = ap.parse_args()
    project = Path(a.project).resolve()
    s = load_script(project)
    only = set(filter(None, a.only.split(",")))
    out = project / "ai"
    out.mkdir(exist_ok=True)
    man_path = out / "manifest.json"
    manifest = json.loads(man_path.read_text(encoding="utf-8")) if man_path.exists() else {}
    jobs = [sh for seg in s["segments"] for sh in seg["shots"] if sh["kind"] == "ai" and (not only or sh["id"] in only)]
    pipe = None
    for sh in jobs:
        style = s["ai_style_space"] if sh.get("style") == "space" else s["ai_style"]
        prompt = f"{sh['prompt']}, {style}"
        for n in range(a.seeds):
            f = out / f"{sh['id']}_{n}.png"
            if f.exists():
                continue
            pipe = pipe or load_pipe()
            seed = 1000 + n * 17 + sum(map(ord, sh["id"]))
            t = time.time()
            img = pipe(prompt=prompt, negative_prompt=s["ai_negative"], width=W, height=H,
                       num_inference_steps=a.steps, guidance_scale=6.0,
                       generator=torch.Generator("cpu").manual_seed(seed)).images[0]
            img.save(f)
            manifest[f.name] = {"id": sh["id"], "prompt": prompt, "seed": seed, "model": "SDXL base 1.0",
                                "steps": a.steps}
            save_json(man_path, manifest)
            log.info("%s %.0fs", f.name, time.time() - t)


if __name__ == "__main__":
    main()
