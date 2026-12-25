"""Fetch the free Sentinel-2 pictures and check them against the published SHA-256."""
import hashlib,json,sys,urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
here=Path(__file__).resolve().parent
ITEMS=('S2B_T42QXL_20251115T055609_L2A','S2C_T42QXM_20251210T055241_L2A')
B='https://e84-earth-search-sentinel-data.s3.us-west-2.amazonaws.com/'
def head(u,**h): return urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'imagery-fetch',**h}),timeout=60)
def one(item):
    d=json.load(head(f'https://earth-search.aws.element84.com/v1/collections/sentinel-2-c1-l2a/items/{item}'))
    v=d['assets']['visual']; assert v['href'].startswith(B); n=v['file:size']; out=here/'source'/(item+'.tif'); part=16*2**20
    (here/'source'/(item+'.json')).write_text(json.dumps({'id':item,'datetime':d['properties']['datetime'],'href':v['href'],'size':n,'checksum':v['file:checksum']},indent=1))
    if not(out.exists() and out.stat().st_size==n):
        with open(out,'wb') as f: f.truncate(n)
        def get(a):
            for t in range(4):
                try: b=head(v['href'],Range=f'bytes={a}-{min(a+part,n)-1}').read(); break
                except OSError:
                    if t==3: raise
            with open(out,'r+b') as f: f.seek(a); f.write(b)
        with ThreadPoolExecutor(8) as p: list(p.map(get,range(0,n,part)))
    s=hashlib.sha256(out.read_bytes()).hexdigest(); assert v['file:checksum'] in('1220'+s,s),(item,'checksum differs',v['file:checksum'][:8])
    return item,round(n/1e6),'MB, checksum right'
with ThreadPoolExecutor(2) as p:
    for r in p.map(one,ITEMS): print(*r)
