# PhotoEval
Lightweight local photography critique CLI. Mac client, Windows Ollama server. No Docker.

## Install on Mac
Unzip, open Terminal in the photoeval directory:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
photoeval doctor
```
Default server: http://10.0.0.172:11434; model: qwen3.5:latest. Run `photoeval config init` then edit `~/.config/photoeval/config.toml` if needed. Activate the virtual environment each new terminal session.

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
Resume is automatic; use --force to reevaluate. --dry-run lists files without inference. Reports use latest result per image/model/genre, and can mix models unless --model is specified. Scores across models are not calibrated. Benchmark records per-image wall time (cached results retain original timing); use --force for fresh measurements. Models run sequentially. Optional RAW/HEIC support: `pip install -e '.[raw]'`. RAW conversion is not a Lightroom rendering. Originals are read only; reports are written separately. HTTP is unencrypted: use trusted LAN and restricted firewall. No telemetry or cloud fallback. Reports contain private critiques, paths and thumbnails; protect them. Database: ~/.local/share/photoeval/results.db.

## Scope
Initial implementation: evaluation, cache, ranking, model discovery, benchmarks and HTML/CSV/JSON reports. Uses argparse instead of Typer, inline prompt and HTML, fixed weights, genre prompt hints, optional RAW conversion. No multi-image comparison, curation, XMP, technical metrics, custom profiles or EXIF export yet. Failed images are printed and retried on next run, not persisted. Live Ollama integration must be verified on your network. Unit tests: `python -m unittest discover -s tests`.
