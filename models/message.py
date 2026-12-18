from dataclasses import dataclass

@dataclass
class Message:
    message_id: str
    sender: str
    content: str
    timestamp: str
    message_type: str
    room_id: str | None = None
    receiver: str | None = None
