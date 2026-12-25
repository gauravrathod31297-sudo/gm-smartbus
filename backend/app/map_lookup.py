"""Bounded Google Maps link parsing and low-volume place search."""
import re
import json
import hashlib
import math
from html import unescape
from urllib.parse import urljoin, urlparse, parse_qs, unquote
import httpx
from redis import Redis
from fastapi import HTTPException
from .config import settings
from .security import rate_limit

GOOGLE_HOSTS={'google.com','www.google.com','maps.google.com','google.co.in','www.google.co.in','maps.google.co.in','maps.app.goo.gl','goo.gl'}
SHORT_HOSTS={'maps.app.goo.gl','goo.gl'}
COORD=re.compile(r'(-?\d{1,2}(?:\.\d+)?)\s*,\s*(-?\d{1,3}(?:\.\d+)?)')

def _safe_url(raw):
    try:
        url=urlparse(raw.strip())
        port=url.port
    except ValueError: raise HTTPException(422,'Invalid Google Maps link')
    if url.scheme!='https' or url.hostname not in GOOGLE_HOSTS or port not in (None,443) or url.username or url.password:
        raise HTTPException(422,'Only HTTPS Google Maps links are accepted')
    if url.hostname=='goo.gl' and not url.path.startswith('/maps/'):
        raise HTTPException(422,'Only Google Maps links are accepted')
    if len(raw)>2048: raise HTTPException(422,'Google Maps link is too long')
    return url

def _coordinates(url):
    source=unquote(url.path+url.query+url.fragment)
    match=re.search(r'!3d(-?\d+(?:\.\d+)?)!4d(-?\d+(?:\.\d+)?)',source)
    if match:
        lat,lon=map(float,match.groups())
        if -90<=lat<=90 and -180<=lon<=180: return {'latitude':lat,'longitude':lon}
    parts=parse_qs(url.query)
    candidates=[parts.get(k,[''])[0] for k in ('query','q','ll','center','destination','daddr')]
    candidates += [unquote(url.path),unquote(url.fragment)]
    for candidate in candidates:
        match=COORD.search(candidate)
        if not match: continue
        lat,lon=map(float,match.groups())
        if -90<=lat<=90 and -180<=lon<=180: return {'latitude':lat,'longitude':lon}
    raise HTTPException(422,'This link has no coordinates. Search for the place on the map instead.')

def resolve_google_link(raw):
    url=_safe_url(raw)
    if url.hostname not in SHORT_HOSTS: return _coordinates(url)
    current=raw
    try:
        with httpx.Client(timeout=8,follow_redirects=False,trust_env=False) as client:
            for _ in range(8):
                url=_safe_url(current)
                response=client.get(current,headers={'User-Agent':'Mozilla/5.0 (compatible; GM-SmartBus/1.0)'},follow_redirects=False)
                if response.status_code in (301,302,303,307,308):
                    current=urljoin(current,response.headers.get('location',''))
                    _safe_url(current)
                    if urlparse(current).hostname not in SHORT_HOSTS: return _coordinates(urlparse(current))
                    continue
                if url.hostname not in SHORT_HOSTS: return _coordinates(url)
                # Some Google share links return a small HTML redirect instead of HTTP 302.
                body=unescape(response.text[:65536]).replace('\\/','/')
                target=re.search(r'https://(?:www\.)?google\.(?:com|co\.in)/maps/[^\s"\'<>]+',body)
                if target:
                    destination=_safe_url(target.group(0))
                    return _coordinates(destination)
                raise HTTPException(422,'Google link did not include a map pin. Use a Share link for a dropped pin or enter coordinates.')
    except httpx.HTTPError as exc:
        raise HTTPException(503,'Google link could not be opened. Try a full Maps link or enter coordinates.') from exc
    raise HTTPException(422,'Google short link has too many redirects')

def search_places(query):
    endpoint=settings().place_search_url
    cache=Redis.from_url(settings().redis_url)
    cache_key='place-search:'+hashlib.sha256((endpoint+'\n'+query.strip().casefold()).encode()).hexdigest()
    cached=cache.get(cache_key)
    if cached is not None: return json.loads(cached)
    rate_limit('map-search-global',1,1)
    try:
        response=httpx.get(endpoint,params={'q':query,'limit':5,'lang':'en'},timeout=6,
            headers={'User-Agent':f'GM-SmartBus/1.0 (+{settings().app_origin})','Referer':settings().app_origin.rstrip('/')+'/'},
            follow_redirects=False,trust_env=False)
        response.raise_for_status()
        features=response.json()['features']
        rows=[]
        for feature in features[:5]:
            lon,lat=map(float,feature['geometry']['coordinates'][:2])
            if not math.isfinite(lat) or not math.isfinite(lon) or not (-90<=lat<=90 and -180<=lon<=180):continue
            props=feature['properties']
            name=str(props.get('name') or props.get('street') or props.get('city') or 'Map location')[:120]
            address=', '.join(str(props[key]) for key in ('name','street','city','state','country') if props.get(key))[:240]
            rows.append({'name':name,'address':address or name,'latitude':lat,'longitude':lon})
        cache.setex(cache_key,86400 if rows else 3600,json.dumps(rows,ensure_ascii=False))
        return rows
    except (httpx.HTTPError,ValueError,KeyError,TypeError) as exc:
        raise HTTPException(503,'Map search is temporarily unavailable') from exc
