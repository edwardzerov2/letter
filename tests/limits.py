"""Check the shared source, function-table and parameter-table boundaries."""
from pathlib import Path
import os
import subprocess
import tempfile


def letter(body):
    return ("Dear Main,\n" + body + "\nSincerely, Limits.\n").encode()


def run(stage, action, source, path):
    path.write_bytes(source)
    return subprocess.run(
        ["./mailman", action, str(path)],
        env={**os.environ, "LATTER_STAGE": str(stage)},
        capture_output=True,
        timeout=15,
    )


def check(source, path, expected=None, error=None):
    for stage in (0, 1, 2, 3):
        result = run(stage, "run" if error is None else "check", source, path)
        if error is None:
            assert result.returncode == 0 and result.stdout == expected, (
                stage, result.returncode, result.stdout[:200], result.stderr[:500]
            )
        else:
            expected_status = 1 if stage == 0 and error == 2 else error
            assert result.returncode == expected_status and not result.stdout, (
                stage, result.returncode, result.stdout[:200], result.stderr[:500]
            )


def many_parameters(count):
    # Reference bits cross each 64-bit mask boundary, including the sign bit.
    refs = {0, 63, 64, 127, 128, 191, 192, 255}
    declarations = ", ".join(
        f"a{i}: Int" + ("[]" if i in refs else "") for i in range(count)
    )
    terms = " + ".join(f"a{i}[0]" if i in refs else f"a{i}" for i in range(count))
    args = ", ".join("data" if i in refs else "1" for i in range(count))
    return letter(
        f"Define Sum({declarations}): Int, Return {terms}. End.\n"
        f"Let data: Int[1]. data[0] = 2. Say Sum({args})."
    )


def many_functions(count):
    return letter(
        'From Math, import Min.\n' +
        ''.join(f'Define F{i}(): Int, Return {i}. End.\n' for i in range(count-1)) +
        f'Say Min(F{count-2}(), 999).'
    )


with tempfile.TemporaryDirectory() as d:
    path = Path(d) / "boundary.ltr"
    check(many_parameters(256), path, expected=b"264\n")
    check(many_parameters(257), path, error=1)
    # A scalar at a reference slot and an array at a scalar slot must fail.
    check(many_parameters(256).replace(b"Say Sum(data, ", b"Say Sum(1, ", 1), path, error=1)
    check(many_parameters(256).replace(b"Say Sum(data, 1", b"Say Sum(data, data", 1), path, error=1)
    check(many_functions(256), path, expected=b"254\n")
    check(many_functions(257), path, error=1)

    short = letter('Say "A\u00e9\u00ff.".') + b"#"
    # Both maximum valid source length and first disallowed byte.
    exact = short + b"x" * (65536-len(short))
    check(exact, path, expected="A\u00e9\u00ff.\n".encode())
    check(exact + b"x", path, error=2)
    late = b"Dear Main, #"
    tail = b"\nSay 42. Sincerely, Limits."
    check(late + b"x" * (65536-len(late)-len(tail)) + tail, path, expected=b"42\n")

    # Real 0xFF is not EOF, and a truncated input near a packed-word boundary
    # must produce a syntax error instead of reading beyond input.
    check(letter("Say 9.") + b"\xff", path, error=1)
    check(b'Dear Main, Say "\xff". Sincerely, Limits.', path, expected=b"\xff\n")
    for size in range(8, 17):
        check(b" " * size + b"Dear Main, Say 0x", path, error=1)

print("Shared limits verified: 65,536 bytes, 256 functions and 256 parameters across all four generations.")
