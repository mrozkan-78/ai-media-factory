"""Paylaşılan yardımcılar: yollar, ayarlar, log, ffprobe."""
import json
import logging
import subprocess
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


def load_settings() -> dict:
    return yaml.safe_load((ROOT / "config" / "settings.yaml").read_text(encoding="utf-8"))


def get_logger(name: str) -> logging.Logger:
    (ROOT / "logs").mkdir(exist_ok=True)
    log = logging.getLogger(name)
    if not log.handlers:
        log.setLevel(logging.INFO)
        fmt = logging.Formatter("%(asctime)s %(name)s %(levelname)s %(message)s")
        fh = logging.FileHandler(ROOT / "logs" / "pipeline.log", encoding="utf-8")
        fh.setFormatter(fmt)
        sh = logging.StreamHandler()
        sh.setFormatter(fmt)
        log.addHandler(fh)
        log.addHandler(sh)
    return log


def run(cmd: list, cwd=None) -> None:
    """Komutu çalıştır; hata olursa yalnızca stderr'in sonunu göster (context tasarrufu)."""
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        raise RuntimeError(f"Komut başarısız: {' '.join(map(str, cmd[:6]))}...\n{p.stderr[-1500:]}")


def probe(path) -> dict:
    p = subprocess.run(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)],
                       capture_output=True, text=True, encoding="utf-8")
    return json.loads(p.stdout or "{}")


def duration(path) -> float:
    return float(probe(path).get("format", {}).get("duration", 0))


def load_script(project: Path) -> dict:
    return json.loads((project / "script.json").read_text(encoding="utf-8"))


def save_json(path: Path, data) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
