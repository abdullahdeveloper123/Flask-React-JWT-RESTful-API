from flask import Flask, request, jsonify
from flask_cors import CORS
from datetime import datetime, timedelta
import os
import json
from pathlib import Path
import jwt


app = Flask(__name__)
CORS(app)

# Config
PORT = 8000
API_PREFIX = "/api"

# Load env
from dotenv import load_dotenv
load_dotenv()
SECRET_KEY = os.getenv("SECRET_KEY", "changeme")
REFRESH_SECRET = os.getenv("REFRESH_SECRET", "changeme_refresh")


# Data dirs
DATA_DIR = Path(__file__).parent / "data"
MEETINGS_FILE = DATA_DIR / "meetings.json"
REFRESH_TOKENS_FILE = DATA_DIR / "refreshTokens.json"


def ensure_file(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text("[]", encoding="utf-8")


def read_json_array(path: Path):
    ensure_file(path)
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []


def write_json_array(path: Path, data):
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


# Auth middleware equivalent
def require_auth(fn):
    def wrapper(*args, **kwargs):
        auth_header = request.headers.get("Authorization", "")
        token = auth_header.split(" ")[1] if " " in auth_header else None
        if not token:
            return jsonify({"message": "Token is missing"}), 401
        try:
            jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
        except Exception:
            return jsonify({"message": "Invalid token"}), 401
        return fn(*args, **kwargs)
    wrapper.__name__ = fn.__name__
    return wrapper


# Routes
@app.post(f"{API_PREFIX}/login")
def login():
    body = request.get_json(silent=True) or {}
    email = body.get("email")
    password = body.get("password")

    # hardcoded user
    if email == "admin@gmail.com" and password == "admin123":
        access_token = jwt.encode(
            {"email": email, "exp": datetime.utcnow() + timedelta(minutes=15)},
            SECRET_KEY,
            algorithm="HS256",
        )
        refresh_token = jwt.encode(
            {"email": email, "exp": datetime.utcnow() + timedelta(days=7)},
            REFRESH_SECRET,
            algorithm="HS256",
        )
        tokens = read_json_array(REFRESH_TOKENS_FILE)
        tokens.append(refresh_token)
        ensure_file(REFRESH_TOKENS_FILE)
        write_json_array(REFRESH_TOKENS_FILE, tokens)
        return jsonify({"token": access_token, "refreshToken": refresh_token}), 200
    return jsonify({"message": "Incorrect email or password!"}), 401


@app.post(f"{API_PREFIX}/refresh-token")
def refresh_access_token():
    body = request.get_json(silent=True) or {}
    refresh_token = body.get("refreshToken")
    if not refresh_token:
        return jsonify({"message": "Refresh token required."}), 401
    tokens = read_json_array(REFRESH_TOKENS_FILE)
    if refresh_token not in tokens:
        return jsonify({"message": "Invalid or unknown refresh token."}), 403
    try:
        decoded = jwt.decode(refresh_token, REFRESH_SECRET, algorithms=["HS256"])
    except Exception:
        return jsonify({"message": "Invalid or expired refresh token."}), 403

    # rotate token
    tokens = [t for t in tokens if t != refresh_token]
    new_access = jwt.encode(
        {"email": decoded.get("email"), "exp": datetime.utcnow() + timedelta(minutes=15)},
        SECRET_KEY,
        algorithm="HS256",
    )
    new_refresh = jwt.encode(
        {"email": decoded.get("email"), "exp": datetime.utcnow() + timedelta(days=7)},
        REFRESH_SECRET,
        algorithm="HS256",
    )
    tokens.append(new_refresh)
    write_json_array(REFRESH_TOKENS_FILE, tokens)
    return jsonify({"accessToken": new_access, "refreshToken": new_refresh}), 200


@app.get(f"{API_PREFIX}/verifyAccessToken")
@require_auth
def verify_access_token():
    return jsonify({"message": "Token is valid"}), 200


@app.post(f"{API_PREFIX}/addMeeting")
@require_auth
def add_meeting():
    body = request.get_json(silent=True) or {}
    title = body.get("title")
    date = body.get("date")
    if not title or not date:
        return jsonify({"message": "Invalid data received"}), 400
    meetings = read_json_array(MEETINGS_FILE)
    next_id = int(meetings[-1]["id"]) + 1 if meetings else 1
    time_stamp = datetime.utcnow().isoformat()
    meeting = {"id": next_id, "title": title, "date": date, "timeStamp": time_stamp}
    meetings.append(meeting)
    write_json_array(MEETINGS_FILE, meetings)
    return jsonify({"message": "Meeting saved successfully", "meeting": meeting}), 200


@app.get(f"{API_PREFIX}/Meetings")
@require_auth
def get_meetings():
    meetings = read_json_array(MEETINGS_FILE)
    if len(meetings) == 0:
        return jsonify({"message": "No meetings found"}), 200
    return jsonify(meetings), 200


@app.put(f"{API_PREFIX}/updateMeeting/<int:meeting_id>")
@require_auth
def update_meeting(meeting_id: int):
    meetings = read_json_array(MEETINGS_FILE)
    if len(meetings) == 0:
        return jsonify({"message": "No Meeting Found!"}), 200
    body = request.get_json(silent=True) or {}
    title = body.get("title")
    date = body.get("date")
    if not title and not date:
        return jsonify({"message": "At least one value is needed to update."}), 400
    meeting = next((m for m in meetings if int(m.get("id")) == int(meeting_id)), None)
    if not meeting:
        return jsonify({"message": "Requested Meeting not Found!"}), 404
    if title:
        meeting["title"] = title
    if date:
        meeting["date"] = date
    write_json_array(MEETINGS_FILE, meetings)
    return jsonify({"message": "Successfully Updated Meeting"}), 200


@app.delete(f"{API_PREFIX}/deleteMeeting/<int:meeting_id>")
@require_auth
def delete_meeting(meeting_id: int):
    meetings = read_json_array(MEETINGS_FILE)
    if len(meetings) == 0:
        return jsonify({"message": "No Meeting Found!"}), 404
    idx = next((i for i, m in enumerate(meetings) if int(m.get("id")) == int(meeting_id)), -1)
    if idx == -1:
        return jsonify({"message": "Requested Meeting not Found!"}), 404
    meetings.pop(idx)
    write_json_array(MEETINGS_FILE, meetings)
    return jsonify({"message": "Meeting Has Been Deleted"}), 200


if __name__ == "__main__":
    ensure_file(MEETINGS_FILE)
    ensure_file(REFRESH_TOKENS_FILE)
    app.run(host="0.0.0.0", port=PORT, debug=True)


