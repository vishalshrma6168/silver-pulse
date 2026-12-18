"""Run with: python -m server.server"""
import json
import socket
import threading
from datetime import datetime, timezone
from config.settings import SERVER_HOST, SERVER_PORT, MAX_DATAGRAM_BYTES, CLIENT_TIMEOUT
from server.database import Database
from server.client_manager import ClientManager
from server.room_manager import RoomManager
from server.message_handler import MessageHandler

class ChatServer:
    def __init__(self, host=SERVER_HOST, port=SERVER_PORT, database=None):
        self.db=database or Database(); self.clients=ClientManager(); self.rooms=RoomManager(self.db)
        self.socket=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); self.socket.bind((host,port))
        self.handler=MessageHandler(self); self.running=False

    def send(self, address, packet):
        try: self.socket.sendto(json.dumps(packet,ensure_ascii=False).encode("utf-8"),address)
        except OSError: pass

    def broadcast_room(self,room_id,packet,exclude=None):
        for c in self.clients.room_members(room_id):
            if c.address!=exclude: self.send(c.address,packet)

    def cleanup_loop(self):
        while self.running:
            now=datetime.now(timezone.utc)
            for c in self.clients.all():
                if (now-c.last_seen).total_seconds()>CLIENT_TIMEOUT:
                    self.clients.remove(c.username)
                    if c.room_id: self.broadcast_room(c.room_id,{"type":"system","text":f"{c.username} disconnected.","timestamp":now.isoformat()})
                    self.handler.broadcast_presence()
            threading.Event().wait(5)

    def serve_forever(self):
        self.running=True
        threading.Thread(target=self.cleanup_loop,daemon=True).start()
        print(f"UDP chat server listening on {self.socket.getsockname()}")
        try:
            while self.running:
                try:
                    data,address=self.socket.recvfrom(MAX_DATAGRAM_BYTES)
                except ConnectionResetError:
                    # Windows may report an ICMP port-unreachable as a reset
                    # on a UDP socket. A single unreachable client must not
                    # take down the chat server.
                    continue
                try:
                    packet=json.loads(data.decode("utf-8"))
                    if not isinstance(packet,dict): raise ValueError("Expected a JSON object")
                    self.handler.dispatch(packet,address)
                except (UnicodeDecodeError,json.JSONDecodeError,ValueError):
                    self.send(address,{"type":"error","message":"Invalid JSON request."})
        except KeyboardInterrupt: print("\nStopping server...")
        finally: self.running=False; self.socket.close(); self.db.client.close()

if __name__=="__main__": ChatServer().serve_forever()
