import unittest, tempfile, base64, io
from pathlib import Path
from PIL import Image
from photoeval.cli import score, rating, preview, DEFAULT, discover, db, evaluate_one, Evaluation
import httpx
class Core(unittest.TestCase):
    def test_score(self):
        from photoeval.cli import KEYS
        self.assertEqual(score(dict.fromkeys(KEYS,80)),80)
        self.assertEqual(rating(90),'Portfolio')
    def test_preview_and_cache(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'a.jpg'; Image.new('RGB',(100,50)).save(p); original=p.read_bytes()
            c={**DEFAULT,'database':str(Path(d)/'db.sqlite'),'max_long_edge':40}
            b,_=preview(p,c); self.assertEqual(Image.open(io.BytesIO(base64.b64decode(b))).size,(40,20)); self.assertEqual(discover(d),[p])
            from photoeval.cli import KEYS
            result={k:'text' for k in ['description','artistic_intent','portfolio_assessment','critique']}; result.update({k:[] for k in ['strengths','weaknesses','editing_suggestions','reshoot_suggestions','uncertainties']}); result['scores']=dict.fromkeys(KEYS,80); result['score_reasoning']=dict.fromkeys(KEYS,'reason')
            import json
            def handler(req): return httpx.Response(200,json={'message':{'content':json.dumps(result)}})
            with httpx.Client(base_url='http://test',transport=httpx.MockTransport(handler)) as client, db(c) as con:
                r,hit=evaluate_one(client,con,p,c,{'digest':'test'}); self.assertFalse(hit); self.assertEqual(r['score'],80)
                _,hit=evaluate_one(client,con,p,c,{'digest':'test'}); self.assertTrue(hit)
            self.assertEqual(p.read_bytes(),original)
if __name__=='__main__': unittest.main()

class Selection(unittest.TestCase):
    def test_jpeg_preference(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); (p/'sub').mkdir()
            for name in ['A.ARW','a.JPG','b.NEF','c.jpeg','sub/a.ARW','d.PNG']:
                (p/name).touch()
            self.assertEqual({x.name for x in discover(p)}, {'a.JPG','b.NEF','c.jpeg','d.PNG'})
            self.assertIn(p/'sub/a.ARW',discover(p,True))
            self.assertEqual(len(discover(p,True,'include-all')),6)
            self.assertEqual({x.name for x in discover(p,True,'jpeg-only')},{'a.JPG','c.jpeg'})
            self.assertEqual(discover(p/'A.ARW'),[p/'A.ARW'])
            self.assertEqual(discover(p/'A.ARW',selection='jpeg-only'),[])
