# PhotoEval
Lightweight local photography critique CLI. Mac client, Windows Ollama server. No Docker.

## Install on Mac
Unzip, open Terminal in the photoeval directory:

```sh
uv sync
uv run photoeval doctor
```
Default server: http://10.0.0.172:11434; model: qwen3.5:latest. Run `photoeval config init` then edit `~/.config/photoeval/config.toml` if needed. Install uv with `brew install uv` if needed. Prefix commands below with `uv run`, or install globally with `uv tool install .`.

```sh
photoeval models
photoeval evaluate ~/Pictures/Test --limit 10
photoeval evaluate ~/Pictures/Test --recursive --genre street
photoeval rank ~/Pictures/Test --top 10
photoeval show ~/Pictures/Test/photo.jpg
photoeval benchmark ~/Pictures/Test --models qwen3.5:latest,bonsai-2:27b,qwen3.8:27b --limit 5
photoeval report ~/Pictures/Test --format html --output ~/Desktop/photo-report.html
open ~/Desktop/photo-report.html
```
Resume is automatic; use --force to reevaluate. --dry-run lists files without inference. Reports use latest result per image/model/genre, and can mix models unless --model is specified. Scores across models are not calibrated. Benchmark records per-image wall time (cached results retain original timing); use --force for fresh measurements. Models run sequentially. Optional RAW/HEIC support: `uv sync --extra raw` (or `uv tool install '.[raw]'`). RAW conversion is not a Lightroom rendering. Originals are read only; reports are written separately. HTTP is unencrypted: use trusted LAN and restricted firewall. No telemetry or cloud fallback. Reports contain private critiques, paths and thumbnails; protect them. Database: ~/.local/share/photoeval/results.db.

## Scope
Initial implementation: evaluation, cache, ranking, model discovery, benchmarks and HTML/CSV/JSON reports. Uses argparse instead of Typer, inline prompt and HTML, fixed weights, genre prompt hints, optional RAW conversion. No multi-image comparison, curation, XMP, technical metrics, custom profiles or EXIF export yet. Failed images are printed and retried on next run, not persisted. Live Ollama integration must be verified on your network. Unit tests: `python -m unittest discover -s tests`.

## JPEG-first selection (v0.2.0)
Folder scans and benchmarks prefer JPEG over matching RAW by default (same directory, case-insensitive stem). RAW-only files remain eligible and require the optional raw extra. Use `--jpeg-only` to skip every non-JPEG or `--include-all` to evaluate both. Explicit single RAW paths remain eligible by default. `--dry-run` shows the selection without contacting Ollama. Rankings and reports hide paired RAW results by default, including older cached results; use `--include-all` to see them. If a matching JPEG is not yet evaluated, evaluate it first. Existing database records are preserved. RAW decoding tries a sufficiently large embedded JPEG first, then full conversion. Existing cached RAW results remain reusable; use `--force` to refresh them.
