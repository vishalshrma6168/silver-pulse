# Real-Time UDP Group Chat

A beginner-friendly group chat built with Python UDP sockets, Flask, and MongoDB. It supports registration and login, room-based group chat, private messages, history, online presence, and application-level ACK/retry handling. A Tkinter desktop client is included too.

## Requirements

- Python 3.10 or later
- MongoDB Community running locally, or a MongoDB Atlas connection string
- Flask (installed from `requirements.txt`)

## Setup

From this project directory, create and activate a virtual environment, then install packages:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` and set `MONGODB_URI` for your MongoDB server. The app creates the `users`, `chat_rooms`, `messages`, and `private_messages` collections and indexes when the server starts. Make sure MongoDB is running before starting the app.

## Run

Open two terminals in the project directory.

Terminal 1, start the server:

```powershell
python -m server.server
```

Terminal 2, start the Flask web interface:

```powershell
python -m web.app
```

Open `http://127.0.0.1:8000` in your browser. Keep the UDP server running in Terminal 1. Set `WEB_HOST`, `WEB_PORT`, and `FLASK_SECRET_KEY` in `.env` to customize the web service. To use the Tkinter client instead, run:

```powershell
python -m client.gui
```

Start the GUI in additional terminals for more users. On a different computer, set `SERVER_ADDRESS` to the server's reachable IP address and `SERVER_PORT` to the server's UDP port (default 5000), then allow that UDP port through the firewall. The server listens on `SERVER_HOST` / `SERVER_PORT` from `.env`.

## Using the app

Register with a unique username and password, then log in. Create a room or join one from the dashboard. Select an online user and choose **Private message** for a direct chat. Group and private messages are saved to MongoDB and room history is loaded when you join.

## Message protocol and reliability

Packets are UTF-8 JSON datagrams. Client requests carry unique `message_id` values; the server ACKs them, ignores duplicate IDs, and the client retries a request up to three times. Heartbeats refresh presence; users that miss the configured timeout are removed. Important requests use ACK/retry, while server broadcasts remain best-effort because UDP cannot promise delivery. Message history provides recovery for persisted chat messages.

The in-memory duplicate cache and online-user list are per server process. Run one server instance for this starter project. Passwords are hashed with bcrypt. Keep MongoDB private and use a strong Atlas credential for deployments. This educational UDP protocol does not encrypt traffic; use only on trusted networks or add transport security before exposing it to the internet.

## Pagination and data

History uses a `page` request field and `HISTORY_PAGE_SIZE` (50 by default) in `config/settings.py`; page 1 is the newest page in chronological display order. Collections:

- `users`: username, bcrypt password hash, creation date
- `chat_rooms`: room ID, name, creator, creation date
- `messages`: message ID, room ID, sender, content, timestamp, message type
- `private_messages`: message ID, sender, receiver, content, timestamp, message type

## Project layout

```text
config/       Environment-backed settings
client/       UDP transport, client wrapper, Tkinter GUI
models/       Simple user, room, and message dataclasses
server/       UDP server, message routing, presence, rooms, MongoDB
```

## Troubleshooting

- **No response from server:** start the server first; check host, UDP port, and firewall rules.
- **Database connection error:** verify MongoDB is running and `MONGODB_URI` is correct.
- **Tkinter import error:** install the operating-system Tk package or use a Python distribution that includes Tkinter.
- **Duplicate username:** registration requires a unique username; try another one.
