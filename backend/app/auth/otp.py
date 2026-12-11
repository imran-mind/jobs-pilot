"""One-time sign-in codes: generation and HMAC hashing. Codes are never stored or logged."""

import hashlib
import hmac
import secrets

CODE_LENGTH = 6


def generate_code() -> str:
    return f"{secrets.randbelow(10**CODE_LENGTH):0{CODE_LENGTH}d}"


def hash_code(secret: str, email: str, code: str) -> str:
    msg = f"{email}:{code}".encode()
    return hmac.new(secret.encode(), msg, hashlib.sha256).hexdigest()


def code_matches(secret: str, email: str, code: str, stored_hash: str) -> bool:
    return hmac.compare_digest(hash_code(secret, email, code), stored_hash)


def hash_email(email: str) -> str:
    """For logs: lets us correlate events without writing the address."""
    return hashlib.sha256(email.encode()).hexdigest()[:12]
