from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import closing
from math import isfinite
from numbers import Real

import argparse, base64, csv, hashlib, io, json, os, sqlite3, sys, time, tomllib
from pathlib import Path
from datetime import datetime, timezone
import httpx
from PIL import ExifTags, Image, ImageOps, ImageCms
from pydantic import BaseModel, Field, ValidationError
from rich.console import Console
from rich.table import Table
from rich.progress import track

from .html_report import render_html

console = Console()
KEYS = ['composition','lighting','color_tonal_quality','storytelling','technical_execution','originality','visual_hierarchy']
WEIGHTS = [20,15,15,20,10,10,10]
PROMPT = '''You are a discerning photography editor and constructive critic. Evaluate visible evidence, artistic intention, and genre. Avoid generic praise and score inflation. Do not penalize intentional grain, blur, shadows or unconventional composition. Explain each score specifically. Distinguish editing from reshooting. Do not invent camera settings or claim pixel-level defects from a resized preview. Return only schema-compliant JSON. Scores are subjective editorial judgments, not objective measurements.'''
EXIF_GUIDANCE = (
    "Use the supplied shutter speed, aperture, ISO, and focal length only when they "
    "help explain visible motion, depth of field, noise, or perspective. Treat the "
    "settings as context for technical execution and reshoot advice. Never raise "
    "or lower a score solely because of a setting, and avoid assuming crop factor "
    "or 35 mm equivalent focal length."
)
DEFAULT = {'base_url':'http://127.0.0.1:11434','model':'qwen3.5:latest','timeout':300,'num_ctx':8192,'num_predict':2048,'temperature':0.2,'keep_alive':'10m','max_long_edge':2048,'jpeg_quality':90,'database':'~/.local/share/photoeval/results.db','genre':'general','recursive':True,'use_exif':True}
CONFIG = Path.home()/'.config/photoeval/config.toml'
class Scores(BaseModel):
    composition: int = Field(ge=0,le=100)
    lighting: int = Field(ge=0,le=100)
    color_tonal_quality: int = Field(ge=0,le=100)
    storytelling: int = Field(ge=0,le=100)
    technical_execution: int = Field(ge=0,le=100)
    originality: int = Field(ge=0,le=100)
    visual_hierarchy: int = Field(ge=0,le=100)
class Reasons(BaseModel):
    composition: str
    lighting: str
    color_tonal_quality: str
    storytelling: str
    technical_execution: str
    originality: str
    visual_hierarchy: str
class Evaluation(BaseModel):
    description: str
    artistic_intent: str
    scores: Scores
    score_reasoning: Reasons
    strengths: list[str]
    weaknesses: list[str]
    editing_suggestions: list[str]
    reshoot_suggestions: list[str]
    portfolio_assessment: str
    critique: str
    uncertainties: list[str]

def settings(args):
    c=DEFAULT.copy()
    if CONFIG.exists(): c.update(tomllib.loads(CONFIG.read_text()))
    for k,e in [('base_url','PHOTOEVAL_OLLAMA_URL'),('model','PHOTOEVAL_MODEL')]:
        if e in os.environ: c[k]=os.environ[e]
    for k in ['model','genre','base_url','max_long_edge','recursive','use_exif']:
        if getattr(args,k,None) is not None: c[k]=getattr(args,k)
    return c

def digest(v): return hashlib.sha256(json.dumps(v,sort_keys=True).encode()).hexdigest()
def score(d): return round(sum(d[k]*w for k,w in zip(KEYS,WEIGHTS))/100,2)
def rating(s): return next(t for n,t in [(95,'Exceptional'),(90,'Portfolio'),(80,'Strong'),(70,'Keep'),(60,'Developing'),(40,'Review'),(0,'Weak')] if s>=n)
JPEG_EXT={'.jpg','.jpeg'}
RAW_EXT={'.arw','.dng','.nef','.cr2','.cr3','.raf'}
IMAGE_EXT=JPEG_EXT | RAW_EXT | {'.png','.tif','.tiff','.webp','.heic','.heif'}
def pair_key(p): return (p.parent,p.stem.casefold())
def discover(path,recursive=False,selection='prefer-jpeg'):
    p=Path(path).expanduser().resolve()
    if not p.exists(): raise ValueError(f'Path not found: {p}')
    if p.is_file():
        if p.suffix.lower() not in IMAGE_EXT: raise ValueError(f'Unsupported image: {p}')
        return [p] if selection!='jpeg-only' or p.suffix.lower() in JPEG_EXT else []
    files=sorted(x for x in (p.rglob('*') if recursive else p.iterdir()) if x.is_file() and x.suffix.lower() in IMAGE_EXT)
    if selection=='include-all': return files
    if selection=='jpeg-only': return [x for x in files if x.suffix.lower() in JPEG_EXT]
    jpeg_keys={pair_key(x) for x in files if x.suffix.lower() in JPEG_EXT}
    return [x for x in files if x.suffix.lower() not in RAW_EXT or pair_key(x) not in jpeg_keys]
def preview(p,c):
    source='rendered image'
    if p.suffix.lower() in RAW_EXT:
        import rawpy
        with rawpy.imread(str(p)) as raw:
            im=None
            try:
                thumb=raw.extract_thumb()
                if thumb.format==rawpy.ThumbFormat.JPEG:
                    with Image.open(io.BytesIO(thumb.data)) as embedded:
                        candidate=ImageOps.exif_transpose(embedded).copy()
                    if max(candidate.size)>=c['max_long_edge']:
                        im=candidate; source='RAW embedded JPEG'
            except (rawpy.LibRawError, OSError, ValueError):
                pass
            if im is None:
                im=Image.fromarray(raw.postprocess(use_camera_wb=True,output_bps=8))
                source='RAW conversion' 
    else:
        if p.suffix.lower() in {'.heic','.heif'}:
            from pillow_heif import register_heif_opener
            register_heif_opener()
        with Image.open(p) as original: im=ImageOps.exif_transpose(original).copy()
    if im.info.get('icc_profile'):
        try: im=ImageCms.profileToProfile(im,ImageCms.ImageCmsProfile(io.BytesIO(im.info['icc_profile'])),ImageCms.createProfile('sRGB'),outputMode='RGB')
        except Exception: source+='; color profile conversion failed'
    im=im.convert('RGB'); im.thumbnail((c['max_long_edge'],)*2,Image.Resampling.LANCZOS)
    # Fresh image prevents EXIF/GPS metadata from being transmitted.
    clean=Image.new('RGB',im.size); clean.paste(im); buf=io.BytesIO(); clean.save(buf,format='JPEG',quality=c['jpeg_quality'])
    return base64.b64encode(buf.getvalue()).decode(),source

def db(c):
    p=Path(c['database']).expanduser(); p.parent.mkdir(parents=True,exist_ok=True)
    con=sqlite3.connect(p); con.row_factory=sqlite3.Row
    con.execute('CREATE TABLE IF NOT EXISTS results (path TEXT, cache_key TEXT, model TEXT, genre TEXT, score REAL, result TEXT, seconds REAL, created TEXT, PRIMARY KEY(path,cache_key))'); return con

def models(client):
    r=client.get('/api/tags'); r.raise_for_status(); return r.json()['models']
def exposure_settings(path):
    if path.suffix.lower() in {'.heic', '.heif'}:
        from pillow_heif import register_heif_opener
        register_heif_opener()
    try:
        with Image.open(path) as image:
            exif = image.getexif()
            nested = exif.get_ifd(ExifTags.IFD.Exif)
            settings = {}
            for tag, name in (
                (33434, 'shutter_seconds'), (33437, 'aperture_f_number'),
                (34855, 'iso'), (37386, 'focal_length_mm'),
            ):
                value = nested.get(tag, exif.get(tag))
                if isinstance(value, Real) and not isinstance(value, bool):
                    number = float(value)
                    if isfinite(number) and number > 0:
                        settings[name] = number
            return settings
    except (OSError, ValueError, TypeError, SyntaxError, KeyError, OverflowError):
        return {}


def evaluate_one(client,con,p,c,model_info,force=False,*,use_exif=None):
    if use_exif is None:
        use_exif = c.get('use_exif', True)
    with p.open('rb') as f: filehash=hashlib.file_digest(f,'sha256').hexdigest()
    exposure = exposure_settings(p) if use_exif else {}
    key_parts = [filehash,model_info.get('digest'),c['model'],c['genre'],c['max_long_edge'],c['jpeg_quality'],c['num_ctx'],c['num_predict'],c['temperature'],PROMPT,WEIGHTS,Evaluation.model_json_schema()]
    if exposure:
        key_parts.extend([EXIF_GUIDANCE, exposure])
    key = digest(key_parts)
    old=con.execute('SELECT * FROM results WHERE path=? AND cache_key=?',(str(p),key)).fetchone()
    if old and not force: return dict(old),True
    image,source=preview(p,c)
    payload={'model':c['model'],'messages':[{'role':'system','content':PROMPT},{'role':'user','content':f'Evaluate this photograph. Genre: {c["genre"]}. Preview source: {source}.','images':[image]}],'format':Evaluation.model_json_schema(),'stream':False,'think':False,'keep_alive':c['keep_alive'],'options':{k:c[k] for k in ['num_ctx','num_predict','temperature']}}
    if exposure:
        payload['messages'][0]['content'] += ' ' + EXIF_GUIDANCE
        payload['messages'][1]['content'] += ' Camera settings: ' + json.dumps(exposure, sort_keys=True)
    start=time.monotonic()
    for attempt in range(2):
        try:
            r=client.post('/api/chat',json=payload); r.raise_for_status(); data=r.json(); result=Evaluation.model_validate_json(data['message']['content']).model_dump(); break
        except (ValidationError, httpx.TransportError, KeyError, ValueError):
            if attempt: raise
            payload['messages'][1]['content']+=' Return complete valid JSON only.'; time.sleep(1)
    result['preview_source']=source; result['model_digest']=model_info.get('digest'); result['metrics']={k:data.get(k) for k in ['total_duration','eval_count','eval_duration','prompt_eval_count']}
    if exposure:
        result['exposure_settings'] = exposure
    row=(str(p),key,c['model'],c['genre'],score(result['scores']),json.dumps(result),time.monotonic()-start,datetime.now(timezone.utc).isoformat())
    con.execute('INSERT OR REPLACE INTO results VALUES (?,?,?,?,?,?,?,?)',row); con.commit()
    return dict(con.execute('SELECT * FROM results WHERE path=? AND cache_key=?',(str(p),key)).fetchone()),False

def evaluate_batch(client, paths, config, model_info, force, workers):
    def evaluate(path):
        # SQLite connections belong to the thread using them. Each result commits
        # on completion, and the connection stays out of a write transaction during inference.
        with closing(db(config)) as connection:
            return evaluate_one(client, connection, path, config, model_info, force)

    remaining = iter(paths)
    with ThreadPoolExecutor(max_workers=workers) as executor:
        pending = {
            executor.submit(evaluate, path): path
            for path in (next(remaining, None) for _ in range(workers))
            if path is not None
        }
        while pending:
            completed, _ = wait(pending, return_when=FIRST_COMPLETED)
            for future in completed:
                yield pending.pop(future), future
                path = next(remaining, None)
                if path is not None:
                    pending[executor.submit(evaluate, path)] = path


def rows_for(con,path,model=None,selection="prefer-jpeg"):
    p=Path(path).expanduser().resolve(); out=[]; seen=set()
    for row in con.execute('SELECT * FROM results ORDER BY created DESC'):
        r=dict(row); q=Path(r['path']); k=(q,r['model'],r['genre'])
        if (q==p or p in q.parents) and (not model or r['model']==model) and k not in seen: out.append(r); seen.add(k)
    if p.is_dir() and selection!='include-all':
        if selection=='jpeg-only': out=[r for r in out if Path(r['path']).suffix.lower() in JPEG_EXT]
        else:
            keys={pair_key(x) for x in discover(p,True,'jpeg-only')}
            out=[r for r in out if Path(r['path']).suffix.lower() not in RAW_EXT or pair_key(Path(r['path'])) not in keys]
    return sorted(out,key=lambda r:r['score'],reverse=True)
def table(rows):
    t=Table('Photo','Model','Genre','Score','Rating','Seconds')
    for r in rows: t.add_row(Path(r['path']).name,r['model'],r['genre'],str(r['score']),rating(r['score']),f"{r['seconds']:.1f}")
    console.print(t)
def report(rows,fmt,out,c,source):
    out=Path(out).expanduser(); out.parent.mkdir(parents=True,exist_ok=True)
    records=[{**r,'result':json.loads(r['result']),'rating':rating(r['score'])} for r in rows]
    if fmt=='json': out.write_text(json.dumps(records,indent=2))
    elif fmt=='csv':
        with out.open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=['path','model','genre','score','rating','seconds',*KEYS,'critique']); w.writeheader()
            for r in records:
                d={k:r[k] for k in ['path','model','genre','score','rating','seconds']}; d.update(r['result']['scores']); d['critique']=r['result']['critique']; w.writerow(d)
    else:
        def thumbnail(path):
            return preview(path, {**c, 'max_long_edge': 480})[0]

        out.write_text(render_html(records, thumbnail, source), encoding='utf-8')
    console.print(f'Report: {out}')

def main():
    parser=argparse.ArgumentParser(prog='photoeval'); sub=parser.add_subparsers(dest='command',required=True)
    for name in ['doctor','models','evaluate','benchmark','rank','show','report','config']:
        a = sub.add_parser(name)
        a.add_argument('--base-url')
        model_options = a.add_mutually_exclusive_group() if name == 'evaluate' else a
        model_options.add_argument('--model')
        if name == 'evaluate':
            model_options.add_argument('--models', help='Comma-separated models, run in order')
        if name in ['evaluate','benchmark','rank','show','report']: a.add_argument('path')
        if name in ['evaluate','benchmark']:
            a.add_argument('--use-exif', action='store_true', default=None,
                           help='Include exposure settings (enabled by default)')
            a.add_argument('--genre'); a.add_argument('--max-long-edge',type=int); a.add_argument('--recursive',action='store_true',default=None); a.add_argument('--limit',type=int); a.add_argument('--force',action='store_true'); a.add_argument('--resume',action='store_true'); a.add_argument('--dry-run',action='store_true')
        if name in ['evaluate','benchmark','rank','report']:
            group=a.add_mutually_exclusive_group()
            for mode in ['prefer-jpeg','jpeg-only','include-all']:
                group.add_argument('--'+mode,dest='selection',action='store_const',const=mode)
            a.set_defaults(selection='prefer-jpeg')
        if name=='benchmark': a.add_argument('--models',required=True)
        if name=='rank': a.add_argument('--top',type=int,default=10)
        if name=='report': a.add_argument('--format',choices=['html','csv','json'],default='html'); a.add_argument('--output')
        if name=='config': a.add_argument('action',choices=['show','init'])
    args=parser.parse_args(); c=settings(args)
    try:
        if args.command=='config':
            if args.action=='init':
                CONFIG.parent.mkdir(parents=True,exist_ok=True)
                with CONFIG.open('x') as f: f.write('\n'.join(f'{k} = {json.dumps(v)}' for k,v in DEFAULT.items())+'\n')
                console.print(str(CONFIG))
            else: console.print_json(data=c)
            return 0
        if args.command in ['rank','show','report']:
            with db(c) as con: rows=rows_for(con,args.path,args.model,getattr(args,"selection","include-all"))
            if args.command=='rank': table(rows[:args.top])
            elif args.command=='show':
                for r in rows: console.print_json(data={**r,'result':json.loads(r['result'])})
            else:
                output = args.output
                if output is None:
                    source = Path(args.path).expanduser()
                    if not source.exists():
                        raise ValueError(f'Path not found: {source}. Use --output to export saved results elsewhere.')
                    folder = source if source.is_dir() else source.parent
                    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
                    output = folder / f'report-{timestamp}.{args.format}'
                report(rows, args.format, output, c, args.path)
            return 0
        if args.command in ['evaluate','benchmark']:
            names = [name.strip() for name in args.models.split(',')] if args.models is not None else [c['model']]
            if not all(names):
                raise ValueError('--models requires non-empty, comma-separated model names')
            all_paths=discover(args.path,c['recursive'],'include-all')
            selected=discover(args.path,c['recursive'],args.selection)
            paths=selected[:args.limit]
            console.print(f'Selection: {args.selection} | Skipped by format policy: {len(all_paths)-len(selected)}')
            console.print(f'{len(paths)} images · {c["base_url"]}')
            if args.dry_run:
                for p in paths: console.print(str(p),markup=False)
                return 0
        with httpx.Client(base_url=c['base_url'],timeout=c['timeout'],trust_env=False) as client:
            available=models(client); lookup={m['name']:m for m in available}
            if args.command in ['doctor','models']:
                console.print(f'Connected: {c["base_url"]}'); console.print_json(data=available)
                if args.command=='doctor':
                    with db(c): pass
                    console.print(f'Database ready. Default model: {c["model"]}; installed: {c["model"] in lookup}')
                return 0
            for name in names:
                if name not in lookup:
                    raise ValueError(f'Model not installed: {name}')
            failures = cached = 0
            results = []
            workers = 1 if args.command == 'benchmark' else 2
            for name in names:
                config = {**c, 'model': name}
                batch = evaluate_batch(client, paths, config, lookup[name], args.force, workers)
                with closing(batch):
                    for path, future in track(batch, total=len(paths), description=name):
                        try:
                            result, hit = future.result()
                            results.append(result)
                            cached += hit
                        except Exception as exc:
                            failures += 1
                            console.print(
                                f'Failed: {path.name}: {type(exc).__name__}: {str(exc)[:250]}',
                                markup=False,
                            )
            table(sorted(results,key=lambda r:r['score'],reverse=True)[:20]); console.print(f'Completed: {len(results)} | Cached: {cached} | Failed: {failures}'); return int(failures>0)
    except KeyboardInterrupt: console.print('Interrupted. Completed results saved.'); return 130
    except Exception as e: console.print(f'Error: {e}',markup=False); return 1
if __name__=='__main__': sys.exit(main())
