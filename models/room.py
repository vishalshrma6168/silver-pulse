from dataclasses import dataclass

@dataclass
class Room:
    room_id: str
    name: str
    created_by: str
