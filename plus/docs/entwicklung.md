# rtk-plus – Entwicklung

## Bauen und testen

```sh
cargo build --release --no-default-features
cargo test --no-default-features -p rtk --no-fail-fast
cargo clippy --no-default-features --all-targets
cargo fmt
```

- Tests immer mit `--no-fail-fast`. Ohne bricht cargo beim ersten fehlschlagenden Test-Binary ab.
- Tests nicht parallel zu einem Build starten. Der Watch-Test in `ng_build` läuft sonst in ein
  Timeout, obwohl er allein grün ist.
- Upstream behandelt toten Code als Fehler. Wer einen Filter ersetzt, löscht die verwaisten
  Varianten und Hilfsfunktionen mit.

## Vergleiche

```sh
python3 -I plus/compare/compare.py REF_BIN "$PWD/target/release/rtk"
python3 -I plus/compare/routes.py  REF_BIN "$PWD/target/release/rtk" [--only FAMILIE] [--dump DIR]
```

- `REF_BIN` ist eine upstream-Binary (z. B. aus `git worktree add /tmp/up v1.3.0`, gebaut mit
  `--no-default-features`). Beide Pfade absolut angeben.
- `compare.py` prüft den Informationserhalt, `routes.py` die Routen mit den Fällen aus
  `route_cases.py`. Fixtures entstehen unter `/tmp/rtk-plus-routes/<fall>`.
- Ein Fall ist verloren (LOST), sobald ein Prüfmarker fehlt oder der Exit-Code abweicht.
  Testläufe haben `summary=True`: Dort reicht „kept“, die Ausgabe muss nicht verlustfrei sein.
- Auf dem Entwicklungsrechner fehlen yarn und poetry; diese Familien haben nur Fixture-Tests.
- Die alten Evidence-Skripte in `plus/legacy/scripts/` nicht unverändert starten, sie schreiben
  nach `~/.codex/skills/.issues/`.
- Alter Stand für Vergleiche: `v1.0.1` plus `plus/legacy/patches/`.

## Neuer oder geänderter Filter

1. Prüfmarker mit Begründung in `route_cases.py` bzw. `compare.py` festlegen und committen,
   bevor gemessen wird ([`regeln.md`](regeln.md), Filterregel).
2. Upstream messen. Erreicht es die Sollausgabe, bleibt upstream.
3. Sonst Filter in `src/cmds/<familie>/` ergänzen oder bauen, Rust-Tests dazu.
4. Messen, Ergebnis in [`filter.md`](filter.md) eintragen.
5. Ein Commit pro Filter oder Familie, Präfix `plus(<name>)`.

## Commits und Veröffentlichung

- Commits nur mit der GitHub-noreply-Adresse, nie mit einer echten Mail. In jedem Klon einmal:
  `git config user.email "57985927+David3Ar@users.noreply.github.com"`.
- Keine lokalen Pfade oder Benutzernamen in Messprotokollen committen (`~` statt `/Users/…`).
- Öffentliches Repo: <https://github.com/David3Ar/rtk-plus>, Fork von `rtk-ai/rtk`,
  Default-Branch `plus`.

## Upstream-Update

```sh
git fetch upstream --tags
git rebase vX.Y.Z            # Branch plus; Konflikt in README.md → rtk-plus-Version behalten
cargo test --no-default-features -p rtk --no-fail-fast
python3 -I plus/compare/compare.py … && python3 -I plus/compare/routes.py …
```

Beim Rebase gilt: Unsere Lösung bleibt nur, wenn sie besser oder breiter ist als upstreams;
sonst wird upstreams übernommen (Filterregel, Punkt 3).
