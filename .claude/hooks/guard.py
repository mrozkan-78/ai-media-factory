"""Claude Code hook'ları (model çağrısı yok, deterministik).

PreToolUse  (Bash/PowerShell): .env dosyasını git'e ekleme/okuma/yazdırma girişimlerini engeller.
PostToolUse (Write/Edit):      scripts/*.py -> sözdizimi kontrolü; script.json -> içerik kuralı kontrolü.
Çıkış kodu 2 = Claude'a geri bildirim (stderr) gönderilir.
"""
import json
import py_compile
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ev = json.load(sys.stdin)
tool = ev.get("tool_name", "")
inp = ev.get("tool_input", {}) or {}

if ev.get("hook_event_name") == "PreToolUse":
    cmd = inp.get("command", "")
    if re.search(r"git\s+(add|commit).*(^|\s|/)\.env(\s|$)", cmd) or \
       re.search(r"(cat|type|Get-Content|gc|more|less|head|tail)\s+[^|;]*\.env(\s|$|\")", cmd):
        print("Engellendi: .env gizli anahtarlar içerir; okunmaz, yazdırılmaz, commit edilmez.", file=sys.stderr)
        sys.exit(2)
    sys.exit(0)

path = Path(inp.get("file_path", ""))
try:
    rel = path.resolve().relative_to(ROOT)
except (ValueError, OSError):
    sys.exit(0)

if rel.parts[:1] == ("scripts",) and path.suffix == ".py":
    try:
        py_compile.compile(str(path), doraise=True)
    except py_compile.PyCompileError as e:
        print(f"Sözdizimi hatası: {e.msg[-400:]}", file=sys.stderr)
        sys.exit(2)
elif path.name == "script.json":
    sys.path.insert(0, str(ROOT / "scripts"))
    try:
        import generate_script
        probs = generate_script.validate(path.parent)
    except Exception as e:  # bozuk JSON vb.
        probs = [f"script.json okunamadı: {e}"]
    if probs:
        print("script.json kuralları: " + "; ".join(probs), file=sys.stderr)
        sys.exit(2)
sys.exit(0)
