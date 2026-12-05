import os
import json
import time
import hmac
import hashlib
import base64
from django.conf import settings
from django.contrib.auth import authenticate
from django.contrib.auth.models import User
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST, require_GET

SECRET = getattr(settings, "WSCHAT_SHARED_SECRET", None) or os.environ.get("WSCHAT_SHARED_SECRET", "")

def make_signed_payload(payload: dict) -> str:
    """Encodes and HMAC-signs a payload matching verify_wschat_token (with '=' padding preserved)."""
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).decode("ascii")
    sig = hmac.new(SECRET.encode("utf-8"), b64.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"

def verify_auth_token(auth_token: str):
    """Verifies a 7-day mobile session token and returns (user_id, username) or None."""
    try:
        b64, sig = auth_token.split(".", 1)
        expected_sig = hmac.new(SECRET.encode("utf-8"), b64.encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected_sig):
            return None
        payload = json.loads(base64.urlsafe_b64decode(b64.encode("ascii")).decode("utf-8"))
        if payload.get("exp", 0) < time.time() or payload.get("type") != "mobile_auth":
            return None
        return payload.get("uid"), payload.get("u")
    except Exception:
        return None

def make_mobile_auth_token(user) -> str:
    return make_signed_payload({
        "type": "mobile_auth",
        "uid": user.id,
        "u": user.username,
        "exp": int(time.time()) + 86400 * 7,  # 7 days
    })

def make_room_ws_token(username: str, room_name: str) -> str:
    return make_signed_payload({
        "u": username,
        "r": room_name,
        "exp": int(time.time()) + 3600,  # 1 hour per room connection
    })

@csrf_exempt
@require_POST
def api_login(request):
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({"error": "Invalid JSON"}, status=400)

    username = data.get("username", "").strip()
    password = data.get("password", "")
    user = authenticate(username=username, password=password)

    if not user:
        return JsonResponse({"error": "Invalid username or password"}, status=401)

    return JsonResponse({
        "user_id": user.id,
        "username": user.username,
        "auth_token": make_mobile_auth_token(user),
    })

@csrf_exempt
@require_POST
def api_signup(request):
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({"error": "Invalid JSON"}, status=400)

    username = data.get("username", "").strip()
    password = data.get("password", "")

    if not username or not password:
        return JsonResponse({"error": "Username and password required"}, status=400)
    if User.objects.filter(username__iexact=username).exists():
        return JsonResponse({"error": "Username already taken"}, status=400)

    user = User.objects.create_user(username=username, password=password)
    return JsonResponse({
        "user_id": user.id,
        "username": user.username,
        "auth_token": make_mobile_auth_token(user),
    }, status=201)

@require_GET
def api_users(request):
    users = list(User.objects.values("id", "username").order_by("username"))
    return JsonResponse({"users": users})

@csrf_exempt
@require_POST
def api_ws_token(request):
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({"error": "Invalid JSON"}, status=400)

    auth_token = data.get("auth_token", "")
    room_name = data.get("room_name", "").strip()

    verified = verify_auth_token(auth_token)
    if not verified:
        return JsonResponse({"error": "Unauthorized"}, status=401)

    user_id, username = verified
    if not room_name:
        return JsonResponse({"error": "room_name is required"}, status=400)

    # Enforce DM room membership just like ChatConsumer
    if room_name.startswith("dm_"):
        parts = room_name.split("_")
        if (
            len(parts) != 3
            or not parts[1].isdigit()
            or not parts[2].isdigit()
            or int(parts[1]) >= int(parts[2])
            or user_id not in {int(parts[1]), int(parts[2])}
        ):
            return JsonResponse({"error": "Forbidden DM room"}, status=403)

    return JsonResponse({
        "ws_token": make_room_ws_token(username, room_name),
    })



def make_ws_token(user):
    """Generates an HMAC-signed token compatible with ChatConsumer (?token=)."""
    payload = {
        "user_id": user.id,
        "username": user.username,
        "exp": int(time.time()) + 86400 * 7,  # Valid for 7 days
    }
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).decode("utf-8").rstrip("=")
    secret = settings.WSCHAT_SHARED_SECRET.encode("utf-8")
    sig = hmac.new(secret, b64.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"


@csrf_exempt
@require_POST
def api_login(request):
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({"error": "Invalid JSON"}, status=400)

    username = data.get("username", "").strip()
    password = data.get("password", "")
    user = authenticate(username=username, password=password)

    if not user:
        return JsonResponse({"error": "Invalid username or password"}, status=401)

    return JsonResponse({
        "user_id": user.id,
        "username": user.username,
        "token": make_ws_token(user),
    })


@csrf_exempt
@require_POST
def api_signup(request):
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({"error": "Invalid JSON"}, status=400)

    username = data.get("username", "").strip()
    password = data.get("password", "")

    if not username or not password:
        return JsonResponse({"error": "Username and password required"}, status=400)
    if User.objects.filter(username__iexact=username).exists():
        return JsonResponse({"error": "Username already taken"}, status=400)

    user = User.objects.create_user(username=username, password=password)
    return JsonResponse({
        "user_id": user.id,
        "username": user.username,
        "token": make_ws_token(user),
    }, status=201)


@require_GET
def api_users(request):
    users = list(User.objects.values("id", "username").order_by("username"))
    return JsonResponse({"users": users})
