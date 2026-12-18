"""Flask browser UI backed by the project's UDP client/server protocol."""
import os
import queue
import threading
import time
from functools import wraps
from flask import Flask, jsonify, render_template, request, session
from client.network import NetworkClient

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "change-this-development-secret")
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
UDP_HOST = os.getenv("SERVER_ADDRESS", "127.0.0.1")
UDP_PORT = int(os.getenv("SERVER_PORT", "5000"))
clients, queues, last_heartbeat = {}, {}, {}
clients_lock = threading.RLock()

def authenticated(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not session.get("username"):
            return jsonify(error="Please log in first."), 401
        return fn(*args, **kwargs)
    return wrapped

def udp_request(current_user, kind, **data):
    with clients_lock: client = clients.get(current_user)
    if not client: raise RuntimeError("Your chat session ended. Please log in again.")
    packet = client.request(kind, **data)
    if not packet: raise TimeoutError("Chat server did not respond. Check that it is running.")
    if packet.get("type") == "error": raise ValueError(packet.get("message", "Request failed."))
    return packet

@app.errorhandler(ValueError)
def bad_request(error):
    app.logger.warning("Chat request rejected: %s", error)
    return jsonify(error=str(error)), 400
@app.errorhandler(TimeoutError)
def unavailable(error):
    app.logger.warning("Chat server timeout: %s", error)
    return jsonify(error=str(error)), 504
@app.errorhandler(RuntimeError)
def session_error(error):
    app.logger.warning("Chat session error: %s", error)
    return jsonify(error=str(error)), 401

@app.get("/")
def home(): return render_template("index.html", username=session.get("username"))

@app.post("/api/register")
def register():
    data=request.get_json(force=True); temp=NetworkClient(UDP_HOST,UDP_PORT)
    try: result=temp.request("register", username=data.get("username", ""), password=data.get("password", ""))
    finally: temp.close()
    if not result: raise TimeoutError("Chat server did not respond.")
    if result.get("type")=="error": raise ValueError(result.get("message", "Registration failed."))
    return jsonify(message=result.get("message", "Account created."))

@app.post("/api/login")
def login():
    data=request.get_json(force=True); username=str(data.get("username", "")).strip(); inbox=queue.Queue()
    client=NetworkClient(UDP_HOST,UDP_PORT,lambda p: inbox.put(p))
    result=client.request("login",username=username,password=data.get("password", ""))
    if not result: client.close(); raise TimeoutError("Chat server did not respond.")
    if not result.get("ok"): client.close(); raise ValueError(result.get("message", "Login failed."))
    with clients_lock:
        old=clients.pop(username,None)
        if old: old.close()
        clients[username]=client; queues[username]=inbox; last_heartbeat[username]=0
    session.clear(); session["username"]=username
    return jsonify(username=username)

@app.post("/api/logout")
@authenticated
def logout():
    username=session["username"]
    with clients_lock: client=clients.pop(username,None); queues.pop(username,None); last_heartbeat.pop(username,None)
    if client:
        try: client.request("logout",wait=.3)
        finally: client.close()
    session.clear(); return jsonify(ok=True)

@app.get("/api/rooms")
@authenticated
def rooms(): return jsonify(rooms=udp_request(session["username"],"list_rooms").get("rooms",[]))

@app.post("/api/rooms")
@authenticated
def create_room():
    result=udp_request(session["username"],"create_room",name=request.get_json(force=True).get("name", ""))
    return jsonify(room=result.get("room"))

@app.post("/api/join")
@authenticated
def join():
    result=udp_request(session["username"],"join_room",room_id=request.get_json(force=True).get("room_id", ""))
    return jsonify(**{k:v for k,v in result.items() if k not in ("type","request_id")})

@app.post("/api/leave")
@authenticated
def leave(): return jsonify(udp_request(session["username"],"leave_room"))

@app.get("/api/users")
@authenticated
def users(): return jsonify(users=udp_request(session["username"],"list_users").get("users",[]))

@app.post("/api/messages")
@authenticated
def send_message():
    data=request.get_json(force=True); client=clients.get(session["username"])
    if not client: raise RuntimeError("Please log in again.")
    if data.get("kind")=="private":
        result=udp_request(session["username"],"private_message",receiver=data.get("receiver", ""),content=data.get("content", ""))
    else:
        result=udp_request(session["username"],"group_message",room_id=data.get("room_id", ""),content=data.get("content", ""))
    if not result.get("ok"): raise ValueError(result.get("message", "Message was not saved."))
    return jsonify(ok=True)

@app.get("/api/history")
@authenticated
def history():
    p=max(1,int(request.args.get("page",1)))
    return jsonify(messages=udp_request(session["username"],"history",room_id=request.args.get("room_id", ""),page=p).get("messages",[]))

@app.get("/api/private-history")
@authenticated
def private_history():
    p=max(1,int(request.args.get("page",1)))
    other=request.args.get("username", "")
    return jsonify(messages=udp_request(session["username"],"private_history",username=other,page=p).get("messages",[]))

@app.get("/api/events")
@authenticated
def events():
    username=session["username"]
    with clients_lock:
        inbox=queues.get(username); client=clients.get(username)
        if client and time.monotonic()-last_heartbeat.get(username,0)>12:
            client.send("heartbeat")
            last_heartbeat[username]=time.monotonic()
    packets=[]
    if inbox:
        while len(packets)<100:
            try: packets.append(inbox.get_nowait())
            except queue.Empty: break
    return jsonify(events=packets)

if __name__=="__main__":
    app.run(host=os.getenv("WEB_HOST","127.0.0.1"),port=int(os.getenv("WEB_PORT","8000")),debug=False,threaded=True)
