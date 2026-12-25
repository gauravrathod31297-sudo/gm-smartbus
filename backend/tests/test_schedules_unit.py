"""Schedule input checks without touching production databases."""
import pytest
from pydantic import ValidationError

from app.schedules import Service, ServiceBatch


def test_service_allows_exact_departure_and_windows():
    exact = Service(direction='up',departure_from='05:00',arrival_by='06:00',label='First shift')
    window = Service(direction='down',departure_from='09:15',departure_to='09:30',days=[0,4])
    assert exact.arrival_by.hour == 6
    assert exact.days == list(range(7))
    assert window.days == [0,4]


@pytest.mark.parametrize('change',[
    {'departure_to':'04:59'}, {'arrival_by':'05:00'}, {'days':[]},
    {'days':[0,0]}, {'days':[7]}, {'direction':'sideways'},
])
def test_service_rejects_invalid_windows_and_days(change):
    with pytest.raises(ValidationError):
        Service(**{'direction':'up','departure_from':'05:00',**change})


def test_bulk_limited_to_sixteen_services():
    item = Service(direction='up',departure_from='05:00')
    assert len(ServiceBatch(services=[item]*8).services) == 8
    with pytest.raises(ValidationError):
        ServiceBatch(services=[item]*17)
