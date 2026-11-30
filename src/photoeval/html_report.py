"""Render a local, self-contained gallery from saved evaluations."""

from datetime import datetime
from fractions import Fraction
from html import escape
from pathlib import Path
from string import Template

from PIL import Image, ExifTags


def capture_time(path):
    try:
        with Image.open(path) as image:
            exif = image.getexif()
            value = exif.get_ifd(ExifTags.IFD.Exif).get(36867) or exif.get(36867)
        return datetime.strptime(value, "%Y:%m:%d %H:%M:%S").isoformat(timespec="seconds")
    except (OSError, ValueError, TypeError, SyntaxError, KeyError):
        return ""


def render_review(record):
    result = record["result"]
    score = record["score"]
    rating = escape(record["rating"])
    model = escape(record["model"])
    breakdown = "".join(
        f'<div><dt>{escape(key.replace("_", " ").capitalize())}'
        f'<span>{escape(str(value))}/100</span></dt>'
        f'<dd>{escape(result.get("score_reasoning", {}).get(key, ""))}</dd></div>'
        for key, value in result.get("scores", {}).items()
    )
    notes = "".join(
        f'<h3>{label}</h3><ul>'
        + "".join(f'<li>{escape(item)}</li>' for item in result[key])
        + '</ul>'
        for key, label in (
            ("strengths", "Strengths"), ("weaknesses", "Weaknesses"),
            ("editing_suggestions", "Editing suggestions"),
            ("reshoot_suggestions", "Reshoot suggestions"),
            ("uncertainties", "Uncertainties"),
        )
        if result.get(key)
    )
    context = "".join(
        f'<h3>{label}</h3><p>{escape(result[key])}</p>'
        for key, label in (
            ("description", "Description"), ("artistic_intent", "Artistic intent"),
            ("portfolio_assessment", "Portfolio assessment"),
        )
        if result.get(key)
    )
    action = ""
    for key, label in (("editing_suggestions", "Edit"), ("reshoot_suggestions", "Reshoot")):
        suggestions = result.get(key)
        if suggestions:
            action = f'<p class="action"><strong>{label}</strong> {escape(suggestions[0])}</p>'
            break

    settings = result.get("exposure_settings", {})
    exposure = []
    if seconds := settings.get("shutter_seconds"):
        shutter = Fraction(seconds).limit_denominator(100000) if seconds < 1 else f"{seconds:g}"
        exposure.append(f"{shutter} s")
    for key, pattern in (
        ("aperture_f_number", "f/{:g}"), ("iso", "ISO {:g}"),
        ("focal_length_mm", "{:g} mm"),
    ):
        if key in settings:
            exposure.append(pattern.format(settings[key]))
    exif = f'<p class="metadata">EXIF used · {" · ".join(exposure)}</p>' if exposure else ""

    return f"""
<section class="review" data-rating="{rating}" data-model="{model}" data-score="{score}">
  <h3>{model} <span class="metadata">· {escape(record["genre"])}</span></h3>
  <div class="rating-row">
    <span class="score" data-rating="{rating}"><strong>{score:g}</strong><span>/ 100</span></span>
    <span class="rating">{rating}</span>
  </div>
  {exif}
  {action}
  <details><summary>Full evaluation</summary>
    <p class="critique">{escape(result.get("critique", ""))}</p>
    {context}<dl>{breakdown}</dl>{notes}
  </details>
</section>"""


def render_html(records, thumbnail, source):
    photos = {}
    for record in records:
        photos.setdefault(Path(record["path"]), []).append(record)
    cards = []
    for path, reviews in photos.items():
        captured = capture_time(path)
        name = escape(path.name)
        if path.is_file():
            try:
                preview = thumbnail(path)
            except Exception:
                preview = None
            image = (
                f'<img loading="lazy" src="data:image/jpeg;base64,{preview}" alt="">'
                if preview else '<span class="placeholder">Preview unavailable</span>'
            )
            media = (
                f'<a class="media" href="{escape(path.resolve().as_uri())}" target="_blank" '
                f'rel="noopener" aria-label="View full image: {name}" data-name="{name}">{image}'
                '<span class="open">View full image</span></a>'
            )
        else:
            media = '<div class="media placeholder">Original unavailable</div>'
        date_label = f'Captured {captured.replace("T", " ")}' if captured else "Capture date unavailable"
        cards.append(f"""
<article data-captured="{captured}">
  {media}
  <div class="content">
    <h2>{name}</h2>
    <p class="metadata">{date_label}</p>
    <div class="reviews">{"".join(render_review(record) for record in reviews)}</div>
  </div>
</article>""")

    models = sorted({record["model"] for record in records}, key=str.casefold)
    ratings = dict.fromkeys(
        record["rating"] for record in sorted(records, key=lambda record: -record["score"])
    )
    folder = Path(source).expanduser().resolve()
    if folder.is_file():
        folder = folder.parent
    return PAGE.substitute(
        cards="".join(cards),
        model_options="".join(f"<option>{escape(model)}</option>" for model in models),
        rating_options="".join(f"<option>{escape(rating)}</option>" for rating in ratings),
        folder_uri=escape(folder.as_uri()),
        folder_name=escape(folder.name or str(folder)),
        photo_count=len(cards),
        review_count=len(records),
    )


PAGE = Template("""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>PhotoEval · $folder_name</title>
<style>
  :root { color-scheme: dark; font: 16px/1.55 system-ui, sans-serif; }
  * { box-sizing: border-box; }
  body { margin: 0; background: #111412; color: #eef1eb; }
  .shell { max-width: 1480px; margin: auto; padding: clamp(16px, 4vw, 56px); }
  header { margin-bottom: 24px; }
  .folder-link { color: #c2eda5; overflow-wrap: anywhere; }
  h1 { font-size: clamp(2rem, 5vw, 3.5rem); letter-spacing: -.06em; margin: 0; }
  .toolbar { display: flex; flex-wrap: wrap; gap: 12px 20px; align-items: end;
    border-block: 1px solid #343b35; padding: 16px 0; margin-bottom: 24px; }
  label { display: grid; gap: 4px; font-size: .8rem; color: #bcc6bd; }
  select { max-width: 100%; font: inherit; font-size: .95rem; padding: 7px 12px;
    border: 1px solid #485349; border-radius: 6px; background: #202621; color: #fff; }
  #count, .metadata { color: #b7c2b9; font-size: .85rem; }
  main { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 400px), 1fr));
    gap: 20px; align-items: start; }
  article { background: #1b211d; border: 1px solid #343b35; border-radius: 14px; overflow: hidden; }
  .media { display: grid; place-items: center; position: relative; aspect-ratio: 4 / 3;
    background: #0d100e; color: #eef1eb; }
  .media img { width: 100%; height: 100%; object-fit: contain; position: absolute; inset: 0; }
  .open { position: absolute; right: 10px; bottom: 10px; background: #111412;
    border: 1px solid #58655a; border-radius: 6px; padding: 3px 8px; font-size: .8rem; }
  .media:hover .open { background: #344337; }
  :focus-visible { outline: 2px solid #c2eda5; outline-offset: 3px; }
  .media:focus-visible { outline-offset: -4px; }
  .placeholder { color: #b7c2b9; }
  .content { padding: 18px; overflow-wrap: anywhere; }
  .rating-row { display: flex; align-items: center; gap: 10px; margin-bottom: 10px; }
  .score, .rating { border-radius: 6px; padding: 3px 8px; }
  .score { display: inline-flex; gap: 4px; align-items: baseline; background: #333a40; color: #e1eaf2; }
  .score strong { font-size: 1.3rem; font-variant-numeric: tabular-nums; }
  .score span, .rating { font-size: .8rem; }
  .score:is([data-rating="Exceptional"], [data-rating="Portfolio"], [data-rating="Strong"]) {
    background: #273c29; color: #cef4af; }
  .score:is([data-rating="Developing"], [data-rating="Review"], [data-rating="Weak"]) {
    background: #493225; color: #ffd4a8; }
  .rating { border: 1px solid #485349; }
  h2 { margin: 0; font-size: 1.05rem; }
  .metadata { margin: 3px 0; }
  .reviews { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 175px), 1fr));
    gap: 10px; margin-top: 12px; }
  .review { min-width: 0; padding: 12px; border-radius: 8px; background: #151a16;
    border: 1px solid #343b35; }
  .review > h3 { margin: 0 0 8px; }
  .action { margin-block: 8px 10px; font-size: .9rem; }
  .action strong { color: #c2eda5; }
  .critique, details { white-space: pre-line; }
  details { border-top: 1px solid #343b35; padding-top: 10px; white-space: normal; }
  summary { cursor: pointer; color: #c2eda5; }
  h3 { font-size: .95rem; margin-bottom: 0; }
  dl div { border-top: 1px solid #343b35; padding: 8px 0; }
  dt { display: flex; justify-content: space-between; gap: 8px; font-weight: 600; }
  dd { margin: 4px 0 0; color: #c5cfc6; font-size: .9rem; }
  #viewer { width: min(94vw, 1440px); max-width: none; max-height: 94vh; padding: 0;
    color: #eef1eb; background: #111412; border: 1px solid #485349; border-radius: 12px; }
  #viewer::backdrop { background: #000c; }
  .viewer-toolbar { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 16px;
    padding: 10px 16px; }
  #viewer-title { flex: 1; overflow-wrap: anywhere; }
  #viewer-original { color: #c2eda5; }
  #viewer-close { font: inherit; cursor: pointer; padding: 4px 10px; border-radius: 6px;
    color: #eef1eb; background: #202621; border: 1px solid #485349; }
  #viewer-image { display: block; margin: auto; width: 100%; max-height: 80vh; object-fit: contain; }
  #viewer-error { margin: 0; padding: 24px 16px; }
  [hidden] { display: none !important; }
</style>
</head>
<body><div class="shell">
<header>
  <h1>PhotoEval · $folder_name</h1>
  <a class="folder-link" href="$folder_uri" target="_blank" rel="noopener">Open source folder ↗</a>
</header>
<div class="toolbar">
  <label>Model <select id="model"><option value="">All models</option>$model_options</select></label>
  <label>Rating <select id="rating"><option value="">All ratings</option>$rating_options</select></label>
  <label>Sort by <select id="sort">
    <option value="score-desc">Best score · highest first</option>
    <option value="score-asc">Best score · lowest first</option>
    <option value="capture-desc">Capture time · newest first</option>
    <option value="capture-asc">Capture time · oldest first</option>
    <option value="model">Model, then highest score</option>
  </select></label>
  <span id="count" role="status">$photo_count photos · $review_count evaluations</span>
</div>
<p id="empty" hidden>No photos match these filters.</p>
<main id="gallery">$cards</main>
<dialog id="viewer" aria-labelledby="viewer-title">
  <div class="viewer-toolbar">
    <strong id="viewer-title"></strong>
    <a id="viewer-original" target="_blank" rel="noopener">Open original file ↗</a>
    <button id="viewer-close" type="button" autofocus>Close</button>
  </div>
  <img id="viewer-image" alt="" hidden>
  <p id="viewer-error" role="status" hidden>This browser could not display the original. Use Open original file to open or download it.</p>
</dialog>
<script>
  const gallery = document.querySelector('#gallery');
  const model = document.querySelector('#model');
  const rating = document.querySelector('#rating');
  const sort = document.querySelector('#sort');
  const count = document.querySelector('#count');
  const empty = document.querySelector('#empty');
  const cards = [...gallery.children].map(element => ({
    element,
    reviews: [...element.querySelectorAll('.review')],
    captured: element.dataset.captured,
    bestScore: 0,
    firstModel: '',
  }));
  const byScore = (a, b) => b.bestScore - a.bestScore;

  function compare(a, b) {
    if (sort.value === 'model') {
      return a.firstModel.localeCompare(b.firstModel) || byScore(a, b);
    }
    if (sort.value.startsWith('capture')) {
      if (!a.captured || !b.captured) {
        return Number(!a.captured) - Number(!b.captured) || byScore(a, b);
      }
      const order = a.captured.localeCompare(b.captured);
      return (sort.value === 'capture-asc' ? order : -order) || byScore(a, b);
    }
    return sort.value === 'score-asc' ? byScore(b, a) : byScore(a, b);
  }

  function render() {
    let photoCount = 0;
    let reviewCount = 0;
    for (const card of cards) {
      const visible = card.reviews.filter(review => {
        const matchesModel = !model.value || review.dataset.model === model.value;
        const matchesRating = !rating.value || review.dataset.rating === rating.value;
        review.hidden = !(matchesModel && matchesRating);
        return !review.hidden;
      });
      card.element.hidden = visible.length === 0;
      if (visible.length) {
        photoCount += 1;
        reviewCount += visible.length;
        card.bestScore = Math.max(...visible.map(review => Number(review.dataset.score)));
        card.firstModel = visible.map(review => review.dataset.model)
          .sort((a, b) => a.localeCompare(b))[0];
      }
    }
    cards.sort(compare);
    for (const card of cards) gallery.append(card.element);
    count.textContent = photoCount + (photoCount === 1 ? ' photo' : ' photos') + ' · '
      + reviewCount + (reviewCount === 1 ? ' evaluation' : ' evaluations');
    empty.hidden = photoCount > 0;
  }

  const viewer = document.querySelector('#viewer');
  const viewerTitle = document.querySelector('#viewer-title');
  const viewerImage = document.querySelector('#viewer-image');
  const viewerError = document.querySelector('#viewer-error');
  const viewerOriginal = document.querySelector('#viewer-original');
  let lastPhoto;

  gallery.addEventListener('click', event => {
    const photo = event.target.closest('a.media');
    if (!photo || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    lastPhoto = photo;
    viewerTitle.textContent = photo.dataset.name;
    viewerOriginal.href = photo.href;
    viewerImage.alt = photo.dataset.name;
    viewerError.hidden = true;
    viewerImage.hidden = true;
    viewerImage.src = photo.href;
    viewer.showModal();
  });
  viewerImage.addEventListener('load', () => { viewerImage.hidden = false; });
  viewerImage.addEventListener('error', () => { viewerError.hidden = false; });
  document.querySelector('#viewer-close').addEventListener('click', () => viewer.close());
  viewer.addEventListener('click', event => {
    if (event.target === viewer) viewer.close();
  });
  viewer.addEventListener('close', () => {
    viewerImage.removeAttribute('src');
    lastPhoto.focus();
  });

  model.addEventListener('change', render);
  rating.addEventListener('change', render);
  sort.addEventListener('change', render);
  render();
</script>
</div></body></html>
""")
