# rtk-plus

Lokal reparierte RTK-Variante mit selektivem Hook. Ziel: Informationserhalt vor Token-Ersparnis.

## Wie es läuft

```
Codex Bash-Aufruf
  └─ PreToolUse-Hook: python3 scripts/hook.py
       ├─ git, rg, Compiler, cmake, Build-Tools, Java, Vite, JS, Pakete, Python
       │    → umgeschrieben zu: python3 scripts/exact_routes.py <cmd>
       │      (Python führt aus und kompaktiert; Binary nicht beteiligt)
       ├─ pytest, cargo test, eslint, wc
       │    → `rtk hook codex` (gepatchte Binary entscheidet die Umschreibung)
       ├─ node --test
       │    → `rtk test node --test …`
       └─ alles andere, Pipes, Redirects, $-Ausdrücke, Maschinenformate
            → unverändert (nativ)
```

## Layout

| Pfad | Inhalt |
|---|---|
| `patches/` | Patch auf Upstream rtk v1.0.1 (`4ef8730`): pytest/cargo/eslint/wc/ls/runner |
| `scripts/build-local.sh` | klont v1.0.1, wendet Patch an, testet, baut Release |
| `build/build.json` | Upstream-Revision, Patch- und Binary-Hash der installierten Build |
| `dist/rtk` | Kopie der installierten Binary (gitignored, aus build-local.sh reproduzierbar) |
| `scripts/hook.py` | Hook-Einstieg |
| `scripts/*_routes.py` | Routen-/Filterlogik pro Tool-Familie |
| `scripts/*_checks.py`, `test_*.py`, `check.py` | Differenzial-Checks und Unit-Tests |
| `scripts/measure_tokens.py` | Token-Messung (o200k_base) |
| `skill/` | SKILL.md + Filterverträge und Beispiele |
| `config/` | rtk `config.toml` und Codex-Hook-Eintrag |
| `docs/history/` | Entstehungsnotizen (Okt/Nov 2026) |
| `docs/evidence/` | Mess- und Audit-Artefakte |

## Live-Pfade (Stand der Übernahme)

Noch nicht umgestellt — das System nutzt weiterhin:

- Binary: `~/.local/share/rtk-codex/rtk` (in `scripts/hook.py` als `BINARY` fest verdrahtet)
- Hook/Skill: `~/.codex/skills/rtk/` (Kopie in `~/.claude/skills/rtk/`)
- Hook-Eintrag: `~/.codex/hooks.json`
- Config: `~/Library/Application Support/rtk/config.toml`
