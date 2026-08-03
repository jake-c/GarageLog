"""Data access layer for the vehicles collection (all pymongo calls live here)."""
from datetime import datetime, timezone
from typing import Optional

from bson import ObjectId
from bson.errors import InvalidId
from pymongo.collection import Collection

from database import get_db


class NotFoundError(Exception):
    """Raised when a vehicle document doesn't exist."""


class InvalidIdError(Exception):
    """Raised when a provided vehicle id isn't a valid ObjectId."""


def _to_object_id(vehicle_id: str) -> ObjectId:
    try:
        return ObjectId(vehicle_id)
    except (InvalidId, TypeError):
        raise InvalidIdError(f"'{vehicle_id}' is not a valid vehicle id")


def _serialize(doc: dict) -> dict:
    # Mongo's _id (an ObjectId, not JSON-serializable) becomes a plain string "id" field
    # so every document returned from this repository is safe to json.dumps() as-is.
    doc = dict(doc)
    doc["id"] = str(doc.pop("_id"))
    return doc


class VehicleRepository:
    def __init__(self, collection: Optional[Collection] = None):
        # Accepting an injected collection is what lets tests pass in a mongomock
        # collection instead of hitting a real database.
        self._collection = collection if collection is not None else get_db()["vehicle"]

    def list_all(self) -> list:
        return [_serialize(doc) for doc in self._collection.find()]

    def get_by_id(self, vehicle_id: str) -> dict:
        doc = self._collection.find_one({"_id": _to_object_id(vehicle_id)})
        if doc is None:
            raise NotFoundError(f"Vehicle '{vehicle_id}' not found")
        return _serialize(doc)

    def create(self, document: dict) -> dict:
        now = datetime.now(timezone.utc)
        result = self._collection.insert_one({**document, "createdAt": now, "updatedAt": now})
        # Re-fetching by id (rather than trusting the input dict) guarantees the
        # returned document reflects exactly what's now stored, including timestamps.
        return self.get_by_id(str(result.inserted_id))

    def update(self, vehicle_id: str, updates: dict) -> dict:
        updates = {**updates, "updatedAt": datetime.now(timezone.utc)}
        result = self._collection.update_one(
            # Just PyMongo syntax. Get the object with the given _id, and set (operation) the fields in `updates` on it.
            {"_id": _to_object_id(vehicle_id)}, {"$set": updates}
        )
        if result.matched_count == 0:
            raise NotFoundError(f"Vehicle '{vehicle_id}' not found")
        return self.get_by_id(vehicle_id)

    def delete(self, vehicle_id: str) -> None:
        result = self._collection.delete_one({"_id": _to_object_id(vehicle_id)})
        if result.deleted_count == 0:
            raise NotFoundError(f"Vehicle '{vehicle_id}' not found")
