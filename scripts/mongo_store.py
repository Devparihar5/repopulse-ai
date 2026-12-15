import os
from datetime import timedelta


def from_environment():
    uri = os.environ.get("MONGODB_URI")
    if not uri:
        return None

    try:
        from pymongo import MongoClient
    except ImportError as error:
        raise RuntimeError("pymongo is required when MONGODB_URI is configured") from error

    database_name = os.environ.get("MONGODB_DATABASE") or "repopulse_ai"
    collection_name = os.environ.get("MONGODB_COLLECTION") or "editions"
    client = MongoClient(uri, serverSelectionTimeoutMS=10000)
    client.admin.command("ping")
    return client, client[database_name][collection_name]


def get_recent_editions(collection, day, no_repeat_days):
    documents = collection.find(
        {"date": {"$gte": str(day - timedelta(days=no_repeat_days)), "$lt": str(day)}},
        {"repos": 1, "_id": 0},
    ).sort("date", -1)
    return [document["repos"] for document in documents if "repos" in document]


def get_edition(collection, date):
    document = collection.find_one({"_id": str(date)}, {"_id": 0})
    if document is not None:
        return document
    return collection.find_one({"date": str(date)}, {"_id": 0})


def get_editions(collection):
    documents = collection.find({}, {"_id": 0}).sort("date", -1)
    return [document for document in documents if "date" in document and "repos" in document]


def upsert_edition(collection, edition):
    document = dict(edition)
    document["_id"] = edition["date"]
    collection.replace_one({"_id": document["_id"]}, document, upsert=True)
