# rtk-plus – Fahrplan (temporär)

Nur offene Arbeit. Alles Dauerhafte steht in [`regeln.md`](regeln.md), [`filter.md`](filter.md)
und [`entwicklung.md`](entwicklung.md). Wenn alle Punkte erledigt sind, wird diese Datei gelöscht;
vorher prüfen, dass nichts Dauerhaftes nur hier steht, und den Verweis im README entfernen.

## 1. Bereitstellung

- Public Fork `David3Ar/rtk-plus` von `rtk-ai/rtk`, Default-Branch `plus`.

## 2. Nachprüfung nach der Filterregel

Alles, was vor dem 2026-12-17 gebaut oder übernommen wurde, ist noch nach der alten
Entscheidungsregel bewertet: Upstream blieb, wenn es alle Marker und den Exit-Code behielt und
nicht größer war als unsere verlustfreie Route; die Marker wurden teils erst nach der Messung
gesetzt. Betroffen sind alle Fälle in `route_cases.py` und `compare.py` und die
Upstream-Entscheidungen in `filter.md`.

1. Markerentwurf liegt in `plus/compare/marker-review.md` (uncommittet, 66 Fälle, 11 offene
   Fragen). Mit dem User durchgehen, dann in `route_cases.py`/`compare.py` committen.
2. Ein Subagent misst alle Familien neu (Marker, Stil, Bytes).
3. Abweichungen beheben. Bekannt:
   - `go test`: upstream ersetzt `--- FAIL:` durch `[FAIL]`. Ziel sind `--- FAIL:`-Zeilen mit
     Ortszeilen und die Summe `FAIL pkg`/`ok pkg`.
   - `docker ps`: `[docker] 3 containers:` und die Klammern um Image und Ports druckt docker nie.
   - Kommentar über `FIND_FILES` in `route_cases.py` beschreibt die docker-Marker veraltet.
4. `filter.md` mit den neuen Messungen aktualisieren, `plus/compare/results/*.json` neu erzeugen.
5. `filter-contracts.md` und `filter-examples.md` stammen aus der Codex-Phase (alte Pfade,
   Python-Hook). Was davon noch gilt, nach `filter.md` übernehmen, den Rest nach `history/`.

## 3. Installation und Aufräumen

Neu messen und installieren. Erst danach den Hook umstellen und die alten Pfade aufräumen,
jeweils nur nach Rücksprache:
- `~/.local/share/rtk-codex`
- `~/.codex/skills/rtk`
- `~/.claude/skills/rtk`
- der Eintrag in `~/.codex/hooks.json`
