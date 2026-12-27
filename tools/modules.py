#!/usr/bin/env python3
"""Resolve local and pinned Letter dependencies before native compilation."""
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile

LIMIT = 65536
PREFIX = b"__letter_mod_"
IDENT = re.compile(rb"[A-Za-z_][A-Za-z_0-9]*\Z")
LEX = re.compile(rb'#[^\n]*|[ \t\r\n]+|"[^"\x00-\x1f]*"|\'[ -~]\'|[A-Za-z_][A-Za-z_0-9]*|.', re.S)
KEYWORDS = set(b"Dear Sincerely From import Define Let Keep Int String If Otherwise While End Return Say Put Break Continue Not And Or".split())
BUILTINS = {b"Ask", b"Len"}
MATH = {b"Sqrt", b"Min", b"Max"}


class ModuleError(Exception):
    def __init__(self, message, located=False):
        super().__init__(message)
        self.located = located


def read_source(path):
    with path.open("rb") as stream:
        data = stream.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise ModuleError(f"{path}: carta excede 64 KiB")
    return data


@dataclass(frozen=True)
class Token:
    value: bytes
    start: int
    end: int


def tokens(data):
    return [
        Token(m[0], m.start(), m.end())
        for m in LEX.finditer(data)
        if m[0][:1] not in (b"#", b" ", b"\t", b"\r", b"\n")
    ]


def ident(token):
    return bool(IDENT.fullmatch(token)) and token not in KEYWORDS


def safe_text(value):
    return "".join(c if c >= " " and c != "\x7f" else "?" for c in str(value))


def location(data, pos):
    return data.count(b"\n", 0, pos) + 1, pos - data.rfind(b"\n", 0, pos)


@dataclass
class Unit:
    name: bytes
    path: Path
    data: bytes
    ts: list
    imports: list
    first_body: int
    functions: list
    remainder: int

    def fail(self, index, message):
        pos = self.ts[index].start if index < len(self.ts) else len(self.data)
        row, col = location(self.data, pos)
        raise ModuleError(f"{row}:{col}: {message} ({safe_text(self.path)})", located=True)


def parse_header(path, data, ts):
    if len(ts) < 3 or ts[0].value != b"Dear" or not ident(ts[1].value) or ts[2].value != b",":
        return None
    unit = Unit(ts[1].value, path, data, ts, [], 3, [], 3)
    i = 3
    while i < len(ts) and ts[i].value == b"From":
        v = [tok.value for tok in ts[i:i+6]]
        if len(v) != 6 or not ident(v[1]) or v[2:4] != [b",", b"import"] or not ident(v[4]) or v[5] != b".":
            unit.fail(i, "importação inválida; use From Module, import Function.")
        unit.imports.append((v[1], v[4], i))
        i += 6
    unit.first_body = i
    return unit


def parse_body(unit, library):
    ts = unit.ts
    for i, tok in enumerate(ts):
        if tok.value.startswith(PREFIX) and IDENT.fullmatch(tok.value):
            unit.fail(i, "prefixo reservado ao compilador de módulos")
    i = unit.first_body
    seen = set()
    while i < len(ts) and ts[i].value == b"Define":
        first = i
        if i+1 >= len(ts) or not ident(ts[i+1].value):
            unit.fail(i, "nome de função inválido")
        name = ts[i+1].value
        if name in seen or name in BUILTINS:
            unit.fail(i+1, "função duplicada ou reservada")
        seen.add(name)
        i += 2
        depth = 0
        while i < len(ts):
            val = ts[i].value
            if val in (b"If", b"While"):
                depth += 1
            elif val == b"End":
                if depth == 0:
                    if i+1 >= len(ts) or ts[i+1].value != b".":
                        unit.fail(i, "esperado 'End.'")
                    i += 2
                    unit.functions.append((name, first, i))
                    break
                depth -= 1
            elif val in (b"Define", b"Sincerely"):
                unit.fail(i, "função não encerrada")
            i += 1
        else:
            unit.fail(i, "função não encerrada")
    unit.remainder = i
    if library:
        rest = [t.value for t in ts[i:]]
        if len(rest) != 4 or rest[:2] != [b"Sincerely", b","] or not IDENT.fullmatch(rest[2]) or rest[3] != b".":
            unit.fail(i, "uma carta de biblioteca contém apenas importações, funções e assinatura")
    return unit


def symbol(module, name):
    return PREFIX + str(len(module)).encode() + b"_" + module + b"_" + name


def validate_pin(name, pin):
    from urllib.parse import urlsplit
    if not isinstance(pin, dict) or set(pin) != {"version", "url", "sha256"}:
        raise ModuleError(f"{name}: dependência deve declarar version, url e sha256")
    version, url, digest = pin["version"], pin["url"], pin["sha256"]
    if not isinstance(version, str) or not re.fullmatch(r"\d+\.\d+\.\d+(?:[-+][A-Za-z0-9.-]+)?", version):
        raise ModuleError(f"{name}: versão exata esperada (ex.: 1.0.0)")
    if not isinstance(url, str):
        raise ModuleError(f"{name}: URL inválida")
    try:
        parsed = urlsplit(url)
        valid = parsed.scheme == "https" and parsed.hostname and not parsed.username and not parsed.password and not parsed.fragment
    except ValueError:
        valid = False
    if not valid:
        raise ModuleError(f"{name}: URL HTTPS direta obrigatória")
    if not isinstance(digest, str) or not re.fullmatch(r"[a-fA-F0-9]{64}", digest):
        raise ModuleError(f"{name}: SHA-256 inválido")
    return version, url, digest.lower()


def download(url):
    from urllib.request import build_opener, HTTPRedirectHandler, Request
    class NoRedirect(HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            return None
    opener = build_opener(NoRedirect())
    with opener.open(Request(url, headers={"User-Agent": "Letter-Mailman/experimental"}), timeout=15) as response:
        return response.read(LIMIT + 1)


def pinned_source(project, name, pin):
    version, url, digest = validate_pin(name, pin)
    cache = project / ".letter" / "cache" / digest / (name + ".ltr")
    for path in (project / ".letter", project / ".letter" / "cache", cache.parent, cache):
        if path.is_symlink():
            raise ModuleError(f"{name}: caminho de cache não pode ser link simbólico")
    if cache.exists():
        data = read_source(cache)
        if hashlib.sha256(data).hexdigest() != digest:
            raise ModuleError(f"{name}: SHA-256 do cache incorreto")
        return cache, data
    if os.environ.get("LATTER_OFFLINE") == "1":
        raise ModuleError(f"{name}: dependência {version} ausente (modo offline)")
    print(f"mailman: buscando {name} {version}...", file=sys.stderr)
    try:
        data = download(url)
    except (OSError, ValueError) as exc:
        raise ModuleError(f"{name}: falha ao baixar carta: {safe_text(exc)}") from exc
    if len(data) > LIMIT or hashlib.sha256(data).hexdigest() != digest:
        raise ModuleError(f"{name}: tamanho ou SHA-256 da carta não corresponde ao manifesto")
    cache.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=cache.parent, delete=False) as stream:
        temp = Path(stream.name)
        stream.write(data)
    try:
        os.replace(temp, cache)
    finally:
        temp.unlink(missing_ok=True)
    return cache, data


class Resolver:
    def __init__(self, project, tool_root):
        self.project = project
        self.tool_root = tool_root
        self.units = {}
        self.order = []
        self.active = []
        self.math = set()
        self.manifest = None

    def source(self, name):
        label = name.decode("ascii")
        for path in (self.project / (label + ".ltr"), self.tool_root / "std" / "modules" / (label + ".ltr")):
            if path.is_file():
                return path, read_source(path)
        if self.manifest is None:
            path = self.project / "letter.json"
            self.manifest = {}
            if path.is_file():
                data = read_source(path)
                try:
                    manifest = json.loads(data)
                    self.manifest = manifest["dependencies"]
                    if not isinstance(self.manifest, dict):
                        raise ValueError("dependencies deve ser um objeto")
                except (ValueError, KeyError, TypeError) as exc:
                    raise ModuleError(f"{path}: manifesto inválido: {safe_text(exc)}") from exc
        if label not in self.manifest:
            raise ModuleError(f"{label}: carta não encontrada; adicione {label}.ltr ou registre a dependência em letter.json")
        return pinned_source(self.project, label, self.manifest[label])

    def load(self, name):
        if name in self.active:
            cycle = b" -> ".join(self.active + [name]).decode("ascii")
            raise ModuleError(f"dependência circular: {cycle}")
        if name in self.units:
            return self.units[name]
        if name in {b"Main", b"Kernel", b"Math"}:
            raise ModuleError(f"{name.decode()}: nome de biblioteca reservado")
        if len(self.active) >= 64 or len(self.units) >= 256:
            raise ModuleError("limite de dependências excedido")
        path, data = self.source(name)
        unit = parse_header(path, data, tokens(data))
        if unit is None or unit.name != name:
            raise ModuleError(f"{path}: esperado Dear {name.decode()},")
        parse_body(unit, True)
        self.active.append(name)
        self.resolve(unit)
        self.active.pop()
        self.units[name] = unit
        self.order.append(unit)
        return unit

    def resolve(self, unit):
        visible = {}
        local = {name for name, _, _ in unit.functions}
        for module, name, index in unit.imports:
            if name in visible or name in local or name in BUILTINS:
                unit.fail(index, f"nome de função duplicado: {name.decode()}")
            if module == b"Math":
                if name not in MATH:
                    unit.fail(index, f"função desconhecida em Math: {name.decode()}")
                self.math.add(name)
                visible[name] = name
            else:
                try:
                    other = self.load(module)
                except ModuleError as exc:
                    if exc.located:
                        raise
                    unit.fail(index, str(exc))
                if name not in {n for n, _, _ in other.functions}:
                    unit.fail(index, f"{module.decode()} não define {name.decode()}")
                visible[name] = symbol(module, name)
        unit.visible = visible


class Builder:
    def __init__(self):
        self.data = bytearray()
        self.map = []

    def add(self, data, unit=None, pos=0, original_len=None):
        if not data:
            return
        start = len(self.data)
        self.data.extend(data)
        if unit:
            self.map.append([start, len(self.data), str(unit.path), pos,
                             len(data) if original_len is None else original_len])

    def raw(self, unit, start, end):
        self.add(unit.data[start:end], unit, start)

    def rewrite(self, unit, first, end, scope, definition=False):
        ts = unit.ts
        cursor = ts[first].start if first < end else len(unit.data)
        for i in range(first, end):
            tok = ts[i]
            val = tok.value
            replacement = None
            if definition and i == first+1:
                replacement = scope[val]
            elif ident(val) and i+1 < end and ts[i+1].value == b"(":
                if val in scope:
                    replacement = scope[val]
                elif val not in BUILTINS:
                    unit.fail(i, f"função não visível: {val.decode()}")
            if replacement is not None:
                self.raw(unit, cursor, tok.start)
                self.add(replacement, unit, tok.start, tok.end-tok.start)
                cursor = tok.end
        if first < end:
            self.raw(unit, cursor, ts[end-1].end)
        self.add(b"\n")

    def definitions(self, unit):
        scope = dict(unit.visible)
        for name, first, end in unit.functions:
            scope[name] = symbol(unit.name, name)
            self.rewrite(unit, first, end, scope, definition=True)
        return scope


def expand(action, source, output, source_map, tool_root):
    with source.open("rb") as stream:
        data = stream.read(LIMIT + 1)
    if len(data) > LIMIT:
        return  # Preserve the native compiler's diagnostics and exit status.
    ts = tokens(data)
    try:
        main = parse_header(source, data, ts)
    except ModuleError:
        if len(ts) >= 2 and ts[1].value in {b"Main", b"Kernel"}:
            return  # Let the compiler report malformed legacy declarations.
        raise
    if main is None or main.name == b"Kernel":
        return
    library = main.name != b"Main"
    if not library and not any(module != b"Math" for module, _, _ in main.imports):
        return
    if library and (main.name == b"Math" or action != "check"):
        raise ModuleError("cartas de biblioteca são verificadas com check; use Dear Main, para executar")
    parse_body(main, library)
    resolver = Resolver(source.parent, tool_root)
    if library:
        resolver.active.append(main.name)
    resolver.resolve(main)
    builder = Builder()
    builder.add(b"Dear Main,\n")
    for name in sorted(resolver.math):
        builder.add(b"From Math, import " + name + b".\n")
    for unit in resolver.order:
        builder.definitions(unit)
    scope = builder.definitions(main)
    if library:
        builder.add(b"Sincerely, Library.\n")
    else:
        builder.rewrite(main, main.remainder, len(main.ts), scope)
        # Trailing comments/whitespace are irrelevant after the signature.
    if len(builder.data) > LIMIT:
        raise ModuleError("cartas combinadas excedem 64 KiB; reduza as dependências")
    output.write_bytes(builder.data)
    source_map.write_text(json.dumps(builder.map), encoding="utf-8")


def diagnose(expanded, source_map, errors):
    text = errors.read_bytes()
    match = re.match(rb"mailman:(\d+):(\d+):(.*)", text)
    if not match:
        sys.stderr.buffer.write(text)
        return
    row, col = map(int, match.groups()[:2])
    lines = expanded.read_bytes().splitlines(keepends=True)
    offset = sum(map(len, lines[:row-1])) + col-1
    spans = json.loads(source_map.read_text(encoding="utf-8"))
    for start, end, path, origin, size in spans:
        if start <= offset < end:
            data = read_source(Path(path))
            pos = origin + min(offset-start, max(0, size-1))
            original_row, original_col = location(data, pos)
            err = f"mailman:{original_row}:{original_col}:".encode() + match[3] + b"\n"
            sys.stderr.buffer.write(err)
            print(f"  --> {safe_text(path)}:{original_row}:{original_col}", file=sys.stderr)
            return
    sys.stderr.buffer.write(text)
    print("  --> carta combinada", file=sys.stderr)


if __name__ == "__main__":
    try:
        if sys.argv[1] == "diagnose":
            diagnose(*(Path(arg) for arg in sys.argv[2:]))
        else:
            expand(sys.argv[1], *(Path(arg).resolve() for arg in sys.argv[2:]))
    except (ModuleError, OSError) as exc:
        separator = "" if isinstance(exc, ModuleError) and exc.located else " "
        print(f"mailman:{separator}{safe_text(exc)}", file=sys.stderr)
        sys.exit(1)
