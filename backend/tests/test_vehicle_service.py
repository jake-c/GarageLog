import pytest
from pydantic import ValidationError

from repositories.vehicle_repository import NotFoundError
from services.vehicle_service import VehicleService


class FakeRepository:
    """Minimal in-memory stand-in for VehicleRepository, isolating service tests from Mongo."""

    def __init__(self):
        self._vehicles = {}
        self._next_id = 1

    def list_all(self):
        return list(self._vehicles.values())

    def get_by_id(self, vehicle_id):
        if vehicle_id not in self._vehicles:
            raise NotFoundError(vehicle_id)
        return self._vehicles[vehicle_id]

    def create(self, document):
        vehicle_id = str(self._next_id)
        self._next_id += 1
        record = {**document, "id": vehicle_id}
        self._vehicles[vehicle_id] = record
        return record

    def update(self, vehicle_id, updates):
        existing = self.get_by_id(vehicle_id)
        existing.update(updates)
        return existing

    def delete(self, vehicle_id):
        self.get_by_id(vehicle_id)
        del self._vehicles[vehicle_id]


@pytest.fixture
def service():
    return VehicleService(repository=FakeRepository())


def test_create_vehicle_success(service):
    created = service.create_vehicle(
        {"make": "Honda", "model": "Civic", "year": 2020, "mileage": 15000}
    )
    assert created["make"] == "Honda"


def test_create_vehicle_missing_field(service):
    with pytest.raises(ValidationError):
        service.create_vehicle({"make": "Honda", "model": "Civic", "year": 2020})


def test_create_vehicle_bad_type(service):
    with pytest.raises(ValidationError):
        service.create_vehicle(
            {"make": "Honda", "model": "Civic", "year": "not-a-number", "mileage": 15000}
        )


def test_get_vehicle_not_found(service):
    with pytest.raises(NotFoundError):
        service.get_vehicle("missing")


def test_update_vehicle(service):
    created = service.create_vehicle(
        {"make": "Honda", "model": "Civic", "year": 2020, "mileage": 15000}
    )
    updated = service.update_vehicle(
        created["id"], {"make": "Honda", "model": "Civic", "year": 2020, "mileage": 16000}
    )
    assert updated["mileage"] == 16000


def test_update_vehicle_not_found(service):
    with pytest.raises(NotFoundError):
        service.update_vehicle(
            "missing", {"make": "Honda", "model": "Civic", "year": 2020, "mileage": 16000}
        )


def test_delete_vehicle(service):
    created = service.create_vehicle(
        {"make": "Honda", "model": "Civic", "year": 2020, "mileage": 15000}
    )
    service.delete_vehicle(created["id"])
    with pytest.raises(NotFoundError):
        service.get_vehicle(created["id"])
