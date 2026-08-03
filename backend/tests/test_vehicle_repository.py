import pytest
from bson import ObjectId

from repositories.vehicle_repository import InvalidIdError, NotFoundError, VehicleRepository


@pytest.fixture
def repo():
    mongomock = pytest.importorskip("mongomock")
    collection = mongomock.MongoClient().db.vehicles
    return VehicleRepository(collection=collection)


def test_create_and_get_by_id(repo):
    created = repo.create({"make": "Honda", "model": "Civic", "year": 2020, "mileage": 15000})
    fetched = repo.get_by_id(created["id"])
    assert fetched["make"] == "Honda"
    assert "createdAt" in fetched and "updatedAt" in fetched


def test_list_all(repo):
    repo.create({"make": "Honda", "model": "Civic", "year": 2020, "mileage": 15000})
    repo.create({"make": "Toyota", "model": "Corolla", "year": 2019, "mileage": 30000})
    assert len(repo.list_all()) == 2


def test_get_by_id_not_found(repo):
    with pytest.raises(NotFoundError):
        repo.get_by_id(str(ObjectId()))


def test_get_by_id_invalid_id(repo):
    with pytest.raises(InvalidIdError):
        repo.get_by_id("not-an-object-id")


def test_update(repo):
    created = repo.create({"make": "Honda", "model": "Civic", "year": 2020, "mileage": 15000})
    updated = repo.update(created["id"], {"mileage": 16000})
    assert updated["mileage"] == 16000


def test_update_not_found(repo):
    with pytest.raises(NotFoundError):
        repo.update(str(ObjectId()), {"mileage": 1})


def test_delete(repo):
    created = repo.create({"make": "Honda", "model": "Civic", "year": 2020, "mileage": 15000})
    repo.delete(created["id"])
    with pytest.raises(NotFoundError):
        repo.get_by_id(created["id"])


def test_delete_not_found(repo):
    with pytest.raises(NotFoundError):
        repo.delete(str(ObjectId()))
