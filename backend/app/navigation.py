"""Authenticated road navigation backed by a private OSRM instance."""
import math
from urllib.parse import urlparse

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request

from .config import settings
from .fleet import device_scope, fleet_scope
from .security import digest, principal, rate_limit, require

router = APIRouter()


def road_route(origin_lat: float, origin_lon: float, stop_lat: float, stop_lon: float):
    """Return real road geometry and maneuvers; never invent a straight road."""
    for latitude, longitude in ((origin_lat, origin_lon), (stop_lat, stop_lon)):
        if not math.isfinite(latitude) or not math.isfinite(longitude) or not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
            raise HTTPException(422, 'Invalid navigation coordinates')
    base = settings().road_router_url.rstrip('/')
    parsed = urlparse(base)
    if parsed.scheme not in ('http', 'https') or not parsed.netloc:
        return {'available': False, 'reason': 'Road routing is not configured'}
    coordinates = f'{origin_lon:.6f},{origin_lat:.6f};{stop_lon:.6f},{stop_lat:.6f}'
    try:
        response = httpx.get(f'{base}/route/v1/driving/{coordinates}',
            params={'steps': 'true', 'geometries': 'geojson', 'overview': 'full'},
            timeout=5, follow_redirects=False, trust_env=False)
        response.raise_for_status()
        result = response.json()
        if result.get('code') != 'Ok' or not result.get('routes'):
            return {'available': False, 'reason': 'No drivable road route found'}
        route = result['routes'][0]
        geometry = route['geometry']['coordinates']
        if len(geometry) < 2 or len(geometry) > 20000:
            raise ValueError('Invalid road geometry')
        steps = []
        for leg in route.get('legs', []):
            for step in leg.get('steps', []):
                maneuver = step.get('maneuver', {})
                steps.append({'road': str(step.get('name') or 'Unnamed road')[:120],
                    'type': str(maneuver.get('type') or '')[:40],
                    'modifier': str(maneuver.get('modifier') or '')[:40],
                    'distance_m': round(float(step.get('distance') or 0)),
                    'location': maneuver.get('location')})
        waypoints = result.get('waypoints') or []
        return {'available': True, 'geometry': geometry,
            'distance_m': round(float(route['distance'])),
            'duration_s': round(float(route['duration'])), 'steps': steps,
            'snapped_origin': waypoints[0].get('location') if waypoints else None,
            'snap_distance_m': round(float(waypoints[0].get('distance') or 0)) if waypoints else None}
    except (httpx.HTTPError, ValueError, KeyError, TypeError, IndexError):
        return {'available': False, 'reason': 'Road routing is temporarily unavailable'}


@router.get('/fleet/navigation')
def dashboard_navigation(origin_lat: float = Query(..., ge=-90, le=90),
                         origin_lon: float = Query(..., ge=-180, le=180),
                         stop_lat: float = Query(..., ge=-90, le=90),
                         stop_lon: float = Query(..., ge=-180, le=180),
                         workspace: str | None = None, user=Depends(principal)):
    require(user, 'tracking.read')
    with fleet_scope(user, workspace):
        rate_limit('road-navigation-user:' + str(user['id']), 120, 60)
        return road_route(origin_lat, origin_lon, stop_lat, stop_lon)


@router.get('/device/navigation')
def device_navigation(request: Request,
                      origin_lat: float = Query(..., ge=-90, le=90),
                      origin_lon: float = Query(..., ge=-180, le=180),
                      stop_lat: float = Query(..., ge=-90, le=90),
                      stop_lon: float = Query(..., ge=-180, le=180)):
    with device_scope(request):
        rate_limit('road-navigation-device:' + digest(request.headers.get('authorization', '')), 120, 60)
        return road_route(origin_lat, origin_lon, stop_lat, stop_lon)
