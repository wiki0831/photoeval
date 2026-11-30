# PhotoEval

PhotoEval v1 critiques and scores photos with a vision model on local or remote Ollama. It saves results locally for ranking and HTML, CSV, or JSON export.

## Quick start

With Ollama running and a vision model installed, run these commands from the project directory:

```sh
uv sync
uv run photoeval models
uv run photoeval evaluate ./photos --limit 10
uv run photoeval rank ./photos --top 10
uv run photoeval report ./photos --output ./photo-report.html
```

## Ollama and config

```sh
# Check local Ollama with the default URL and model.
uv run photoeval doctor --base-url http://127.0.0.1:11434 --model qwen3.5:latest

# Check remote Ollama. Replace the example hostname with yours.
uv run photoeval models --base-url http://ollama.example:11434
export PHOTOEVAL_OLLAMA_URL=http://ollama.example:11434

# Create config once, then edit ~/.config/photoeval/config.toml for saved defaults.
uv run photoeval config init
uv run photoeval config show
```

## Evaluate and benchmark

```sh
# Preview a recursive scan without contacting Ollama.
uv run photoeval evaluate ./photos --recursive --limit 10 --dry-run

# Critique one street photo with a preview capped at 1600 px on the long edge.
uv run photoeval evaluate ./photos/street.jpg --genre street --max-long-edge 1600

# Refresh results. Reruns normally reuse cached critiques.
uv run photoeval evaluate ./photos --limit 10 --force

# --resume is accepted. Cache reuse is already automatic.
uv run photoeval evaluate ./photos --limit 10 --resume

# Compare two installed vision models on five photos with fresh timings.
uv run photoeval benchmark ./photos --models qwen3.5:latest,bonsai-2:27b --limit 5 --force
```

## JPEG and RAW

```sh
# Enable RAW and HEIC decoding.
uv sync --extra raw

# Default: keep JPEGs and unpaired RAWs. Pairs share a folder and stem, ignoring case.
uv run photoeval evaluate ./photos --prefer-jpeg

# Scan only JPEGs, or include both files in each JPEG/RAW pair.
uv run photoeval evaluate ./photos --jpeg-only
uv run photoeval evaluate ./photos --include-all

# Evaluate a specific RAW file even when it has a matching JPEG.
uv run photoeval evaluate ./photos/street.ARW
```

## Saved results

```sh
# Read one critique and rank results for one model.
uv run photoeval show ./photos/street.jpg
uv run photoeval rank ./photos --model qwen3.5:latest --top 10

# Include saved paired RAW results, which folder rankings and reports hide by default.
uv run photoeval report ./photos --include-all --format html --output ./photo-report.html
uv run photoeval report ./photos --format csv --output ./photo-report.csv
uv run photoeval report ./photos --format json --output ./photo-report.json

# List commands or see options for a specific command.
uv run photoeval --help
uv run photoeval evaluate -h
```
