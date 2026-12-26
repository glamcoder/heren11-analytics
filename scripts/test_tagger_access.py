import base64
import functools
import hashlib
import json
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "apps/tagger"))
import access  # noqa: E402

DOMAIN, AUD, EMAIL = "team.cloudflareaccess.com", "ab" * 32, "zoe@example.org"

# Precomputed throwaway RSA primes (generated with random.Random(1) and random.Random(2)).
# For tests only: anyone can read or recompute them.
_TEST_PRIMES = {
    1: (
        int("eab71cab529b97728b9d3f47844497a462e1faa4491b8f6edc59bb7f84fe09a34e1c2f72f9e1167a3da14a118a55fc2e5b4e6012868befb0d3bdc69856c1294de2a1bcfd6f20ab1fdbe3ef75172059b20e8eac3e8620e74d0d7e541ae6d9c9c45b33a9c69782277f86e1ccc098d5a3e6faa34cd45a0322d948b70083ee09f973", 16),
        int("fedd353b8579f73a11e50608f76f450352506368eb38ba5bbdfcf2d4cd609e91efb3b13b82af614a205caf09d0f492148ce5d24e435457a75a30e51ccb49db1d2e5171e2ff71df500a3e0673b76e10c83fa00a4f8eba6a34b51745918a757c035f97e3d87bf907d0b976dc40e277029642894c84f4015e18ae85b4ce7110bb43", 16),
    ),
    2: (
        int("e251be8c2110d5893f8e2df7406da8816b0f4c495ab94f28107a6872d99a48fbd48f803b51c0d0d96144c509181cec19acece21a0b56fc255d2af83e717297fb824def4f99bda280feec33f232d4ec70919c7d41fc4f5695b511f1421c03821323af56cd05cdc4ad80094c2de69c4becdb85c6778bacb3fce46447f2b048145d", 16),
        int("d3b172cbffbd2f1ad588a68b29181094670d6b18979ddd01789293c519861388179bc2c6a7ae002099f122609ec33585ae37aa89504c6172a451dbfabb7eabfcfe0f9a6b8f1267713a3ea23bc80c667f6a8ff2f8e8ec6db7d5e6376c97abf82aa87f7be90163e8eab47597990cd2c6f3c51ac10ee361c8d3c7c88a8983d1c7d1", 16),
    ),
}


@functools.cache
def key(seed=1):
    """A throwaway RSA key (n, d), the same on every run."""
    p, q = _TEST_PRIMES[seed]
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
    def test_valid_pass_and_all_invalid_tokens_refused(self):
        a = checker()
        good = pass_for()
        self.assertEqual(a.person(good), EMAIL)
        self.assertEqual(a.person(pass_for("Zoe@Example.org", aud=AUD)), EMAIL)

        head, body, signature = good.split(".")
        forged = b64(json.dumps({"aud": [AUD], "iss": f"https://{DOMAIN}", "exp": time.time() + 600,
                                 "email": "evil@example.org"}).encode())
        unsigned = b64(json.dumps({"alg": "none", "kid": "k1"}).encode())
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

    def test_key_rotation_flood_guard_and_outage(self):
        served = [certs(("k1", 1))]
        fetched = []

        def fetch():
            fetched.append(1)
            return served[0]

        a = checker(fetch)
        self.assertEqual(a.person(pass_for()), EMAIL)
        for i in range(20):
            a.person(pass_for(kid=f"x{i}"))
        self.assertEqual(len(fetched), 1)  # unknown kids do not flood Cloudflare
        served[0] = certs(("k1", 1), ("k2", 2))
        a._tried = float("-inf")
        self.assertEqual(a.person(pass_for(seed=2, kid="k2")), EMAIL)

        def down():
            raise OSError("no network")
        with self.assertRaises(access.Unavailable):
            checker(down).person(pass_for())
        a._fetch, a._tried, a._fetched = down, float("-inf"), float("-inf")
        self.assertEqual(a.person(pass_for()), EMAIL)


if __name__ == "__main__":
    unittest.main()
