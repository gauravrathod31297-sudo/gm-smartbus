import pytest
from fastapi import HTTPException
from app.map_lookup import resolve_google_link, search_places

@pytest.mark.parametrize('url,lat,lon',[
 ('https://www.google.com/maps/search/?api=1&query=23.022500%2C72.571400',23.0225,72.5714),
 ('https://www.google.com/maps/place/Station/@23.0,72.0,16z/data=!3d23.0300!4d72.5800',23.03,72.58),
 ('https://www.google.com/maps?q=23.0225,72.5714',23.0225,72.5714),
 ('https://www.google.co.in/maps/place/Station/@23.0225012345,72.5714567890,17z',23.0225012345,72.571456789),
 ('https://www.google.com/maps/search/?api=1&query=23.0225012345%2C72.5714567890',23.0225012345,72.571456789),
])
def test_google_coordinate_links(url,lat,lon):
    assert resolve_google_link(url)=={'latitude':lat,'longitude':lon}

@pytest.mark.parametrize('url',[
 'http://www.google.com/maps?q=23,72',
 'https://evil.example/maps?q=23,72',
 'https://google.com.evil.example/maps?q=23,72',
 'https://goo.gl/not-maps',
 'https://www.google.com/maps/search/?api=1&query=station',
])
def test_untrusted_or_ambiguous_links_rejected(url):
    with pytest.raises(HTTPException): resolve_google_link(url)

def test_short_link_redirect_is_host_restricted(monkeypatch):
    class Reply:
        status_code=302
        headers={'location':'https://evil.example/location'}
    class Client:
        def __init__(self,**kwargs): pass
        def __enter__(self): return self
        def __exit__(self,*args): pass
        def get(self,*args,**kwargs): return Reply()
    monkeypatch.setattr('app.map_lookup.httpx.Client',Client)
    with pytest.raises(HTTPException): resolve_google_link('https://maps.app.goo.gl/abc123')

def test_short_link_html_map_redirect(monkeypatch):
    class Reply:
        status_code=200
        text='<meta content="https://www.google.com/maps/place/Station/@23.0225012345,72.5714567890,17z">'
        headers={}
    class Client:
        def __init__(self,**kwargs): pass
        def __enter__(self): return self
        def __exit__(self,*args): pass
        def get(self,*args,**kwargs): return Reply()
    monkeypatch.setattr('app.map_lookup.httpx.Client',Client)
    assert resolve_google_link('https://maps.app.goo.gl/abc123')=={'latitude':23.0225012345,'longitude':72.571456789}

def test_place_search_uses_photon_and_caches_repeat_queries(monkeypatch):
    saved={};requests=[];limits=[]
    class Cache:
        def get(self,key):return saved.get(key)
        def setex(self,key,ttl,value):saved[key]=value;assert ttl==86400
    class Reply:
        def raise_for_status(self):pass
        def json(self):return {'features':[{'geometry':{'coordinates':[72.571456789,23.0225012345]},'properties':{'name':'Station','city':'Ahmedabad','country':'India'}}]}
    def get(url,**kwargs):
        requests.append((url,kwargs['params']))
        return Reply()
    monkeypatch.setattr('app.map_lookup.Redis.from_url',lambda _:Cache())
    monkeypatch.setattr('app.map_lookup.rate_limit',lambda *args:limits.append(args))
    monkeypatch.setattr('app.map_lookup.httpx.get',get)
    expected=[{'name':'Station','address':'Station, Ahmedabad, India','latitude':23.0225012345,'longitude':72.571456789}]
    assert search_places('Station')==expected
    assert search_places(' station ')==expected
    assert len(requests)==1 and requests[0][0].endswith('/api/')
    assert len(limits)==1
