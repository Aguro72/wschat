# WSChat — Real-Time WebSocket Chat Platform

A full-stack, real-time messaging application built with **Django 6**, **Django Channels**, and **Daphne (ASGI)**. Designed to power both a responsive Bootstrap 5 web client and a cross-platform React Native mobile app (`wschat-mobile`) over secure WebSockets (`wss://`), as well as external app integrations via HMAC-signed token authentication.

- **Live Web App:** [https://wschat-ik5p.onrender.com](https://wschat-ik5p.onrender.com)
- **Android Mobile Client:** [Download Android APK](https://expo.dev)

---

## Screenshots

> *Tip: Create a `docs/screenshots/` folder in your repo and upload your desktop & mobile screenshots to replace the placeholders below.*

| Two-Column Chat & Live Unread Badges | 1-to-1 Direct Messages & Typing Indicators |
| :---: | :---: |
| ![Chat Lobby Screenshot](docs/screenshots/web-lobby.png) | ![Direct Message Screenshot](docs/screenshots/web-dm.png) |

---

## Key Features

- **Real-Time Messaging (ASGI / WebSockets):** Instant bidirectional message delivery powered by Daphne and Django Channels.
- **Public Group Rooms & Locked 1-to-1 Direct Messages:**
  - Create or join custom group channels on the fly.
  - Deterministic, access-controlled 1-to-1 private rooms (`dm_<id1>_<id2>`) restricted strictly to the two participating users.
- **Live Presence & Activity Indicators:** Real-time online user tracking, typing indicators, and message timestamps.
- **Live Unread Message Badges:** Per-user notification channels (`user_<username>`) push real-time unread DM counts without page reloads.
- **Persistent Message History:** Automatically stores and loads the most recent 50 messages per room in PostgreSQL.
- **Cross-App & Mobile Authentication:**
  - Session-based authentication for the web interface.
  - Stateless **HMAC-SHA256 signed WebSocket tokens** (`?token=...`) and JSON REST endpoints (`/api/login/`, `/api/signup/`, `/api/users/`, `/api/ws-token/`) for mobile clients and third-party Django services.

---

## Tech Stack

| Layer | Technology |
| :--- | :--- |
| **Backend Framework** | Python, Django 6.1.4 |
| **ASGI & WebSockets** | Daphne, Django Channels (`InMemoryChannelLayer`) |
| **Database** | PostgreSQL (Neon Serverless) via `dj-database-url` & `psycopg[binary]` |
| **Frontend (Web)** | HTML5, Vanilla JavaScript (WebSocket API), Bootstrap 5 |
| **Static Assets** | WhiteNoise |
| **Deployment** | Render (Singapore Region) |

---

## Architecture Overview

```text
┌─────────────────────┐        HTTPS / WSS         ┌──────────────────────────────┐
│   Web Client        │ ◄────────────────────────► │   Django + Daphne (Render)   │
│   (Bootstrap 5)     │                            │                              │
└─────────────────────┘                            │  • HTTP Views & JSON API     │
                                                   │  • WebSocket Consumers       │
┌─────────────────────┐   JSON API + HMAC Token    │  • HMAC Token Verification   │
│   Mobile Client     │ ◄────────────────────────► │                              │
│   (React Native)    │        WSS (?token=)       └──────────────┬───────────────┘
└─────────────────────┘                                           │
                                                                  ▼
                                                   ┌──────────────────────────────┐
                                                   │   Neon PostgreSQL Database   │
                                                   │   (Users & Chat Messages)    │
                                                   └──────────────────────────────┘
```

---

## API & WebSocket Endpoints

| Endpoint | Method / Protocol | Description |
| :--- | :--- | :--- |
| `/` | `GET` | Main two-column chat interface (DM list, room selector, live chat pane) |
| `/api/signup/` | `POST` | Register a new user and return auth credentials + WebSocket token |
| `/api/login/` | `POST` | Authenticate user and return WebSocket token |
| `/api/users/` | `GET` | Retrieve registered users for Direct Messaging |
| `/api/ws-token/` | `GET / POST` | Issue a fresh HMAC-signed WebSocket authentication token |
| `/ws/chat/<room_name>/` | `WSS` | Real-time chat consumer supporting `?token=` authentication |

---

## Local Setup

1. **Clone the repository:**
   ```bash
   git clone https://github.com
   cd wschat
   ```

2. **Create and activate a virtual environment:**
   ```bash
   python -m venv venv
   source venv/Scripts/activate  # Windows Git Bash
   # source venv/bin/activate    # macOS / Linux
   ```

3. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

4. **Configure environment variables:**
   Create a `.env` file in the project root:
   ```env
   SECRET_KEY=your-django-secret-key
   DEBUG=True
   DATABASE_URL=postgres://user:password@host/dbname
   WSCHAT_SHARED_SECRET=your-hmac-shared-secret
   ```

5. **Run migrations and start the ASGI server:**
   ```bash
   python manage.py migrate
   python manage.py collectstatic --noinput
   daphne -b 0.0.0.0 -p 8000 wschat.asgi:application
   ```

---

## Related Projects

- **[WSChat Mobile (`wschat-mobile`)](https://github.com):** Native Android client built with React Native and Expo SDK 58 that connects directly to this backend.

---

## Author

**Aguro72** — Full-Stack Web & Mobile Developer
