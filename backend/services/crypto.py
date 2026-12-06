import base64
import hashlib
import json

from cryptography.fernet import Fernet
from django.conf import settings


def get_fernet():
    key = base64.urlsafe_b64encode(hashlib.sha256(settings.FERNET_SECRET.encode("utf-8")).digest())
    return Fernet(key)


def encrypt_text(value):
    if value is None or value == "":
        return None
    return get_fernet().encrypt(str(value).encode("utf-8"))


def decrypt_text(token):
    if not token:
        return ""
    if isinstance(token, memoryview):
        token = token.tobytes()
    return get_fernet().decrypt(bytes(token)).decode("utf-8")


def encrypt_json(value):
    return encrypt_text(json.dumps(value or {}))


def decrypt_json(token):
    raw = decrypt_text(token)
    return json.loads(raw) if raw else {}
