"""Full round-trip tests: real API Gateway v2 events resolved through Powertools + our routes."""
import json
from unittest.mock import MagicMock

import pytest

import router
from handlers import vehicle_handler
from models.vehicle import Vehicle
from repositories.vehicle_repository import NotFoundError


@pytest.fixture
def service(monkeypatch):
    mock_service = MagicMock()
    monkeypatch.setattr(vehicle_handler, "_vehicle_service", mock_service)
    return mock_service


def _event(method, path, body=None):
    return {
        "rawPath": path,
        "requestContext": {"http": {"method": method}, "stage": "$default"},
        "body": body,
    }


def test_list_vehicles(service):
    service.list_vehicles.return_value = [{"make": "Honda"}]

    result = router.lambda_handler(_event("GET", "/vehicles"), None)

    assert result["statusCode"] == 200
    assert json.loads(result["body"]) == [{"make": "Honda"}]


def test_get_vehicle(service):
    service.get_vehicle.return_value = {"make": "Honda"}

    result = router.lambda_handler(_event("GET", "/vehicles/abc123"), None)

    assert result["statusCode"] == 200
    service.get_vehicle.assert_called_once_with("abc123")


def test_create_vehicle(service):
    service.create_vehicle.return_value = {"make": "Honda"}

    result = router.lambda_handler(_event("POST", "/vehicles", body=json.dumps({"make": "Honda"})), None)

    assert result["statusCode"] == 201
    service.create_vehicle.assert_called_once_with({"make": "Honda"})


def test_update_vehicle(service):
    service.update_vehicle.return_value = {"make": "Honda"}

    result = router.lambda_handler(
        _event("PUT", "/vehicles/abc123", body=json.dumps({"make": "Honda"})), None
    )

    assert result["statusCode"] == 200
    service.update_vehicle.assert_called_once_with("abc123", {"make": "Honda"})


def test_delete_vehicle(service):
    result = router.lambda_handler(_event("DELETE", "/vehicles/abc123"), None)

    assert result["statusCode"] == 204
    service.delete_vehicle.assert_called_once_with("abc123")


def test_validation_error_returns_400(service):
    try:
        Vehicle()
    except Exception as e:
        service.create_vehicle.side_effect = e

    result = router.lambda_handler(_event("POST", "/vehicles", body="{}"), None)

    assert result["statusCode"] == 400


def test_not_found_returns_404(service):
    service.get_vehicle.side_effect = NotFoundError("not found")

    result = router.lambda_handler(_event("GET", "/vehicles/abc123"), None)

    assert result["statusCode"] == 404


def test_invalid_json_body_returns_400(service):
    result = router.lambda_handler(_event("POST", "/vehicles", body="not json"), None)

    assert result["statusCode"] == 400


def test_unknown_path_returns_404():
    result = router.lambda_handler(_event("GET", "/unknown"), None)

    assert result["statusCode"] == 404


def test_unsupported_method_returns_404():
    # Powertools has no route registered for PATCH, so it falls through to its own
    # default not-found handling rather than our old hand-rolled 405 response.
    result = router.lambda_handler(_event("PATCH", "/vehicles"), None)

    assert result["statusCode"] == 404

