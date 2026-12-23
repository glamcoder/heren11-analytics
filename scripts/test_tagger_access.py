import base64
import functools
import hashlib
import json
import random
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "apps/tagger"))
import access  # noqa: E402

DOMAIN, AUD, EMAIL = "team.cloudflareaccess.com", "ab" * 32, "zoe@example.org"


def _prime(rng, bits=1024):
    while True:
        n = rng.getrandbits(bits) | (3 << (bits - 2)) | 1
        if all(n % p for p in (3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37)) and n % 65537 != 1 \
                and all(pow(a, n - 1, n) == 1 for a in (2, 3, 5, 7)):
            return n


@functools.cache
def key(seed=1):
    """A throwaway RSA key (n, d), the same on every run. For tests only: anyone can recompute it."""
    rng = random.Random(seed)
    p, q = _prime(rng), _prime(rng)
    return p * q, pow(65537, -1, (p - 1) * (q - 1))


def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def number(n):
    return b64(n.to_bytes((n.bit_length() + 7) // 8, "big"))


def certs(*pairs):
    return {"keys": [{"kid": kid, "kty": "RSA", "alg": "RS256", "e": "AQAB", "n": number(key(seed)[0])}
                     for kid, seed in pairs]}


def pass_for(email=EMAIL, seed=1, kid="k1", alg="RS256", **claims):
    body = {"aud": [AUD], "iss": f"https://{DOMAIN}", "exp": time.time() + 600, "nbf": time.time() - 5, "email": email}
    body = {k: v for k, v in {**body, **claims}.items() if v is not None}
    text = f"{b64(json.dumps({'alg': alg, 'kid': kid}).encode())}.{b64(json.dumps(body).encode())}"
    n, d = key(seed)
    size = (n.bit_length() + 7) // 8
    tail = b"\x00" + access.SHA256_PREFIX + hashlib.sha256(text.encode()).digest()
    padded = b"\x00\x01" + b"\xff" * (size - 2 - len(tail)) + tail
    return f"{text}.{b64(pow(int.from_bytes(padded, 'big'), d, n).to_bytes(size, 'big'))}"


def checker(fetch=lambda: certs(("k1", 1))):
    return access.Access(DOMAIN, AUD, fetch=fetch)


class AccessTest(unittest.TestCase):
    def test_valid_pass_names_the_person(self):
        self.assertEqual(checker().person(pass_for()), EMAIL)
        self.assertEqual(checker().person(pass_for("Zoe@Example.org", aud=AUD)), EMAIL)

    def test_everything_else_is_refused(self):
        good = pass_for()
        head, body, signature = good.split(".")
        forged = b64(json.dumps({"aud": [AUD], "iss": f"https://{DOMAIN}", "exp": time.time() + 600,
                                 "email": "evil@example.org"}).encode())
        unsigned = b64(json.dumps({"alg": "none", "kid": "k1"}).encode())
        a = checker()
        for name, token in {
            "nothing": None, "empty": "", "garbage": "a.b.c", "not base64": "é.é.é",
            "changed claims": f"{head}.{forged}.{signature}", "no signature": f"{head}.{body}.",
            "signed by someone else": pass_for(seed=2), "unknown key": pass_for(kid="k9"),
            "unsigned": f"{unsigned}.{body}.", "other algorithm": pass_for(alg="HS256"),
            "another application": pass_for(aud=["cd" * 32]), "another team": pass_for(iss="https://x.cloudflareaccess.com"),
            "expired": pass_for(exp=time.time() - 120), "no expiry": pass_for(exp=None),
            "not valid yet": pass_for(nbf=time.time() + 600), "no person": pass_for(email=None),
            "empty person": pass_for(email=""), "odd claims": pass_for(exp="soon"),
        }.items():
            with self.subTest(name):
                self.assertIsNone(a.person(token))
        self.assertEqual(a.person(good), EMAIL)

    def test_new_signing_key_is_picked_up(self):
        served = [certs(("k1", 1))]
        a = checker(lambda: served[0])
        self.assertEqual(a.person(pass_for()), EMAIL)
        served[0] = certs(("k1", 1), ("k2", 2))
        a._tried = float("-inf")  # the pause between two fetches is over
        self.assertEqual(a.person(pass_for(seed=2, kid="k2")), EMAIL)

    def test_made_up_key_ids_do_not_flood_cloudflare(self):
        fetched = []

        def fetch():
            fetched.append(1)
            return certs(("k1", 1))
        a = checker(fetch)
        for i in range(20):
            a.person(pass_for(kid=f"x{i}"))
        self.assertEqual(len(fetched), 1)

    def test_outage(self):
        def down():
            raise OSError("no network")
        a = checker(down)
        with self.assertRaises(access.Unavailable):
            a.person(pass_for())
        a = checker()
        self.assertEqual(a.person(pass_for()), EMAIL)
        a._fetch, a._tried, a._fetched = down, float("-inf"), float("-inf")
        self.assertEqual(a.person(pass_for()), EMAIL)  # goes on with the keys it has


if __name__ == "__main__":
    unittest.main()
