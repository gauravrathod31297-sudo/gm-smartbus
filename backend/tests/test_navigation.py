from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app import navigation


def test_road_route_returns_road_geometry_and_maneuvers(monkeypatch):
    monkeypatch.setattr(navigation, 'settings', lambda: SimpleNamespace(road_router_url='http://road-router:5000'))
    called = {}

    class Reply:
        def raise_for_status(self): pass
        def json(self):
            return {'code': 'Ok', 'routes': [{'distance': 2450.4, 'duration': 321.9,
                'geometry': {'coordinates': [[70.8, 22.3], [70.81, 22.31], [70.82, 22.32]]},
                'legs': [{'steps': [{'name': 'Main Road', 'distance': 300,
                    'maneuver': {'type': 'turn', 'modifier': 'left', 'location': [70.81, 22.31]}}]}]}],
                'waypoints': [{'location': [70.8, 22.3], 'distance': 12}]}

    def fake_get(url, **kwargs):
        called['url'] = url
        called['params'] = kwargs['params']
        return Reply()

    monkeypatch.setattr(navigation.httpx, 'get', fake_get)
    result = navigation.road_route(22.3, 70.8, 22.32, 70.82)
    assert result['available'] is True
    assert result['geometry'][1] == [70.81, 22.31]
    assert result['distance_m'] == 2450 and result['duration_s'] == 322
    assert result['steps'][0]['modifier'] == 'left'
    assert '/route/v1/driving/70.800000,22.300000;70.820000,22.320000' in called['url']
    assert called['params']['geometries'] == 'geojson'


def test_unavailable_router_never_returns_fake_road(monkeypatch):
    monkeypatch.setattr(navigation, 'settings', lambda: SimpleNamespace(road_router_url=''))
    assert navigation.road_route(22.3, 70.8, 22.4, 70.9) == {
        'available': False, 'reason': 'Road routing is not configured'}
    with pytest.raises(HTTPException) as error:
        navigation.road_route(float('nan'), 70.8, 22.4, 70.9)
    assert error.value.status_code == 422
