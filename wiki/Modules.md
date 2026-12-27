# External letters and dependencies

**English** | [Português](pt/Modules.md) | [Español](es/Modules.md)

A library letter begins with its module name and contains imports and function definitions, but no executable top-level statements.

```ltr
Dear Geometry,
    Define Area(w: Int, h: Int): Int,
        Return w * h.
    End.
Sincerely, Developer.
```

Save it as `Geometry.ltr` beside the entry letter:

```ltr
Dear Main,
    From Geometry, import Area.
    Say Area(5, 8).
Sincerely, Developer.
```

Run `./mailman run examples/modules/main.ltr` for a complete example. Check library letters with `mailman check`. Imports must precede definitions, import one explicit function at a time, and are case-sensitive. Imported names and local functions cannot collide. Helpers in different modules may have the same name; their symbols are isolated. Imports are not re-exported. Cyclic dependencies and forward calls are rejected.

## Registered dependencies

Mailman searches the entry letter's directory first, then `std/modules/` in the toolchain. For unavailable modules it consults `letter.json` beside the entry letter. Example schema (replace the placeholder URL and checksum with real values):

```json
{
  "dependencies": {
    "Geometry": {
      "version": "1.0.0",
      "url": "https://example.invalid/Geometry.ltr",
      "sha256": "0000000000000000000000000000000000000000000000000000000000000000"
    }
  }
}
```

The URL must be direct HTTPS; redirects are rejected. The exact version and SHA-256 are required. Mailman verifies the hash before caching a downloaded letter in `.letter/cache/`; cached files are rechecked before use. Set `LATTER_OFFLINE=1` to forbid downloads. Unregistered dependencies are never searched for online. Only the entry project's manifest is used, including for transitive dependencies.

## Current implementation

External letters require Python 3 for the Mailman resolver. It resolves a dependency graph and produces a single temporary, namespaced letter for the existing native compiler. All four generations work; standalone Assembly bootstrap still requires no Python. The combined source is limited to 64 KiB with 256 functions. This is not separate compilation, a remote package registry, or a complete Postman package manager. The Kernel target retains its separate Letter OS workflow. The Zed grammar may need an update for external module syntax.

[Reference index](Home.md)
