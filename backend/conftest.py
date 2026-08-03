import os

# MongoClient() doesn't connect until an operation runs, so a placeholder is safe here;
# it only exists so importing vehicles.handler doesn't KeyError locally during test collection.
os.environ.setdefault("MONGODB_URI", "mongodb://localhost:27017")
