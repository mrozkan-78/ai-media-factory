# AI-Media-Factory

**An autonomous pipeline that produces and publishes Turkish short-form documentaries every day.** Claude Code orchestrates it as an agent, a deterministic Python engine does the work, and quality and data gates replace human approval.

It runs entirely on a laptop GPU with no paid APIs. In production it published fact-checked YouTube Shorts on a daily schedule ([@gizemlivideolarbyai](https://www.youtube.com/@gizemlivideolarbyai), Nov–Dec 2026).

![Frames from "Tunguska"](docs/images/2026-12-03_tunguska.png)
![Frames from "Phineas Gage"](docs/images/2026-12-10_phineas_gage.png)
<sub>Frames from two published videos, each in a different style package. Image credits: [docs/images/CREDITS.md](docs/images/CREDITS.md)</sub>

## What it does

```mermaid
flowchart LR
  A[Analytics<br/>SQLite + strategy] --> B[Topic & research<br/>≥2 independent sources]
  B --> C[Script + scene plan<br/>script.json v2]
  C --> L{script_lint<br/>anti-template}
  L --> D[Local SDXL images<br/>+ 2.5D parallax]
  L --> E[Licensed archive images<br/>Wikimedia API]
  L --> F[TTS narrator<br/>word timings]
  D & E & F --> G[render_v2<br/>graphics · music · subtitles]
  G --> Q{23-point QC}
  Q -- pass --> P[Upload to YouTube<br/>run-lock protected]
  P --> A
```

| Stage | How |
|---|---|
| **Research** | Claude finds a topic and verifies every claim against ≥2 independent sources. A claim backed by only one source is presented as "allegedly". |
| **Script** | Hook (1–3 s) → context → cause-and-effect → payoff. One of 6 narrative formats is chosen with strategy weights. `script_lint.py` rejects scripts that repeat the graphic sequence, ending or prompt patterns of the last 3 uploads. |
| **Visuals** | Local SDXL on an RTX 5060 (~21 s per image), 2.5D parallax from a local Depth-Anything V2 depth model, and Wikimedia Commons images filtered to PD/CC0/CC BY/CC BY-SA with automatic attribution. Faces of real people are never generated. |
| **Graphics** | `graphics.py`: animated maps (Natural Earth), counters, diagrams and cards that follow the brand style. |
| **Audio** | Narrator profiles with a deterministic, reasoned fallback chain (Edge TTS → Piper). Word-level timings drive karaoke subtitles. `sound_design.py` **synthesizes** the music and SFX, so there is zero copyright risk. |
| **Assembly** | `render_v2.py`: per-scene clips, transitions, brand layers, AI-content labels, progress bar, loudness normalization. Rendering is cached. |
| **QC gate** | `quality_check.py` runs 23 deterministic checks: resolution, fps, loudness, silence gaps, black or frozen frames, subtitles matching the script, licenses, duration. A failed video is never published. |
| **Publishing** | Browser automation uploads the video, with AI disclosure always on. A `chrome` lock plus an "already published?" check under that lock prevent double uploads. |
| **Learning loop** | `analytics.py` (SQLite) produces daily insights and the target duration from retention. `style_manager.py` rotates style packages every 3 videos, retires the weak ones and derives variants from the strong ones. `strategy.py` runs a monthly verdict and keeps a **versioned, rollback-able** `strategy.yaml`: it needs ≥15 measured videos before changing anything, writes atomically, and falls back to the last valid archive. |
| **Experiments** | `ab_final.py` provides infrastructure to A/B test video endings with stratified block randomization. It ships disabled until enough measurement data exists. |

## Engineering highlights
- **Agent + deterministic core.** The model is used only where judgement is needed: topic, sources, script, image choice, report commentary. Everything else is plain Python (~6.4k lines in `scripts/`), so runs are reproducible and cheap.
- **Claude Code skills as the control plane.** `.claude/skills/{research-topic,write-script,produce-video,publish-video}` plus [`CLAUDE.md`](CLAUDE.md) as the operating manual. Scheduled tasks run the daily production (~19:00), a fallback publisher (~21:00) and the month-end strategy review.
- **Concurrency safety.** `run_lock.py` provides PID-owned locks with orphan detection. A lock whose owner is still alive is never auto-removed, and every task releases its locks on exit, including on error.
- **Test isolation that cannot leak into production.** `tests/db_guard.py` intercepts `sqlite3.connect` and `shutil.copy*`, and `tests/guard_site/sitecustomize.py` extends the guard to child processes. Any attempt to touch the production analytics DB fails the run, and there is no fallback.
- **Change management.** Every feature was built on its own branch and worktree, with a backup tag before the change and a merge only after review. The commit history shows that process.

## Tests
| Suite | Result (verified on this commit) |
|---|---|
| `tests/test_run_lock.py`: 33 lock scenarios (orphans, contention, crash release) | 33/33 |
| `tests/test_ab_final.py`: randomization, eligibility, source rules | 70/70 |
| `tests/regress_strateji.py`: monthly verdict, strategy versioning, isolation negative tests | needs a local analytics snapshot |
| `tests/test_anlatici.py`: narrator selection and fallback | needs the Piper voice model |

## Stack
Python 3.12 · FFmpeg (libass, zoompan, loudnorm) · PyTorch + diffusers (SDXL) · Depth-Anything V2 · Edge TTS / Piper · Pillow · SQLite · Claude Code (skills, hooks, scheduled tasks) · browser automation

## Running it
```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt   # PyTorch cu128 separately, see requirements.txt
.venv\Scripts\python.exe scripts/generate_images.py output/drafts/<id> --seeds 2
.venv\Scripts\python.exe scripts/run_pipeline.py output/drafts/<id>
```
Models (`models/`, ~6.5 GB), media outputs and the analytics DB are not in the repository. The original Turkish setup notes are in [docs/README.tr.md](docs/README.tr.md). Code and docs are mostly in Turkish.

## License
MIT for the code. Fonts are OFL; the other third-party material is listed in [LICENSE](LICENSE).
