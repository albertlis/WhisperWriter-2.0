# CONVENTIONS

Measured 2026-12-02: 27 .py files, 27/27 snake_case; classes PascalCase, functions snake_case.

## Layout
- `src/` — app modules, flat, one module per concern (`transcription.py`, `llm_processor.py`). Run from `src/`, imports are top-level (`import utils`, `from ui.x import Y`).
- `src/ui/` — Qt windows/widgets/workers, plus pure helpers used ONLY by one window (`review_audio.py` next to `review_window.py`).
- `src/config_schema.yaml` — every config key + default; `src/config.yaml` user overrides (not committed).
- `training/` — separate subproject, own venv; never imported by `src/`.
- `tests/` — pytest for `src/`; `conftest.py` puts `src` on `sys.path`. Flat, no subdirs.
- `docs/` — user docs; `docs/superpowers/{specs,plans}/` — `YYYY-MM-DD-<topic>[-design].md`.
- `assets/` — icons, sounds. `run.py` — launcher only.

## Naming
- Files/modules: `snake_case.py`, noun of the concern — `media_controller.py`.
- Qt windows: `<thing>_window.py` / `<Thing>Window`; widgets `<thing>_widget.py`; QThreads `<thing>_worker.py` or `<thing>_thread.py`.
- Classes: PascalCase noun — `KeyringManager`.
- Functions: snake_case verb — `build_wav`, `next_speed`. Qt slots `on_<event>`.
- Booleans: `is_`/`has_`/`use_` — `is_running`, `use_llm`.
- Constants: UPPER_SNAKE — `APP_NAME`.
- Config keys: snake_case under section — `recording_options.activation_key`.
- Tests: `tests/test_<module>.py`, `test_<function>_<case>`.
- Keyring service: `<provider>[_transcription|_llm]`.

## Vocabulary
- transcription — speech -> text — no "recognition", "stt" in names
- cleanup — LLM rewrite of transcript — no "polish", "fix"
- instruction — LLM executes dictated command — no "command mode"
- review — user check of text before typing — no "preview", "confirm"
- speed — playback rate multiplier (float) — no "rate", "tempo"
- chord — hotkey combination — no "shortcut", "combo"
- llm — allowed abbreviation; vad, wer, ct2, lora — allowed.

## Banned names
`utils2`, `helper(s)`, `misc`, `common`, `new_*`, `old_*`, `tmp_*`, `final*`, `*_v2`, bare `data`/`info`/`manager`/`handler`/`process`. (`utils.py` = legacy, holds `ConfigManager`; do not grow it.)

## Where new code goes
- New provider (LLM/ASR) -> existing `llm_processor.py` / `transcription.py`, not new file.
- New window/dialog -> `src/ui/<thing>_window.py`.
- Pure logic for one window -> `src/ui/<window>_<concern>.py`; used by 2+ modules -> `src/<concern>.py`.
- New config key -> `config_schema.yaml` + `docs/configuration.md`.
- Test -> `tests/test_<module>.py`.
- Training script -> `training/`, never `src/`.
