# RTK 1.3.0 Blocklist-Validierung

Datum: 2026-12-15 | RTK: 1.3.0 | Methode: Synthetic Fixtures, temporäres Verzeichnis, kein Netzwerk

## Ergebnistabelle

| Befehl | Verdict | Verloren |
|---|---|---|
| `git status` | **ok** | — |
| `git log` _(ohne Format-Flag)_ | **lossy** | Subject gekürzt, Body/Trailer gelöscht, Hash 40→7, E-Mail, exakter Zeitstempel |
| `git log --oneline -n 20` | **ok** | — |
| `git log -p` / `--stat` / `--format=` | **ok** | — |
| `git diff` _(ohne --stat)_ | **lossy** | `diff --git`-Header, `index`-Zeile, `--- a/` / `+++ b/`, `new file mode` |
| `git diff --stat` | **ok** | — |
| `git show` _(ohne Format-Flag)_ | **lossy** | Commit-Body komplett, Patch-Header (wie git diff), Hash, E-Mail |
| `git show --stat` | **ok** | — |
| `git branch` | **ok** | — |
| `grep -rn` | **ok** | — |
| `find <dir> -name` | **lossy** | Absoluter Pfadpräfix gestrichen → nur relativer Pfad |
| `tree` | skipped | Nicht installiert |
| `jq . <file>` | **ok** | — |
| `diff -u a b` | **ok** | _(War in 1.0.1 lossy; in 1.3.0 identisch mit nativ — Reparatur bestätigt)_ |
| `rg -n` | **ok** | — |
| `rg -C N` | **ok** | — |
| `rg --json` | **ok** | — |
| `rg -c` | **ok** | — |
| `docker ps` | **lossy** | COMMAND-Spalte, CREATED-Zeit, Port-Host-Binding (`127.0.0.1:`) |
| `cat`, `head`, `env`, `curl` | **native** | Nicht umgeschrieben |

Zähler: **lossy: 5 · ok: 10 · native: 4 · skipped: 1**

---

## Vorgeschlagene Blocklist

```
git log                   # ohne --oneline / -p / --stat / --format= / --pretty=
                          # Verloren: langer Subject abgeschnitten ("..."), Body/Trailer
                          # (Co-authored-by, Signed-off-by) gelöscht, 40→7-char Hash,
                          # Autor-E-Mail entfernt, exakter Timestamp → "12 months ago"

git diff                  # ohne --stat / --name-only / --name-status
git diff <rev>..<rev>     # (gleicher Filter)
                          # Verloren: diff-Header (diff --git, index, --- a/, +++ b/,
                          # new/deleted file mode) → Patch nicht mehr maschinenlesbar

git show                  # ohne --stat / --format= / --pretty=
                          # Verloren: Commit-Body komplett gelöscht + alle Patch-Header
                          # wie git diff; Hash 40→7, E-Mail entfernt

find <dir> ...            # alle find-Formen
                          # Verloren: absoluter Pfadpräfix → nur relativer Pfad;
                          # Ausgabe nicht direkt als Argument für andere Befehle nutzbar

docker ps                 # alle docker-ps-Formen (auch mit Flags)
                          # Verloren: COMMAND-Spalte, CREATED-Zeit,
                          # Port-Host-Binding-Adresse (127.0.0.1: → [Port] gekürzt)
```

---

## Hinweise zu ok-Befehlen

- `diff -u`: war in RTK 1.0.1 lossy (Kontext/Header fehlten); in 1.3.0 bytegleich mit nativ — Reparatur bestätigt.
- `git log --oneline` und format-explizite Formen (`-p`, `--stat`, `--format=`) liefern native Ausgabe.
- `git diff --stat` und `git show --stat` identisch mit nativ.
- `rg` in allen getesteten Formen (`-n`, `-C`, `--json`, `-c`) bytegleich.
- `grep -rn`, `jq`, `git status`, `git branch`: alle identisch.

---

## Nicht getestet / Einschränkungen

| Punkt | Grund |
|---|---|
| `tree` | Nicht installiert; Rewrite-Probe zeigt `rtk tree` (offen) |
| `docker ps -a`, `--filter` | Nur `docker ps` ohne Flags; COMMAND/CREATED-Verlust gilt mutmaßlich für alle Varianten |
| `git status` mit Tracking-Branch | Kein Upstream im Fixture; `"Your branch is ahead…"` ungeprüft |
| `find` mit `-type f`, `-exec`, `-print0` | Nur `-name` getestet; Pfad-Stripping gilt mutmaßlich für alle Formen |
