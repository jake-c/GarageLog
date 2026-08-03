"""Business logic layer: validates input and coordinates repository calls."""
from typing import Optional

from models.vehicle import Vehicle
from repositories.vehicle_repository import VehicleRepository


class VehicleService:
    def __init__(self, repository: Optional[VehicleRepository] = None):
        # Same injection pattern as the repository — tests pass a fake repository here
        # so service logic can be verified without touching Mongo at all.
        self._repository = repository if repository is not None else VehicleRepository()

    def list_vehicles(self) -> list:
        return self._repository.list_all()

    def get_vehicle(self, vehicle_id: str) -> dict:
        return self._repository.get_by_id(vehicle_id)

    def create_vehicle(self, data: dict) -> dict:
        # Vehicle(**data) raises pydantic.ValidationError on bad input, before anything
        # is written to the database. model_dump() turns it back into a plain dict,
        # since the repository only ever deals in dicts.
        vehicle = Vehicle(**data)
        # Turn it back into a dict and pass it to the repository, which adds timestamps and inserts it.
        # Dict = json-serializable, so the returned document can be json.dumps()'d directly.
        return self._repository.create(vehicle.model_dump())

    def update_vehicle(self, vehicle_id: str, data: dict) -> dict:
        self._repository.get_by_id(vehicle_id)  # surface 404 before validating input
        vehicle = Vehicle(**data)
        return self._repository.update(vehicle_id, vehicle.model_dump())

    def delete_vehicle(self, vehicle_id: str) -> None:
        self._repository.delete(vehicle_id)
