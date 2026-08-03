"""Shared MongoDB connection, used by every repository."""
import os
from typing import Optional

from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.database import Database

# No-op in Lambda (no .env file deployed there); only fills in MONGODB_URI for local runs.
load_dotenv()

# Lazily created and cached so importing this module never requires MONGODB_URI,
# and a warm Lambda invocation reuses the same client/connection.
_client: Optional[MongoClient] = None


def _get_mongodb_uri() -> str:
    # Deployed Lambdas read the connection string from Secrets Manager at runtime — it's
    # never written into Terraform state or the Lambda's plaintext environment variables.
    secret_name = os.environ.get("MONGODB_SECRET_NAME")
    if secret_name:
        from aws_lambda_powertools.utilities import parameters

        return parameters.get_secret(secret_name)
    # Local dev/tests fall back to MONGODB_URI from backend/.env (gitignored).
    return os.environ["MONGODB_URI"]


def get_db() -> Database:
    global _client
    if _client is None:
        # Missing env var fails loudly here (KeyError) rather than silently connecting nowhere.
        _client = MongoClient(_get_mongodb_uri())
    return _client["GarageDB"]
