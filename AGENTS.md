# evolutionFixes

Linda add-on (Linux NVDA). Source of truth: Forgejo serrebi/evolutionFixes; GitHub is a backup sync.

- `addon/` is the add-on as shipped: `manifest.ini`, `globalPlugins/evolutionFixes/`.
- `rows.py` holds the row wording and must not import NVDA modules; `tests/` loads it by path.
- `__init__.py` monkeypatches Linda internals (`linuxPlatform.atspi.handler._focusCandidate`,
  `NVDAObjects.AtSpi._gtkRowTableColumns`, `linuxPlatform.atspi.client.Client.cellPosition`). Every
  patch only changes behaviour for Evolution's ETable list; check them against Linda main when Linda
  changes those functions.
- Evolution's list is detected by: role table or tree table, process `evolution`, manages-descendants,
  no `toolkit` attribute, Table interface.
- Tests: `python3 -m unittest discover -s tests`.
- Release: `.github/workflows/release.yml`, dispatch only, GitHub runner builds, publishes to Forgejo.
  Version comes from `addon/manifest.ini`; notes from the matching `CHANGELOG.md` section.
