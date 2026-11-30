# PhotoEval

PhotoEval v1 critiques and scores photos with a vision model on local or remote Ollama. It saves results locally for ranking and HTML, CSV, or JSON export.

![PhotoEval HTML report showing photo scores, ratings, and editing suggestions](photoeval-report.png)

## Features

- **Auto-resume** — Saves each completed evaluation. Rerun the same command after an interruption to pick up where you left off.
- **Local or remote Ollama** — Choose an installed vision model or benchmark several on the same photos.
- **JPEG-first** — Skips paired RAW files by default, with options to use only JPEGs or include both. RAW and HEIC support is optional.
- **EXIF-aware critique** — Uses shutter speed, aperture, ISO, and focal length as context when available.
- **Parallel evaluation** — Keeps up to two photos in flight. Ollama can process both when its server configuration and memory allow it.
- **Interactive reports** — Filter by model or rating, sort by score or capture time, and click for full-size originals. Export CSV or JSON as well.

## Install and quick start

With uv installed, run this from the PhotoEval checkout:

```sh
uv tool install .
# If your shell cannot find photoeval, update PATH and reopen the terminal.
uv tool update-shell
# Reinstall when you want to pick up code changes.
uv tool install --reinstall .
```

With Ollama running and a vision model installed, run `photoeval` from any folder:

```sh
photoeval doctor
photoeval models
photoeval evaluate ./photos --limit 10
photoeval rank ./photos --top 10
# Save the report in ./photos.
photoeval report ./photos
```

## Ollama and config

- [Download Ollama](https://ollama.com/download) and follow the [Ollama quickstart](https://docs.ollama.com/quickstart).
- [Browse vision models](https://ollama.com/search?c=vision) and pull one on the machine running Ollama.

```sh
# Check local Ollama with the default URL and model.
photoeval doctor

# Create config once, then edit ~/.config/photoeval/config.toml for saved defaults.
photoeval config init
photoeval config show
```

### Remote Ollama setup

If Ollama runs on a different machine from PhotoEval, [configure Ollama for network access](https://docs.ollama.com/faq#how-can-i-expose-ollama-on-my-network) with `OLLAMA_HOST` on the server. On the machine running PhotoEval, replace the example hostname with your Ollama server's hostname:

```sh
photoeval models --base-url http://ollama.example:11434
export PHOTOEVAL_OLLAMA_URL=http://ollama.example:11434
```

## Evaluate and benchmark

```sh
# Preview a recursive scan without contacting Ollama.
photoeval evaluate ./photos --limit 10 --dry-run

# Critique one street photo with a preview capped at 1600 px on the long edge.
photoeval evaluate ./photos/street.jpg --genre street --max-long-edge 1600

# Scan subfolders and include available exposure settings by default.
# For top-level-only scans or image-only prompts, set recursive = false
# or use_exif = false in ~/.config/photoeval/config.toml.
photoeval evaluate ./photos

# Refresh results. Reruns normally reuse cached critiques.
photoeval evaluate ./photos --limit 10 --force

# --resume is accepted. Cache reuse is already automatic.
photoeval evaluate ./photos --limit 10 --resume

# Evaluate the same photos with two models, finishing one model before starting the next.
photoeval evaluate ./photos --models qwen3.5:latest,bonsai-2:latest

# Measure fresh timings with one request at a time.
photoeval benchmark ./photos --models qwen3.5:latest,bonsai-2:latest --limit 5 --force
```

## JPEG and RAW

```sh
# From the PhotoEval checkout, install with RAW and HEIC decoding.
uv tool install --reinstall '.[raw]'

# Default: keep JPEGs and unpaired RAWs. Pairs share a folder and stem, ignoring case.
photoeval evaluate ./photos --prefer-jpeg

# Scan only JPEGs, or include both files in each JPEG/RAW pair.
photoeval evaluate ./photos --jpeg-only
photoeval evaluate ./photos --include-all

# Evaluate a specific RAW file even when it has a matching JPEG.
photoeval evaluate ./photos/street.ARW
```

## Saved results

```sh
# Read one critique and rank results for one model.
photoeval show ./photos/street.jpg
photoeval rank ./photos --model qwen3.5:latest --top 10

# Include saved paired RAW results, which folder rankings and reports hide by default.
photoeval report ./photos --include-all --format html --output ./photo-report.html
photoeval report ./photos --format csv --output ./photo-report.csv
photoeval report ./photos --format json --output ./photo-report.json

# List commands or see options for a specific command.
photoeval --help
photoeval evaluate -h
```
