"""Regression tests for scripts/check_artifact_manifests.py (issue #333).

``verify`` runs against a fake artifact broker: a local HTTP server that
answers ``/v1/stat`` and ``/v1/get`` like the real one (a presigned URL per
object) and serves the bytes from memory. ``check`` runs against throwaway
git repositories. Stdlib only.
"""

import contextlib
import hashlib
import http.server
import importlib.util
import io
import json
import os
import socket
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "check_artifact_manifests", ROOT / "scripts" / "check_artifact_manifests.py")
chk = importlib.util.module_from_spec(spec)
spec.loader.exec_module(chk)

REPO = "owner/repo"
ENV = {
    **os.environ,
    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
    "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t",
    "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull,
}


def key_for(sha):
    return f"evidence/owner__repo/{sha[:2]}/{sha}"


def entry(data: bytes, name="sim/b/records/r1.json", sha=None, size=None):
    sha = sha or hashlib.sha256(data).hexdigest()
    return {"sha256": sha, "size": len(data) if size is None else size, "kind": "evidence",
            "producer": {"tool": "klt", "version": "0.7.0", "loom.repo": REPO, "commit": None},
            "uri": f"artifact:{key_for(sha)}", "name": name}


class FakeBroker:
    """objects: {sha: bytes} the store holds. ``serve_override`` maps a sha to
    the bytes actually served (a corrupted object); ``key_override`` makes
    get answer a different key."""

    def __init__(self, objects, serve_override=None, key_override=None, refuse=None):
        self.objects = objects
        fake = self

        class H(http.server.BaseHTTPRequestHandler):
            def _send(self, status, payload=None, raw=None):
                raw = raw if raw is not None else json.dumps(payload).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if refuse:
                    return self._send(403, {"error": refuse, "message": "denied"})
                sha = body["sha256"]
                assert body["repo"] == REPO and body["kind"] == "evidence"
                if sha not in fake.objects:
                    if self.path == "/v1/stat":
                        return self._send(200, {"key": key_for(sha), "exists": False})
                    return self._send(404, {"error": "not_found", "message": "no object"})
                if self.path == "/v1/stat":
                    return self._send(200, {"key": key_for(sha), "exists": True,
                                            "size": len(fake.objects[sha])})
                key = (key_override or {}).get(sha, key_for(sha))
                return self._send(200, {"key": key, "exists": True, "method": "GET",
                                        "url": f"{fake.base}/obj/{sha}?X-Sig=secret"})

            def do_GET(self):
                sha = self.path.split("/obj/")[1].split("?")[0]
                data = (serve_override or {}).get(sha, fake.objects.get(sha))
                self._send(200, raw=data)

            def log_message(self, *a):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class Verify(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.dir = Path(td.name)
        self.a, self.b = b"alpha evidence\n", b"beta evidence\n"
        self.sha_a = hashlib.sha256(self.a).hexdigest()
        self.sha_b = hashlib.sha256(self.b).hexdigest()

    def manifest(self, *entries):
        p = self.dir / "m.manifest.json"
        p.write_text(json.dumps({"schema_version": 1, "entries": list(entries)}))
        return str(p)

    def run_verify(self, broker, path, env=None):
        out, err = io.StringIO(), io.StringIO()
        if broker is not None:
            self.addCleanup(broker.close)
        env = env if env is not None else {chk.ENV_BROKER: broker.base}
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            with patch.dict(os.environ, env, clear=True):
                rc = chk.main(["verify", path])
        return rc, out.getvalue(), err.getvalue()

    def test_match(self):
        broker = FakeBroker({self.sha_a: self.a, self.sha_b: self.b})
        path = self.manifest(entry(self.a), entry(self.b, name="sim/b/corners/r1/tt.log"))
        rc, out, err = self.run_verify(broker, path)
        self.assertEqual(rc, 0, err)
        self.assertIn("2 stored object(s) fetched and re-hashed", out)
        self.assertNotIn("X-Sig", out + err)  # presigned URL never printed

    def test_hash_mismatch(self):
        broker = FakeBroker({self.sha_a: self.a}, serve_override={self.sha_a: b"tampered\n"})
        rc, out, err = self.run_verify(broker, self.manifest(entry(self.a)))
        self.assertEqual(rc, 3)
        self.assertIn("hash_mismatch", out)

    def test_size_mismatch_against_manifest(self):
        broker = FakeBroker({self.sha_a: self.a})
        rc, out, _ = self.run_verify(broker, self.manifest(entry(self.a, size=len(self.a) + 1)))
        self.assertEqual(rc, 3)
        self.assertIn("size_mismatch", out)

    def test_missing_object(self):
        broker = FakeBroker({})
        rc, out, err = self.run_verify(broker, self.manifest(entry(self.a)))
        self.assertEqual(rc, 3)
        self.assertIn("missing", out)
        self.assertIn("1 of 1", err)

    def test_key_mismatch(self):
        wrong_repo = key_for(self.sha_a).replace("owner__repo", "owner__other")
        for key in (key_for("f" * 64), wrong_repo):
            with self.subTest(key=key):
                broker = FakeBroker({self.sha_a: self.a}, key_override={self.sha_a: key})
                rc, out, _ = self.run_verify(broker, self.manifest(entry(self.a)))
                self.assertEqual(rc, 3)
                self.assertIn("key_mismatch", out)

    def test_broker_refusal_is_error_not_pass(self):
        broker = FakeBroker({self.sha_a: self.a}, refuse="not_granted")
        rc, _, err = self.run_verify(broker, self.manifest(entry(self.a)))
        self.assertEqual(rc, 2)
        self.assertIn("not_granted", err)

    def test_unreachable_broker_fails_closed(self):
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()
        rc, _, err = self.run_verify(None, self.manifest(entry(self.a)),
                                     env={chk.ENV_BROKER: f"http://127.0.0.1:{port}"})
        self.assertEqual(rc, 2)
        self.assertIn("failing closed", err)

    def test_malformed_broker_url_is_exit_2_and_never_echoed(self):
        # A non-numeric port or an unterminated IPv6 host used to escape as
        # an uncaught http.client.InvalidURL / ValueError -- exit 1 by
        # traceback, the port text in the message -- instead of the
        # documented broker-error exit.
        path = self.manifest(entry(self.a))
        for base in ("http://127.0.0.1:notaport", "http://127.0.0.1:99999",
                     "http://127.0.0.1:SECRET_PORT", "http://[::1"):
            with self.subTest(base):
                rc, _, err = self.run_verify(None, path, env={chk.ENV_BROKER: base})
                self.assertEqual(rc, chk.EXIT_ERROR, err)
                self.assertIn("not a plain http(s) URL", err)
                self.assertNotIn("SECRET", err)

    def test_malformed_presigned_url_is_refused_without_quoting_it(self):
        # The presigned URL is a bearer credential: a malformed one is a
        # ToolError that names none of it (InvalidURL used to quote the port).
        for label, url in (
                ("non-numeric port", "http://127.0.0.1:SECRET_PORT/obj?X-Sig=SECRET"),
                ("port out of range", "http://127.0.0.1:99999/obj?X-Sig=SECRET"),
                ("unterminated IPv6 host", "http://[::1/obj?X-Sig=SECRET"),
                ("space in host", "http://a b/obj?X-Sig=SECRET"),
                ("credentials", "http://u:SECRET@host/obj")):
            with self.subTest(label):
                with self.assertRaises(chk.ToolError) as cm:
                    chk._fetch_hash(url)
                self.assertNotIn("SECRET", str(cm.exception))

    def test_broker_timeout_bounds_a_silent_server(self):
        # ``timeout`` is what the writer's preflight probe shortens; it must
        # reach the socket, not just sit on the Broker.
        srv = socket.socket()
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        self.addCleanup(srv.close)
        base = f"http://127.0.0.1:{srv.getsockname()[1]}"
        started = time.monotonic()
        with self.assertRaisesRegex(chk.ToolError, "unreachable"):
            chk.Broker(base, timeout=0.5).call("stat", {})
        self.assertLess(time.monotonic() - started, 10)

    def test_no_broker_configured_is_not_a_pass(self):
        rc, _, err = self.run_verify(None, self.manifest(entry(self.a)), env={})
        self.assertEqual(rc, 2)
        self.assertIn("not a pass", err)

    def test_invalid_manifest(self):
        broker = FakeBroker({})
        bad = entry(self.a)
        bad["extra"] = 1
        rc, _, err = self.run_verify(broker, self.manifest(bad))
        self.assertEqual(rc, 1)
        self.assertIn("unknown field", err)


class Schema(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(chk.manifest_problems({"schema_version": 1,
                                                "entries": [entry(b"x")]}), [])

    def test_rejections(self):
        e = entry(b"x")
        cases = {
            "uri key does not end": {**e, "uri": "artifact:" + key_for("a" * 64)},
            "kind must be": {**e, "kind": "pdk"},
            "name must be": {**e, "name": "/abs/path"},
            "name is required": {k: v for k, v in e.items() if k != "name"},
            "size must be": {**e, "size": 0},
            "different repo": {**e, "producer": {**e["producer"], "loom.repo": "x/y"}},
            "producer must carry": {**e, "producer": {"tool": "klt"}},
        }
        for needle, bad in cases.items():
            with self.subTest(needle):
                problems = chk.manifest_problems({"schema_version": 1, "entries": [bad]})
                self.assertTrue(any(needle in p for p in problems), problems)
        self.assertEqual(chk.manifest_problems({"schema_version": 1, "entries": []}),
                         ["has no entries"])
        dup = chk.manifest_problems({"schema_version": 1, "entries": [e, e]})
        self.assertTrue(any("duplicate name" in p for p in dup))

    def test_only_the_artifact_scheme_is_accepted(self):
        # Operator ruling H1 (2AMLogic/2am#5553): the uri is the logical
        # artifact:<key>; a bucket-naming uri or any other scheme is refused.
        e = entry(b"x")
        self.assertEqual(chk.uri_key(e["uri"]), key_for(e["sha256"]))
        key = key_for(e["sha256"])
        legacy = "s3" + "://"  # built, so a grep for the literal stays clean
        for uri in (f"{legacy}bucket/{key}", f"{legacy}{key}", f"https://host/{key}",
                    f"file:///{key}", f"Artifact:{key}", f"artifact:/{key}",
                    f"artifact:{key} ", "artifact:", key, None, 7):
            with self.subTest(uri=uri):
                self.assertIsNone(chk.uri_key(uri))
                problems = chk.manifest_problems({"schema_version": 1,
                                                  "entries": [{**e, "uri": uri}]})
                self.assertTrue(any("uri must be artifact:<key>" in p for p in problems),
                                problems)


class Check(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name)
        self.git("init", "-q", "-b", "main")
        self.write("README.md", "r\n")
        self.commit()

    def git(self, *a):
        return subprocess.run(["git", "-C", str(self.root), *a], env=ENV, check=True,
                              capture_output=True).stdout.decode().strip()

    def write(self, rel, text):
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", "c")

    def run_check(self):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = chk.main(["check", "--repo", str(self.root), "--tree", "HEAD"])
        return rc, out.getvalue(), err.getvalue()

    def add_manifest(self, *entries, name="b-r1.manifest.json"):
        self.write(f"manifests/artifacts/{name}",
                   json.dumps({"schema_version": 1, "entries": list(entries)}))

    def test_no_manifests_is_ok_and_says_not_hash_verified(self):
        rc, out, _ = self.run_check()
        self.assertEqual(rc, 0)
        self.assertIn("NOT hash-verified", out)

    def test_valid_manifest_with_summary_passes(self):
        self.add_manifest(entry(b"x"))
        self.write("sim/b/records/r1.md", "# summary\n")
        self.commit()
        rc, out, err = self.run_check()
        self.assertEqual(rc, 0, err)
        self.assertIn("1 manifest(s), 1 entry", out)

    def test_layout_signoff_name_passes_and_other_roots_fail(self):
        name = "layout/lvs/reports/b/r1.lvs.txt"
        self.add_manifest(entry(b"x", name=name))
        self.commit()
        rc, _, err = self.run_check()
        self.assertEqual(rc, 0, err)
        self.add_manifest(entry(b"y", name="spec/r1.txt"), name="c-r1.manifest.json")
        self.commit()
        rc, _, err = self.run_check()
        self.assertEqual(rc, 1)
        self.assertIn("canonical relative", err)

    def test_committed_blob_beside_manifest_fails(self):
        self.add_manifest(entry(b"x"))
        self.write("sim/b/records/r1.json", "x")  # the stored bytes, committed too
        self.commit()
        rc, _, err = self.run_check()
        self.assertEqual(rc, 1)
        self.assertIn("no blob fallback", err)

    def test_malformed_manifest_fails(self):
        self.add_manifest({"sha256": "nope"})
        self.commit()
        rc, _, err = self.run_check()
        self.assertEqual(rc, 1)
        self.assertIn("b-r1.manifest.json: entry 0", err)

    def test_stray_file_in_manifest_dir_fails(self):
        self.write("manifests/artifacts/blob.bin", "x")
        self.commit()
        rc, _, err = self.run_check()
        self.assertEqual(rc, 1)
        self.assertIn("only <bench>-<run-id>.manifest.json", err)

    def test_unavailable_revision_is_exit_2(self):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = chk.main(["check", "--repo", str(self.root), "--tree", "nope"])
        self.assertEqual(rc, 2)


class RepoManifests(unittest.TestCase):
    def test_head_manifests_pass(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = chk.main(["check", "--repo", str(ROOT), "--tree", "HEAD"])
        self.assertEqual(rc, 0)

    def test_no_storage_location_in_committed_manifests(self):
        # A manifest names no bucket or ARN; git grep exits 1 on no match.
        p = subprocess.run(["git", "-C", str(ROOT), "grep", "-nE", "s3://|arn:aws:",
                            "HEAD", "--", "manifests/"],
                           capture_output=True, text=True, check=False)
        self.assertEqual((p.returncode, p.stdout), (1, ""))


if __name__ == "__main__":
    unittest.main()
