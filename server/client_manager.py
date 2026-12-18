from dataclasses import dataclass, field
from datetime import datetime, timezone
from threading import RLock

@dataclass
class Client:
    username: str
    address: tuple
    last_seen: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    room_id: str | None = None

class ClientManager:
    def __init__(self):
        self._clients = {}
        self._lock = RLock()

    def add(self, username, address):
        with self._lock:
            old = self._clients.get(username)
            self._clients[username] = Client(username, address, room_id=old.room_id if old else None)

    def touch(self, address):
        with self._lock:
            for client in self._clients.values():
                if client.address == address:
                    client.last_seen = datetime.now(timezone.utc)
                    return client
        return None

    def by_address(self, address):
        with self._lock:
            return next((c for c in self._clients.values() if c.address == address), None)

    def get(self, username):
        with self._lock:
            return self._clients.get(username)

    def remove(self, username):
        with self._lock:
            return self._clients.pop(username, None)

    def all(self):
        with self._lock:
            return list(self._clients.values())

    def online_names(self):
        return sorted(c.username for c in self.all())

    def room_members(self, room_id):
        return [c for c in self.all() if c.room_id == room_id]
