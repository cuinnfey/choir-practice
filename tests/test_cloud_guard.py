import json
import shutil
import tempfile
import unittest
from pathlib import Path

from util import sys  # noqa: F401  (sets import path)
from choir_practice.audio import ChoirError, WavWriter
from choir_practice.cloud import LalalSeparator, ReplicateSeparator, Transport
from choir_practice.config import Settings
from choir_practice.guard import separate_song
from choir_practice.synth import make_demo_song


class FakeTransport(Transport):
    """Scripted answers; records every request so tests can check exactly what was sent."""

    def __init__(self, routes):
        self.routes, self.calls = routes, []

    def request(self, method, url, headers=None, data=None, timeout=0):
        self.calls.append((method, url, dict(headers or {}), data))
        for (m, frag), reply in self.routes:
            if m == method and frag in url:
                r = reply(data) if callable(reply) else reply
                return (200, r if isinstance(r, bytes) else json.dumps(r).encode())
        return 404, b"{}"


def wav_bytes(tmp):
    p = Path(tmp) / "x.wav"
    with WavWriter(p) as w:
        import numpy as np
        w.write(np.zeros((4410, 2), np.float32))
    return p.read_bytes()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="choir_test_"))
        self.song = make_demo_song(self.tmp, seconds=6.0, name="My Secret Title")
        self.settings = Settings(home=self.tmp / "home")
        self.out = self.tmp / "out"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


class GuardRules(Base):
    def run_guard(self, cloud, **kw):
        return separate_song(self.song, self.out, "lalal", self.settings, local_fallback="mock",
                             cloud_factory=lambda p: cloud, **kw)

    def lalal(self, routes=(), env=None):
        env = {"LALAL_LICENSE_KEY": "k", "LALAL_PRICE_PER_MIN_USD": "0.10"} if env is None else env
        t = FakeTransport(list(routes))
        return LalalSeparator(env=env, transport=t, sleep=lambda s: None), t

    def test_off_by_default(self):
        c, t = self.lalal()
        with self.assertRaises(ChoirError) as e:
            self.run_guard(c, consent=True)
        self.assertIn("switched off", str(e.exception))
        self.assertEqual(t.calls, [])

    def test_needs_consent(self):
        self.settings.cloud_enabled = True
        c, t = self.lalal()
        with self.assertRaises(ChoirError) as e:
            self.run_guard(c, consent=False)
        self.assertIn("warning", str(e.exception))
        self.assertEqual(t.calls, [])

    def test_over_cap_sends_nothing_and_falls_back(self):
        self.settings.cloud_enabled = True
        self.settings.max_usd_per_song = 0.001
        c, t = self.lalal()
        r = self.run_guard(c, consent=True)
        self.assertTrue(r.fell_back)
        self.assertEqual(t.calls, [])
        self.assertIn("nothing was sent", r.notice)

    def test_unknown_price_sends_nothing(self):
        self.settings.cloud_enabled = True
        c, t = self.lalal(env={"LALAL_LICENSE_KEY": "k"})
        r = self.run_guard(c, consent=True)
        self.assertTrue(r.fell_back)
        self.assertEqual(t.calls, [])

    def test_missing_key_falls_back(self):
        self.settings.cloud_enabled = True
        c, t = self.lalal(env={"LALAL_PRICE_PER_MIN_USD": "0.1"})
        r = self.run_guard(c, consent=True)
        self.assertTrue(r.fell_back)
        self.assertEqual(t.calls, [])

    def test_failed_call_falls_back_to_local(self):
        self.settings.cloud_enabled = True
        c, t = self.lalal()  # every route 404s
        r = self.run_guard(c, consent=True)
        self.assertTrue(r.fell_back)
        self.assertEqual(r.provider_used, "mock")
        self.assertEqual(set(r.stems), {"vocals", "drums", "bass", "other"})
        log = (self.settings.home / "cloud_audit.jsonl").read_text()
        self.assertIn("fallback", log)
        self.assertNotIn("Secret", log)  # no file names in the audit log

    def test_happy_path_sends_one_file_with_generic_name_and_key_only_in_header(self):
        self.settings.cloud_enabled = True
        audio = wav_bytes(self.tmp)
        routes = [
            (("POST", "/upload/"), {"id": "src1", "name": "audio.wav", "size": 1, "duration": 6, "expires": 1}),
            (("POST", "/split/stem_separator/"), {"task_id": "t1"}),
            (("POST", "/check/"), {"result": {"t1": {"status": "success", "source_id": "src1", "result": {
                "duration": 6, "tracks": [
                    {"type": "stem", "label": "vocals", "url": "https://cdn.example/v.wav"},
                    {"type": "back", "label": "no_vocals", "url": "https://cdn.example/b.wav"}]}}}}),
            (("GET", "cdn.example"), audio),
            (("POST", "/delete/"), {}),
        ]
        c, t = self.lalal(routes)
        r = self.run_guard(c, consent=True)
        self.assertFalse(r.fell_back)
        self.assertEqual(set(r.stems), {"vocals", "accompaniment"})
        uploads = [x for x in t.calls if "/upload/" in x[1]]
        self.assertEqual(len(uploads), 1)
        self.assertIn("audio.wav", uploads[0][2]["Content-Disposition"])
        self.assertNotIn(b"Secret", uploads[0][3][:200])
        for _m, url, headers, _d in t.calls:
            self.assertNotIn("?", url)  # no query string at all, so no key in a URL
            self.assertNotIn("license", url.lower())
        self.assertEqual(uploads[0][2]["X-License-Key"], "k")
        self.assertTrue(any("/delete/" in x[1] for x in t.calls))  # cleaned up on their side

    def test_local_provider_never_touches_cloud(self):
        r = separate_song(self.song, self.out, "mock", self.settings, cloud_factory=lambda p: 1 / 0)
        self.assertFalse(r.fell_back)


class ReplicateShape(Base):
    def test_flow_and_version_required(self):
        env = {"REPLICATE_API_TOKEN": "tok"}
        t = FakeTransport([])
        with self.assertRaises(ChoirError) as e:
            ReplicateSeparator(env=env, transport=t).separate(self.song, self.out)
        self.assertIn("REPLICATE_DEMUCS_VERSION", str(e.exception))
        self.assertEqual(t.calls, [])
        env["REPLICATE_DEMUCS_VERSION"] = "abc"
        audio = wav_bytes(self.tmp)
        t = FakeTransport([
            (("POST", "/files"), {"urls": {"get": "https://api.replicate.com/v1/files/f1"}}),
            (("POST", "/predictions"), {"urls": {"get": "https://api.replicate.com/v1/predictions/p1"}}),
            (("GET", "/predictions/p1"), {"status": "succeeded", "output": {
                "vocals": "https://replicate.delivery/v.wav", "drums": "https://replicate.delivery/d.wav"}}),
            (("GET", "replicate.delivery"), audio),
        ])
        stems = ReplicateSeparator(env=env, transport=t, sleep=lambda s: None).separate(self.song, self.out)
        self.assertEqual(set(stems), {"vocals", "drums"})
        up = next(c for c in t.calls if c[1].endswith("/files"))
        self.assertIn(b'filename="audio.wav"', up[3])
        self.assertNotIn(b"Secret", up[3][:300])
        self.assertEqual(up[2]["Authorization"], "Bearer tok")
        dl = [c for c in t.calls if "replicate.delivery" in c[1]]
        self.assertTrue(all("Authorization" not in c[2] for c in dl))  # token not sent to the file host

    def test_estimate(self):
        self.assertEqual(ReplicateSeparator(env={}).estimate_usd(200), 0.010)
        self.assertIsNone(LalalSeparator(env={}).estimate_usd(200))
        self.assertAlmostEqual(LalalSeparator(env={"LALAL_PRICE_PER_MIN_USD": "0.3"}).estimate_usd(120), 0.6)


if __name__ == "__main__":
    unittest.main()
