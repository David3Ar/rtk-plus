# rtk-plus – Fahrplan (temporär)

Nur offene Arbeit. Alles Dauerhafte steht in [`rules.md`](rules.md), [`filters.md`](filters.md)
und [`development.md`](development.md). Wenn alle Punkte erledigt sind, wird diese Datei gelöscht;
vorher prüfen, dass nichts Dauerhaftes nur hier steht, und den Verweis im README entfernen.

## 1. Nachprüfung nach der Filterregel

Alles, was vor dem 2026-12-17 gebaut oder übernommen wurde, ist noch nach der alten
Entscheidungsregel bewertet: Upstream blieb, wenn es alle Marker und den Exit-Code behielt und
nicht größer war als unsere verlustfreie Route; die Marker wurden teils erst nach der Messung
gesetzt. Betroffen sind alle Fälle in `route_cases.py` und `compare.py` und die
Upstream-Entscheidungen in `filters.md`.

1. Markerentwurf liegt in `plus/compare/marker-review.md` (uncommittet, 66 Fälle, 11 offene
   Fragen). Mit dem User durchgehen, dann in `route_cases.py`/`compare.py` committen.
2. Ein Subagent misst alle Familien neu (Marker, Stil, Bytes).
3. Abweichungen beheben. Bekannt:
   - `go test`: upstream ersetzt `--- FAIL:` durch `[FAIL]`. Ziel sind `--- FAIL:`-Zeilen mit
     Ortszeilen und die Summe `FAIL pkg`/`ok pkg`.
   - `docker ps`: `[docker] 3 containers:` und die Klammern um Image und Ports druckt docker nie.
   - Kommentar über `FIND_FILES` in `route_cases.py` beschreibt die docker-Marker veraltet.
   - vitest (User-Review README): Ausgabe zu ausführlich, z. B. doppelte Expected/Received-Diff
     zur AssertionError-Zeile und Code-Frame. Auf kürzeste Ausgabe mit allen Markern prüfen.
4. `filters.md` mit den neuen Messungen aktualisieren, `plus/compare/results/*.json` neu erzeugen.
5. `filter-contracts.md` und `filter-examples.md` stammen aus der Codex-Phase (alte Pfade,
   Python-Hook). Was davon noch gilt, nach `filters.md` übernehmen, den Rest nach `history/`.

## 2. Installation und Aufräumen

Skill-Sichtbarkeit in Codex noch empirisch prüfen (Claude Code ist geprüft: nicht im Kontext,
`/rtk-plus` lädt ihn). Codex 0.177: Liste mit Kontroll-Skill, `$rtk-plus`, Gegenprobe ohne
`agents/openai.yaml`; `codex exec … </dev/null` sonst wartet es auf stdin.


Neu messen und installieren. Erst danach den Hook umstellen und die alten Pfade aufräumen,
jeweils nur nach Rücksprache:
- `~/.local/share/rtk-codex`
- `~/.codex/skills/rtk`
- `~/.claude/skills/rtk`
- der Eintrag in `~/.codex/hooks.json`

## 3. Upstream-Beiträge

Ziel: Änderungen in rtk-ai/rtk einbringen und den Fork danach schließen. Nach der Nachprüfung
pro Filter oder Familie einen PR gegen upstream vorbereiten (Messung aus `filters.md` als Begründung,
upstream-Contribution-Regeln beachten), erst nach Rücksprache einreichen.
