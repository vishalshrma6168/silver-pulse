"""Validates and routes JSON UDP packets. ACKs are sent for every packet with an id."""
import json
import uuid
from datetime import datetime, timezone
from threading import RLock
from pymongo.errors import PyMongoError
import bcrypt

class MessageHandler:
    def __init__(self, server):
        self.server = server
        self._seen = set()
        self._seen_order = []
        self._seen_lock = RLock()

    def send(self, address, packet):
        self.server.socket.sendto(json.dumps(packet, ensure_ascii=False).encode("utf-8"), address)

    def reply(self, address, request, kind, **data):
        self.send(address, {"type": kind, "request_id": request.get("message_id"), **data})

    def dispatch(self, packet, address):
        mid = packet.get("message_id")
        if mid:
            self.send(address, {"type": "ack", "message_id": mid})
            with self._seen_lock:
                duplicate = mid in self._seen
                if not duplicate:
                    self._seen.add(mid); self._seen_order.append(mid)
                    if len(self._seen_order) > 10000:
                        self._seen.discard(self._seen_order.pop(0))
            if duplicate:
                return
        self.server.clients.touch(address)
        action = packet.get("type")
        try:
            handlers = {"register": self.register, "login": self.login, "logout": self.logout,
                        "heartbeat": self.heartbeat, "create_room": self.create_room,
                        "list_rooms": self.list_rooms, "join_room": self.join_room,
                        "leave_room": self.leave_room, "group_message": self.group_message,
                        "private_message": self.private_message, "history": self.history,
                        "private_history": self.private_history, "list_users": self.list_users}
            handler = handlers.get(action)
            if not handler:
                self.reply(address, packet, "error", message="Unknown request type.")
            else:
                handler(packet, address)
        except (ValueError, PyMongoError) as exc:
            self.reply(address, packet, "error", message=str(exc))
        except Exception as exc:
            print(f"Request error ({action}): {exc}")
            self.reply(address, packet, "error", message="Server could not process the request.")

    def register(self, p, a):
        username, password = self.credentials(p)
        hashed = bcrypt.hashpw(password.encode(), bcrypt.gensalt())
        if not self.server.db.register(username, hashed):
            self.reply(a, p, "error", message="Username is already registered."); return
        self.reply(a, p, "register_result", ok=True, message="Account created. You can log in now.")

    @staticmethod
    def credentials(p):
        username, password = str(p.get("username", "")).strip(), str(p.get("password", ""))
        if not 3 <= len(username) <= 24 or not username.replace("_", "").isalnum():
            raise ValueError("Username must be 3–24 letters, digits, or underscores.")
        if not 8 <= len(password) <= 72:
            raise ValueError("Password must be 8–72 characters.")
        return username, password

    def login(self, p, a):
        username, password = self.credentials(p)
        user = self.server.db.get_user(username)
        if not user or not bcrypt.checkpw(password.encode(), user["password_hash"]):
            self.reply(a, p, "login_result", ok=False, message="Incorrect username or password."); return
        prior = self.server.clients.get(username)
        if prior and prior.address != a:
            self.send(prior.address, {"type":"notice", "message":"Your account logged in elsewhere."})
        self.server.clients.add(username, a)
        self.reply(a, p, "login_result", ok=True, username=username)
        self.broadcast_presence()

    def logout(self, p, a):
        c = self.server.clients.by_address(a)
        if c:
            self.server.clients.remove(c.username)
            if c.room_id: self.server.broadcast_room(c.room_id, {"type":"system", "text":f"{c.username} left the room.", "timestamp":self.now()})
        self.reply(a, p, "logout_result", ok=True)
        self.broadcast_presence()

    def heartbeat(self, p, a):
        self.reply(a, p, "heartbeat_ack", timestamp=self.now())

    def create_room(self, p, a):
        c = self.require_client(a, p); room = self.server.rooms.create(p.get("name", ""), c.username)
        self.reply(a, p, "room_created", room=room)

    def list_rooms(self, p, a): self.reply(a, p, "rooms", rooms=self.server.rooms.list())
    def list_users(self, p, a): self.reply(a, p, "users", users=self.server.clients.online_names())

    def join_room(self, p, a):
        c = self.require_client(a, p); room_id = str(p.get("room_id", ""))
        room = next((r for r in self.server.rooms.list() if r["room_id"] == room_id), None)
        if not room: raise ValueError("That room no longer exists.")
        if c.room_id and c.room_id != room_id:
            old = c.room_id; c.room_id = None
            self.server.broadcast_room(old, {"type":"system", "text":f"{c.username} left the room.", "timestamp":self.now()})
        c.room_id = room_id
        self.reply(a, p, "joined_room", room=room, members=[m.username for m in self.server.clients.room_members(room_id)],
                   history=self.server.db.history(room_id))
        self.server.broadcast_room(room_id, {"type":"system", "text":f"{c.username} joined the room.", "timestamp":self.now()}, exclude=a)

    def leave_room(self, p, a):
        c = self.require_client(a, p)
        if c.room_id:
            old=c.room_id; c.room_id=None
            self.server.broadcast_room(old, {"type":"system", "text":f"{c.username} left the room.", "timestamp":self.now()})
        self.reply(a, p, "left_room", ok=True)

    def group_message(self, p, a):
        c=self.require_client(a,p); content=str(p.get("content", "")).strip()
        if not c.room_id or p.get("room_id") != c.room_id: raise ValueError("Join a room before sending messages.")
        if not content or len(content)>2000: raise ValueError("Message must be 1–2000 characters.")
        msg={"message_id":uuid.uuid4().hex, "room_id":c.room_id, "sender":c.username, "content":content,
             "timestamp":self.now(), "message_type":"group"}
        self.server.db.save_group_message(msg)
        self.server.broadcast_room(c.room_id, {"type":"chat_message", **msg})
        self.reply(a, p, "message_result", ok=True, saved_message_id=msg["message_id"])

    def private_message(self, p, a):
        c=self.require_client(a,p); receiver=str(p.get("receiver", "")); content=str(p.get("content", "")).strip()
        target=self.server.clients.get(receiver)
        if not target: raise ValueError("That user is not online.")
        if not content or len(content)>2000: raise ValueError("Message must be 1–2000 characters.")
        msg={"message_id":uuid.uuid4().hex, "sender":c.username, "receiver":receiver, "content":content,
             "timestamp":self.now(), "message_type":"private"}
        self.server.db.save_private_message(msg)
        packet={"type":"private_message", **msg}
        self.send(target.address, packet); self.send(a, packet)
        self.reply(a, p, "message_result", ok=True, saved_message_id=msg["message_id"])

    def history(self,p,a):
        self.require_client(a,p); room_id=p.get("room_id"); page=max(1,int(p.get("page",1)))
        self.reply(a,p,"history_result",room_id=room_id,page=page,messages=self.server.db.history(room_id,page))
    def private_history(self,p,a):
        c=self.require_client(a,p); other=p.get("username"); page=max(1,int(p.get("page",1)))
        self.reply(a,p,"private_history_result",username=other,page=page,messages=self.server.db.private_history(c.username,other,page))

    def require_client(self,a,p):
        c=self.server.clients.by_address(a)
        if not c: raise ValueError("Please log in first.")
        return c
    def broadcast_presence(self):
        packet={"type":"users", "users":self.server.clients.online_names()}
        for c in self.server.clients.all(): self.send(c.address,packet)
    @staticmethod
    def now(): return datetime.now(timezone.utc).isoformat()
