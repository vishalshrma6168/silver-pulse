import uuid
from threading import RLock

class RoomManager:
    def __init__(self, database):
        self.db = database
        self._lock = RLock()

    def create(self, name, creator):
        name = name.strip()
        if not name or len(name) > 40:
            raise ValueError("Room name must be 1–40 characters.")
        room = {"room_id": uuid.uuid4().hex[:12], "name": name, "created_by": creator}
        self.db.create_room(**room)
        return room

    def list(self):
        return self.db.list_rooms()
