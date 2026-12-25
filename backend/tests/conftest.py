import pytest
from redis import Redis
from app.config import settings

@pytest.fixture(autouse=True)
def isolate_rate_limits():
    # Integration stack only. Do not erase queues or any persisted application data.
    r=Redis.from_url(settings().redis_url)
    keys=list(r.scan_iter('limit:*'))
    if keys: r.delete(*keys)
