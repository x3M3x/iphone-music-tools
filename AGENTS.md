# Development notes

One app: `iphone_music.py` (window, import and export). `prepare_files.py` checks and converts dropped files, `ordered_transfer.py` is the import coordinator with its journal, `direct_adapter.py` talks to the phone, `rebuild_music.py` exports.

Export is read-only on the phone. Import writes to the selected phone and must preserve existing music, source audio bytes, artwork, dates and existing playlist members. An interrupted run is reconciled against the live phone catalog before anything is resent. Keep the per-batch journal and full read-back verification of new uploads, and keep the AirTraffic reader active during audio transfer so phone pings are answered.

Run `python -m unittest discover -p "test_*.py"` (FFmpeg on PATH), and `build.ps1` to build and self-test the EXE. Passing tests do not prove compatibility with a particular phone. Never commit phone identifiers, pairing data, music, journals, reports or library databases.
