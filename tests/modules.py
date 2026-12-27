"""Exercise Mailman's module driver without contacting a remote service."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import modules


def write(root, name, data):
    p = root / (name + ".ltr")
    p.write_text(data, encoding="utf-8")
    return p


def run(path, stage=0, action="run", offline=True):
    return subprocess.run([str(ROOT / "mailman"), action, str(path)],
                          env={**os.environ, "LATTER_STAGE": str(stage), "LATTER_OFFLINE": "1" if offline else "0"},
                          capture_output=True, timeout=20)


def expect(path, output, stage):
    r = run(path, stage)
    assert (r.returncode, r.stdout) == (0, output), (stage, r.returncode, r.stdout, r.stderr)


def error(path, message, action="check"):
    r = run(path, action=action)
    assert r.returncode and not r.stdout and message.encode() in r.stderr, (r.returncode, r.stdout, r.stderr)


with tempfile.TemporaryDirectory(prefix="letter modules ") as temp:
    d = Path(temp)
    geometry = write(d, "Geometry", '''Dear Geometry,
From Math, import Max.
Define Helper(a: Int): Int, Return Max(a, 0). End.
Define Area(w: Int, h: Int): Int, Return Helper(w)*h. End.
Sincerely, Developer.
''')
    write(d, "Pricing", '''Dear Pricing,
From Geometry, import Area.
Define Helper(a: Int): Int, Return a+1. End.
Define Cost(a: Int): Int, Return Area(a, Helper(a)). End.
Sincerely, Developer.
''')
    main = write(d, "main", '''Dear Main,
From Geometry, import Area.
From Pricing, import Cost.
Define Helper(a: Int): Int, Return a-1. End.
Say Area(5,8). Say Cost(5). Say Helper(5).
Say "From Fake, import Hidden.".
Sincerely, User.
''')
    for stage in range(4):
        expect(main, b"40\n30\n4\nFrom Fake, import Hidden.\n", stage)
        r = run(geometry, stage, action="check")
        assert r.returncode == 0, r.stderr
    error(geometry, "cartas de biblioteca", action="run")
    bad = write(d, "bad", "Dear Main, From Geometry, import Hidden. Sincerely, Test.")
    error(bad, "não define Hidden")
    bad = write(d, "bad", "Dear Main, From Geometry, import Area. Say Helper(1). Sincerely, Test.")
    error(bad, "função não visível: Helper")
    bad = write(d, "bad", "Dear Main, From Geometry, import Area. Say Max(1,2). Sincerely, Test.")
    error(bad, "função não visível: Max")
    bad = write(d, "bad", "Dear Main, From Geometry, import Area. From Geometry, import Area. Sincerely, Test.")
    error(bad, "duplicado")
    write(d, "A", "Dear A, From B, import G. Define F(): Int, Return G(). End. Sincerely, Test.")
    write(d, "B", "Dear B, From A, import F. Define G(): Int, Return F(). End. Sincerely, Test.")
    bad = write(d, "bad", "Dear Main, From A, import F. Sincerely, Test.")
    error(bad, "dependência circular")
    write(d, "Mismatch", "Dear Wrong, Define F(): Int, End. Sincerely, Test.")
    bad = write(d, "bad", "Dear Main, From Mismatch, import F. Sincerely, Test.")
    error(bad, "esperado Dear Mismatch")
    write(d, "Invalid", 'Dear Invalid,\nDefine F(): Int, Let x: Int="oops". Return x. End.\nSincerely, Test.')
    bad = write(d, "bad", "Dear Main, From Invalid, import F. Say F(). Sincerely, Test.")
    r = run(bad, action="check")
    assert r.returncode and b"Invalid.ltr:2:" in r.stderr, r.stderr
    write(d, "NoBody", "Dear NoBody, Say 7. Sincerely, Test.")
    bad = write(d, "bad", "Dear Main, From NoBody, import F. Sincerely, Test.")
    error(bad, "biblioteca contém apenas")
    bad = write(d, "bad", "Dear Main, From Unregistered, import F. Sincerely, Test.")
    error(bad, "carta não encontrada")
    remote = b"Dear Remote, Define Value(): Int, Return 99. End. Sincerely, Test.\n"
    pin = {"version": "1.0.0", "url": "https://example.invalid/Remote.ltr", "sha256": hashlib.sha256(remote).hexdigest()}
    (d / "letter.json").write_text(json.dumps({"dependencies": {"Remote": pin}}))
    external = write(d, "remote-main", "Dear Main, From Remote, import Value. Say Value(). Sincerely, Test.")
    error(external, "modo offline")
    with patch.object(modules, "download", return_value=remote) as fetch, patch.dict(os.environ, {"LATTER_OFFLINE": "0"}):
        expanded = d / "combined.ltr"
        mapping = d / "map.json"
        modules.expand("run", external, expanded, mapping, ROOT)
        assert fetch.call_count == 1 and fetch.call_args.args == (pin["url"],)
        assert expanded.is_file() and mapping.is_file()
    for stage in range(4):
        expect(external, b"99\n", stage)
    cache = d / ".letter" / "cache" / pin["sha256"] / "Remote.ltr"
    cache.write_bytes(b"tampered")
    error(external, "SHA-256 do cache")
    cache.unlink()
    with patch.object(modules, "download", return_value=b"tampered"), patch.dict(os.environ, {"LATTER_OFFLINE": "0"}):
        try:
            modules.pinned_source(d, "Remote", pin)
        except modules.ModuleError:
            assert not cache.exists()
        else:
            raise AssertionError("accepted unverified dependency")
    with patch.object(modules, "download") as fetch:
        try:
            modules.pinned_source(d, "Remote", {**pin, "url": "http://example.invalid/Remote.ltr"})
        except modules.ModuleError:
            assert not fetch.called
        else:
            raise AssertionError("accepted insecure URL")
print("Module tests passed: local, transitive, scopes, cycles, diagnostics, pinned fetch simulation and offline cache.")
