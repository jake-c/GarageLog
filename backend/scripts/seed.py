"""One-off script: inserts a few mock vehicles into the real database via the service layer."""
from services.vehicle_service import VehicleService

MOCK_VEHICLES = [
    {"make": "Honda", "model": "Civic", "year": 2018, "mileage": 45000, "nickname": "Daily Driver"},
    {"make": "Toyota", "model": "Tacoma", "year": 2021, "mileage": 12000, "vin": "3TMCZ5AN0MM123456"},
    {"make": "Ford", "model": "F-150", "year": 2015, "mileage": 98000},
]

if __name__ == "__main__":
    service = VehicleService()
    for data in MOCK_VEHICLES:
        vehicle = service.create_vehicle(data)
        print(f"Inserted: {vehicle}")
