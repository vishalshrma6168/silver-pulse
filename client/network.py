"""UDP client transport with ACK/retry for client requests and a receive callback."""
import json
import socket
import threading
import time
import uuid
from config.settings import MAX_DATAGRAM_BYTES

class NetworkClient:
    def __init__(self, host="127.0.0.1", port=5000, on_packet=None, retries=3, timeout=1.0):
        self.server=(host,port); self.on_packet=on_packet; self.retries=retries; self.timeout=timeout
        self.socket=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); self.socket.bind(("",0)); self.socket.settimeout(.25)
        self.running=True; self.pending={}; self.lock=threading.RLock()
        threading.Thread(target=self._receive,daemon=True).start()

    def request(self, kind, wait=2.0, **data):
        packet={"type":kind,"message_id":uuid.uuid4().hex,**data}; event=threading.Event()
        with self.lock: self.pending[packet["message_id"]]={"event":event,"packet":None,"acked":False}
        payload=json.dumps(packet,ensure_ascii=False).encode("utf-8")
        for _ in range(self.retries):
            if event.is_set(): break
            try: self.socket.sendto(payload,self.server)
            except OSError: break
            event.wait(self.timeout)
        deadline=time.time()+wait
        while wait and time.time()<deadline:
            with self.lock:
                p=self.pending.get(packet["message_id"])
                if p and p.get("packet"): break
            time.sleep(.03)
        with self.lock: result=self.pending.pop(packet["message_id"],{}).get("packet")
        return result

    def send(self, kind, **data):
        packet={"type":kind,"message_id":uuid.uuid4().hex,**data}
        self.socket.sendto(json.dumps(packet,ensure_ascii=False).encode("utf-8"),self.server)

    def _receive(self):
        while self.running:
            try: raw,_=self.socket.recvfrom(MAX_DATAGRAM_BYTES)
            except socket.timeout: continue
            except OSError: break
            try: packet=json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError,json.JSONDecodeError): continue
            mid=packet.get("request_id")
            if packet.get("type")=="ack":
                mid=packet.get("message_id")
                with self.lock:
                    if mid in self.pending:
                        self.pending[mid]["acked"]=True
                        self.pending[mid]["event"].set()
                continue
            matched=False
            if mid:
                with self.lock:
                    if mid in self.pending:
                        self.pending[mid]["packet"]=packet; self.pending[mid]["event"].set(); matched=True
            if self.on_packet: self.on_packet(packet)

    def close(self):
        self.running=False
        try: self.socket.close()
        except OSError: pass
