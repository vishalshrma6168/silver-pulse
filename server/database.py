"""MongoDB persistence. The application can be started without MongoDB; auth/chat writes then fail clearly."""
from datetime import datetime, timezone
from pymongo import MongoClient, DESCENDING, ASCENDING
from pymongo.errors import PyMongoError
from config.settings import MONGODB_URI, MONGODB_DATABASE

class Database:
    def __init__(self, uri=MONGODB_URI, database_name=MONGODB_DATABASE):
        self.client = MongoClient(uri, serverSelectionTimeoutMS=3000)
        self.db = self.client[database_name]
        self.users = self.db.users
        self.rooms = self.db.chat_rooms
        self.messages = self.db.messages
        self.private_messages = self.db.private_messages
        self.users.create_index("username", unique=True)
        self.rooms.create_index("room_id", unique=True)
        self.messages.create_index([("room_id", ASCENDING), ("timestamp", DESCENDING)])
        self.messages.create_index("message_id", unique=True)
        self.private_messages.create_index([("sender", ASCENDING), ("receiver", ASCENDING), ("timestamp", DESCENDING)])
        self.private_messages.create_index("message_id", unique=True)

    def ping(self):
        self.client.admin.command("ping")

    def register(self, username, password_hash):
        try:
            self.users.insert_one({"username": username, "password_hash": password_hash,
                                   "created_at": datetime.now(timezone.utc)})
            return True
        except PyMongoError:
            return False

    def get_user(self, username):
        return self.users.find_one({"username": username})

    def create_room(self, room_id, name, created_by):
        self.rooms.insert_one({"room_id": room_id, "name": name, "created_by": created_by,
                               "created_at": datetime.now(timezone.utc)})

    def list_rooms(self):
        return [{"room_id": r["room_id"], "name": r["name"], "created_by": r["created_by"]}
                for r in self.rooms.find({}, {"_id": 0}).sort("name", ASCENDING)]

    def save_group_message(self, message):
        # PyMongo adds an ObjectId to the inserted dict in-place. Keep the
        # protocol packet JSON-safe by inserting a separate copy.
        self.messages.insert_one(dict(message))

    def save_private_message(self, message):
        self.private_messages.insert_one(dict(message))

    @staticmethod
    def _clean(document):
        if not document:
            return None
        document.pop("_id", None)
        for key, value in document.items():
            if isinstance(value, datetime):
                document[key] = value.isoformat()
        return document

    def history(self, room_id, page=1, page_size=50):
        cursor = self.messages.find({"room_id": room_id}).sort("timestamp", DESCENDING).skip((page-1)*page_size).limit(page_size)
        return [self._clean(d) for d in reversed(list(cursor))]

    def private_history(self, username, other, page=1, page_size=50):
        query = {"$or": [{"sender": username, "receiver": other}, {"sender": other, "receiver": username}]}
        cursor = self.private_messages.find(query).sort("timestamp", DESCENDING).skip((page-1)*page_size).limit(page_size)
        return [self._clean(d) for d in reversed(list(cursor))]
