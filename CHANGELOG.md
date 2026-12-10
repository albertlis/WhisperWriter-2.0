# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).

## [0.3.0](https://github.com/albertlis/WhisperWriter-2.0/compare/v0.2.0...v0.3.0) (2026-12-10)


### Features

* **config:** allow int8_float16 compute type for local Whisper ([22fc2a6](https://github.com/albertlis/WhisperWriter-2.0/commit/22fc2a63e34ccfcda1ebff522ff779dddbf795b8))
* release automation, contributing guide and demo video ([619c401](https://github.com/albertlis/WhisperWriter-2.0/commit/619c401f1d7e829691dab661154772d67ef7d394))
* **review:** playback speed in the review dialog, default 1.8x ([ff88271](https://github.com/albertlis/WhisperWriter-2.0/commit/ff8827165ab55d3996fb4a0a3debbc20339ee720))
* **training:** one-command train.ps1, measured batch size, faster prep ([433b09e](https://github.com/albertlis/WhisperWriter-2.0/commit/433b09e9a6381b162accd3870176b1f49d779041))
* **training:** replace train.ps1 with train.py, add progress logging ([482b9b1](https://github.com/albertlis/WhisperWriter-2.0/commit/482b9b17f9754b6a0509ac81da7d9e1ccd0f515f))


### Bug Fixes

* local model_path folder picker, ship cuBLAS, require --extra local ([54761a1](https://github.com/albertlis/WhisperWriter-2.0/commit/54761a1eea707390e3030f6a1fc3cb32c3efd24f))
* **recording:** shorten mic start window, log final reviewed text ([1bafd79](https://github.com/albertlis/WhisperWriter-2.0/commit/1bafd79a5f9f83d03066ae417c57b29ba6cb31c7))


### Documentation

* **readme:** update repo links after move to WhisperWriter-2.0 ([0bdf995](https://github.com/albertlis/WhisperWriter-2.0/commit/0bdf995e2bb880e7e7ab89a2a2afc088b3a70913))

## [Unreleased] - fork by albert.lis, 2026-06-18 → 2026-09-29

### Added
- **Training data capture** — `training_data.save_recordings` saves every transcription as FLAC + `metadata.jsonl` (HuggingFace `audiofolder` compatible). Fields: `file_name`, `text`, `text_asr`, `duration`, `model`, `edited`, `ts`. LLM-processed output is excluded (not ground truth).
- **Review dialog with audio playback** — `training_data.review_before_paste` shows an editable dialog before typing. Includes seek slider, position readout, and configurable seek step (`review_seek_seconds`). Corrections set `edited: true` in the dataset.
- **Review dialog playback speed** — speed button in the review window (presets 1.0×–2.5×, default 1.8×, pitch preserved). The last speed you pick is saved to `training_data.review_playback_speed`.
- **LoRA fine-tuning sub-project** (`training/`) — separate venv, `Seq2SeqTrainer` + PEFT LoRA on `openai/whisper-large-v3-turbo`, export to CTranslate2 via `export_ct2.py`. See `training/README.md` for measured results.
- **Single-instance lock** — named Win32 mutex prevents two instances binding the same hotkeys. Released cleanly before in-app restart.
- **DESIGN.md** — colour tokens and UI rules for contributors.

### Changed
- **Startup time cut from ~29 s to ~6 s** — `torch`/`torchaudio` removed from main venv (ctranslate2 imports torch when present, adding ~10 s); SettingsWindow built on first open; microphone device list no longer opens a probe stream per device; LLM/API imports are lazy; `start.bat` runs the venv Python directly.
- **Status pill redesigned** — opaque graphite pill with live mic-level meter and elapsed timer. Width computed from font metrics; no DWM Acrylic backdrop.
- **Settings window redesigned** — sentence-case labels, short tab names, single input column, monochrome QSS; hidden API/local fields also hide their descriptions; `false`/`0`/`""` values no longer fall back to schema default on save.
- **Review dialog improved** — editor grows with text; Stop button removed; playback controls simplified.
- **Microphone stream opened per recording** — eliminates Bluetooth headset being pinned to HFP profile and silent capture failure after disconnect/RDP drop. Status shows `warming_up` until first non-zero frame or 1 s.
- **CUDA discovery** — `run.py` detects CUDA bundled with ctranslate2 instead of requiring a system toolkit install; `get_optimal_device()` queries ctranslate2 directly.
- **Hotkey capture** — replaced pynput hotkey capture with Qt `eventFilter` in SettingsWindow.

### Fixed
- Fixed double `key_listener.start()` idempotency guard (listener thread leak on every transcription).
- Fixed settings window displaying `False`/`0`/`""` as schema default on re-open.
- Fixed review dialog crash when accepted during audio playback.
- Fixed LLM-processed text not shown in the review dialog (now shows post-LLM result).
- Fixed default sound device flag comparison (dict vs int).
- PyQt6 migration; lazy LLM imports; Ollama response content fix.

## [1.1.1] - 2025-02-21

All changes in this release are from [Thomas Frank's](https://github.com/TomFrankly) fork of the project.

### Added
- Support for newer Whisper models, such as distil-large-v3 and large-v3-turbo
- Support for Vosk models
- Support for additional transcription APIs and models:
  - Deepgram (nova-3, nova-2)
  - Groq (whisper-large-v3-turbo, distil-whisper-large-v3-en, whisper-large-v3)
- LLM Cleanup and LLM Instruction modes
  - Two new activation modes, which will each send the transcript to a chosen LLM provider/model with custom system instructions.
  - Ideal use: Use one as a "cleanup" mode, and the other as an "instruction" mode.
  - In addition to system instructions in the settings, you can add a text file and have its content appeneded as additional instructions.
- LLM model providers
  - OpenAI (ChatGPT)
  - Anthropic (Claude)
  - Google (Gemini)
  - Groq (all models)
  - Ollama (local LLM processing - I recommend "airat/karen-the-editor-v2-strict" for cleanup and "llama3.2" for instruction)
- Text (Clipboard) Cleanup Feature
  - Another activation key that will send the current clipboard text to a LLM provider/model with custom system instructions.
  - Ideal use: Use this to clean up text that's already been printed into the current application.
- Find and Replace Feature
  - Set a TXT or JSON file where you can set your own custom find and replace values.
  - Use a TXT file for simple find and replace operations. Each line should have a comma separated find and replace value, e.g. "find,replace".
  - Use a JSON file to get regex support and the ability to do text transformation on regex capture groups (see examples directory).
- More graceful degradation for lower-powered computers
  - If you don't have an NVIDIA GPU or don't want to install CUDA tools, you can use your CPU with smaller models, or use API providers for transcription.
- Clipboard Input and Threshold
  - If the transcript contains more characters than the Clipboard Threshold, it will be pasted into the current application. This will replace the default behavior of simulating keyboard input, which can be unreliable.
- Setting to pause currently playing audio during recording

### Changed
- Updated Python support to 3.12
- Updated dependencies
- Updated sound device property with dropdown, showing available input devices
- Modernized build system using hatchling
- Clicking "X" to exit Settings no longer closes the app
- Increased the default font size in Settings, added scrollable sections for longer tabs

### Fixed
- Fixed bug that would activate recording when only modifier keys were pressed
- Fixed bug that didn't allow for non-Space keys to be used when setting hotkeys

### Security
- Switched to using keyring to store API keys
- Added an explicit "Continuous API" checkbox in recording settings. Must be checked to use Continuous mode while using any remote API.
- Added a "Continuous Timeout" setting in recording settings. After this many seconds of silence, continuous mode will automatically deactivate.
- Set Recording status window to pulse when continuous mode is activated and a remote API is being used.

## [Previous Unreleased Changes by savbell and other contributors]
### Added
- New settings window to configure WhisperWriter.
- New main window to either start the keyboard listener or open the settings window.
- New continuous recording mode ([Issue #40](https://github.com/savbell/whisper-writer/issues/40)).
- New option to play a sound when transcription finishes ([Issue #40](https://github.com/savbell/whisper-writer/issues/40)).

### Changed
- Migrated status window from using `tkinter` to `PyQt5`.
- Migrated from using JSON to using YAML to store configuration settings.
- Upgraded to latest versions of `openai` and `faster-whisper`, including support for local API ([Issue #32](https://github.com/savbell/whisper-writer/issues/32)).

### Removed
- No longer using `keyboard` package to listen for key presses.

## [1.0.1] - 2024-01-28
### Added
- New message to identify whether Whisper was being called using the API or running locally.
- Additional hold-to-talk ([PR #28](https://github.com/savbell/whisper-writer/pull/28)) and press-to-toggle recording methods ([Issue #21](https://github.com/savbell/whisper-writer/issues/21)).
- New configuration options to:
  - Choose recording method (defaulting to voice activity detection).
  - Choose which sound device and sample rate to use.
  - Hide the status window ([PR #28](https://github.com/savbell/whisper-writer/pull/28)).

### Changed
- Migrated from `whisper` to `faster-whisper` ([Issue #11](https://github.com/savbell/whisper-writer/issues/11)).
- Migrated from `pyautogui` to `pynput` ([PR #10](https://github.com/savbell/whisper-writer/pull/10)).
- Migrated from `webrtcvad` to `webrtcvad-wheels` ([PR #17](https://github.com/savbell/whisper-writer/pull/17)).
- Changed default activation key combo from `ctrl+alt+space` to `ctrl+shift+space`.
- Changed to using a local model rather than the API by default.
- Revamped README.md, including new Roadmap, Contributing, and Credits sections.

### Fixed
- Local model is now only loaded once at start-up, rather than every time the activation key combo was pressed.
- Default configuration now auto-chooses compute type for the local model to avoid warnings.
- Graceful degradation to CPU if CUDA isn't available ([PR #30](https://github.com/savbell/whisper-writer/pull/30)).
- Removed long prefix of spaces in transcription ([PR #19](https://github.com/savbell/whisper-writer/pull/19)).

## [1.0.0] - 2023-05-29
### Added
- Initial release of WhisperWriter.
- Added CHANGELOG.md.
- Added Versioning and Known Issues to README.md.

### Changed
- Updated Whisper Python package; the local model is now compatible with Python 3.11.

[Unreleased]: https://github.com/savbell/whisper-writer/compare/v1.0.1...HEAD
[1.0.1]: https://github.com/savbell/whisper-writer/releases/tag/v1.0.0...v1.0.1
[1.0.0]: https://github.com/savbell/whisper-writer/releases/tag/v1.0.0
