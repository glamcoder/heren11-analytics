"""Check the signed pass that Cloudflare Access adds to every request it lets through.

Access is the login: it decides who gets in. This check makes sure a request really came
through it, so the tagger stays closed if the Access application is ever removed or changed.
The pass is a JWT signed with RS256; the standard library has no RSA, but checking a
signature with a public key needs only pow() and a comparison (RFC 8017, 8.2.2).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import threading
import time
import urllib.request

DOMAIN = re.compile(r"[a-z0-9-]+\.cloudflareaccess\.com")
AUDIENCE = re.compile(r"[0-9a-f]{64}")
SHA256_PREFIX = bytes.fromhex("3031300d060960864801650304020105000420")


class Unavailable(Exception):
    """Cloudflare's signing keys can't be fetched, so no pass can be checked."""


def _decode(part: str) -> bytes:
    return base64.b64decode(part + "=" * (-len(part) % 4), altchars=b"-_", validate=True)


def signed_by(key: tuple[int, int], message: bytes, signature: bytes) -> bool:
    n, e = key
    size = (n.bit_length() + 7) // 8
    value = int.from_bytes(signature, "big")
    if len(signature) != size or value >= n:
        return False
    tail = b"\x00" + SHA256_PREFIX + hashlib.sha256(message).digest()
    expected = b"\x00\x01" + b"\xff" * (size - 2 - len(tail)) + tail
    return hmac.compare_digest(pow(value, e, n).to_bytes(size, "big"), expected)


class Access:
    MAX_AGE, RETRY, LEEWAY = 86400, 10, 60  # seconds: refresh keys daily, pause between fetches, clock difference

    def __init__(self, domain: str, audience: str, fetch=None) -> None:
        self.issuer, self.audience = f"https://{domain}", audience
        self._fetch = fetch or self._download
        self._keys: dict[str, tuple[int, int]] = {}
        self._fetched = self._tried = float("-inf")
        self._lock = threading.Lock()

    def _download(self) -> dict:
        request = urllib.request.Request(f"{self.issuer}/cdn-cgi/access/certs", headers={"User-Agent": "hs11-tagger/1"})
        with urllib.request.urlopen(request, timeout=5) as response:
            return json.loads(response.read(1 << 20))

    def _key(self, kid: str) -> tuple[int, int] | None:
        """The public key with this id. Cloudflare changes keys every few weeks, so an unknown one means: look again."""
        with self._lock:
            now = time.monotonic()
            if (kid not in self._keys or now - self._fetched > self.MAX_AGE) and now - self._tried > self.RETRY:
                self._tried = now
                try:
                    keys = {k["kid"]: tuple(int.from_bytes(_decode(k[x]), "big") for x in ("n", "e"))
                            for k in self._fetch()["keys"] if k.get("kty") == "RSA"}
                    self._keys = {i: k for i, k in keys.items() if k[0].bit_length() >= 2048}
                    self._fetched = now
                except (OSError, ValueError, KeyError, TypeError, AttributeError):
                    pass  # keep the keys we have
            if not self._keys:
                raise Unavailable
            return self._keys.get(kid)

    def person(self, token: str | None) -> str | None:
        """The email address on a valid, unexpired pass for this application; None for anything else."""
        try:
            head, body, signature = (token or "").split(".")
            header, claims = json.loads(_decode(head)), json.loads(_decode(body))
            if header["alg"] != "RS256":
                return None
            key = self._key(str(header["kid"]))
            if key is None or not signed_by(key, f"{head}.{body}".encode(), _decode(signature)):
                return None
            audience, now = claims["aud"], time.time()
            good = (self.audience in (audience if isinstance(audience, list) else [audience])
                    and claims["iss"] == self.issuer
                    and claims["exp"] > now - self.LEEWAY and claims.get("nbf", 0) < now + self.LEEWAY)
            return claims["email"].strip().lower() or None if good else None
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
            return None
