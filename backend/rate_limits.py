from flask import session
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address


def remote_rate_limit_key():
    return get_remote_address()


def rate_limit_key():
    user_id = session.get("user_id")
    return f"user:{user_id}" if user_id is not None else get_remote_address()


limiter = Limiter(key_func=rate_limit_key)
