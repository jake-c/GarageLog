"""The real AWS Lambda entry point: dispatches every request to its registered routes."""
import json
from functools import partial

from aws_lambda_powertools.event_handler import APIGatewayHttpResolver

from handlers import vehicle_handler

# default=str lets datetime fields (e.g. createdAt/updatedAt) serialize to JSON as plain strings,
# matching the behavior of our old hand-rolled build_response(..., json.dumps(body, default=str)).
app = APIGatewayHttpResolver(serializer=partial(json.dumps, default=str))
app.include_router(vehicle_handler.router)
# Add a new `app.include_router(...)` line here for each additional resource
# (e.g. maintenance_record_handler.router, user_handler.router).


# The only function AWS ever calls directly (configured as the Lambda's "handler" setting).
def lambda_handler(event, context):
    return app.resolve(event, context)
