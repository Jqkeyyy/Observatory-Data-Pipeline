from flask import session
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address


def user_or_ip():
    user_id = session.get("user_id")
    return f"user:{user_id}" if user_id is not None else f"ip:{get_remote_address()}"


limiter = Limiter(key_func=user_or_ip)
