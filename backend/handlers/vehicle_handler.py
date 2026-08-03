"""Handles all /vehicles requests: parses input, calls the service, and returns the result."""
import json

from aws_lambda_powertools.event_handler import Response, content_types
from aws_lambda_powertools.event_handler.api_gateway import Router
from pydantic import ValidationError

from repositories.vehicle_repository import InvalidIdError, NotFoundError
from services.vehicle_service import VehicleService

router = Router()

# Created once per Lambda "cold start" and reused across invocations while the
# container stays warm — this is what lets database.py's connection caching pay off.
_vehicle_service = VehicleService()


@router.get("/vehicles")
def list_vehicles():
    return _vehicle_service.list_vehicles()


@router.get("/vehicles/<vehicle_id>")
def get_vehicle(vehicle_id: str):
    return _vehicle_service.get_vehicle(vehicle_id)


@router.post("/vehicles")
def create_vehicle():
    # json_body deserializes event["body"] for us — no manual json.loads needed.
    data = router.current_event.json_body or {}
    # Tuple return is Powertools' shorthand for (body, status_code).
    return _vehicle_service.create_vehicle(data), 201


@router.put("/vehicles/<vehicle_id>")
def update_vehicle(vehicle_id: str):
    data = router.current_event.json_body or {}
    return _vehicle_service.update_vehicle(vehicle_id, data)


@router.delete("/vehicles/<vehicle_id>")
def delete_vehicle(vehicle_id: str):
    _vehicle_service.delete_vehicle(vehicle_id)
    # A dict return always gets a body; 204 must have none, so build the Response by hand.
    return Response(status_code=204, content_type=content_types.APPLICATION_JSON, body="")


# Domain exceptions raised by the service/repository layers, mapped to status codes here —
# Powertools calls the matching handler before any response is built, replacing manual try/except.
@router.exception_handler([ValidationError, TypeError])
def handle_validation_error(ex):
    return Response(status_code=400, content_type=content_types.APPLICATION_JSON, body={"error": str(ex)})


@router.exception_handler(InvalidIdError)
def handle_invalid_id(ex: InvalidIdError):
    return Response(status_code=400, content_type=content_types.APPLICATION_JSON, body={"error": str(ex)})


@router.exception_handler(NotFoundError)
def handle_not_found(ex: NotFoundError):
    return Response(status_code=404, content_type=content_types.APPLICATION_JSON, body={"error": str(ex)})


@router.exception_handler(json.JSONDecodeError)
def handle_bad_json(ex: json.JSONDecodeError):
    return Response(
        status_code=400,
        content_type=content_types.APPLICATION_JSON,
        body={"error": "Request body must be valid JSON"},
    )
