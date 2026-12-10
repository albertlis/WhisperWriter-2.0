# Prędkość odtwarzania w review — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `ReviewDialog` odtwarza nagranie przez `QMediaPlayer` z regulowaną prędkością (domyślnie 1.8×, pitch zachowany), a wybór prędkości jest zapamiętywany.

**Architecture:** Czyste funkcje (WAV z numpy, parsowanie i przełączanie prędkości) w nowym `src/ui/review_audio.py`. `ReviewDialog` zamienia `sounddevice` + ręczny zegar na `QMediaPlayer` + `QAudioOutput` + `QBuffer`; pozycję i koniec czyta z playera. Przycisk presetów zapisuje wybór do `config.yaml`.

**Tech Stack:** PyQt6 6.11 / Qt 6.11.0 (`QtMultimedia`, backend ffmpeg), numpy, stdlib `wave`, pytest.

**Spec:** `docs/superpowers/specs/2026-12-02-review-playback-speed-design.md`

## Global Constraints

- Domyślna prędkość **1.8**; klucz `training_data.review_playback_speed`, typ `float`, w `src/config_schema.yaml` (sekcja `training_data`, obok `review_seek_seconds`).
- Presety, dokładnie: `1.0, 1.25, 1.5, 1.8, 2.0, 2.5`.
- Zero nowych zależności. `sounddevice` zostaje w repo (nagrywanie), znika tylko z `src/ui/review_window.py`.
- Pitch: `setPitchCompensation(True)`; gdy `pitchCompensationAvailability() == Unavailable` → `ConfigManager.console_print` z ostrzeżeniem, granie bez kompensacji.
- Suwak, `±N s`, etykieta czasu i `Ctrl+Space` działają w **sekundach oryginału**, niezależnie od prędkości.
- Kontrolki `NoFocus`, styl wg `DESIGN.md` (bez wypełnienia, bez kolorów rec/llm).
- CWD = `D:\Tools\ww-llm`. Testy: `uv run pytest tests -q`.
- **Bez commitów** — użytkownik poprosi osobno.

## Review Focus

- Puste audio (`len == 0`) przy budowie WAV: wynik nadal poprawny WAV z 0 ramek, bez wyjątku.
- Float poza `[-1, 1]` i `NaN` w audio: clipping do `[-1, 1]`, `NaN` → 0, bez przepełnienia int16.
- `review_playback_speed` w configu = `0`, ujemna, `"abc"`, `None`, `inf`, `nan`, `99`: fallback 1.8.
- Prędkość z configu spoza presetów (np. `1.7`): klik przechodzi do następnego większego presetu (`2.0`), po ostatnim wraca do `1.0`.
- Błąd zapisu configu przy kliknięciu prędkości: dialog działa dalej, błąd w konsoli.
- Zamknięcie dialogu w trakcie grania: player zatrzymany i źródło zwolnione (urządzenie audio wolne dla HFP).
- Koniec nagrania (`EndOfMedia`) → przycisk wraca do „Odtwórz", pozycja na 0, ponowne „Odtwórz" gra od początku.

---

### Task 1: Czyste funkcje audio i prędkości

**Files:**
- Create: `src/ui/review_audio.py`
- Create: `tests/conftest.py` (dodaje `src` do `sys.path`, bo `main.py` importuje jako `ui.*`)
- Test: `tests/test_review_audio.py`
- Modify: `src/config_schema.yaml` (klucz `review_playback_speed`, `type: float`, `value: 1.8`, opis po angielsku jak sąsiednie)

**Interfaces:**
- Produces:
  - `SPEED_PRESETS: tuple[float, ...] = (1.0, 1.25, 1.5, 1.8, 2.0, 2.5)`
  - `SPEED_FALLBACK: float = 1.8`
  - `build_wav(audio: np.ndarray, sample_rate: int) -> bytes` — mono PCM16 WAV.
  - `read_speed(raw: object) -> float` — poprawna wartość `(0, 4]` jako `float`, inaczej `SPEED_FALLBACK`.
  - `next_speed(current: float) -> float` — najmniejszy preset `> current`; gdy brak → `SPEED_PRESETS[0]`.

- [ ] **Step 1: Napisz testy, które mogą failować** w `tests/test_review_audio.py`:
  - `test_build_wav_roundtrip`: `wave.open(io.BytesIO(build_wav(a, 16000)))` daje `getnchannels()==1`, `getsampwidth()==2`, `getframerate()==16000`, `getnframes()==len(a)`.
  - `test_build_wav_empty`: `np.zeros(0, np.float32)` → `getnframes()==0`.
  - `test_build_wav_clips_and_nan`: wejście `[2.0, -2.0, nan]` → próbki `[32767, -32767, 0]` (odczyt `np.frombuffer(..., '<i2')`).
  - `test_read_speed_valid`: `read_speed(1.5)==1.5`, `read_speed("2")==2.0`.
  - `test_read_speed_fallback` (parametrycznie): `0, -1, "abc", None, inf, nan, 99` → `1.8`.
  - `test_next_speed_cycle`: `1.0→1.25→1.5→1.8→2.0→2.5→1.0`.
  - `test_next_speed_off_preset`: `next_speed(1.7)==1.8`, `next_speed(3.0)==1.0`.

- [ ] **Step 2: Uruchom** `uv run pytest tests/test_review_audio.py -q` — oczekiwane: FAIL (`ModuleNotFoundError: ui.review_audio`).

- [ ] **Step 3: Zaimplementuj** funkcje z bloku Interfaces w `src/ui/review_audio.py`. `build_wav`: `np.nan_to_num` → clip `[-1, 1]` → `* 32767` → `astype('<i2')` → `wave` na `io.BytesIO`. Dodaj klucz do `config_schema.yaml`.

- [ ] **Step 4: Uruchom** `uv run pytest tests/test_review_audio.py -q` — oczekiwane: wszystkie PASS. Następnie `[TestWriter]` potwierdza, że testy failują po zepsuciu kodu.

### Task 2: Silnik odtwarzania w `ReviewDialog` na `QMediaPlayer`

**Files:**
- Modify: `src/ui/review_window.py` (odtwarzanie: ok. linii 266-470: `play_btn`, `_pos_timer`, `toggle_play`, `_start_playback`, `_pause`, `_seek`, `stop_play`, `_on_playback_end`, `_current_pos`; usuń `import sounddevice as sd`, `_started`, `_offset`, generation counter)

**Interfaces:**
- Consumes: `build_wav`, `read_speed` z Task 1.
- Produces: atrybuty `ReviewDialog._player: QMediaPlayer`, `ReviewDialog._speed: float`, metoda `ReviewDialog._apply_speed(speed: float) -> None` (ustawia `_player.setPlaybackRate`), używane w Task 3. Publiczne API bez zmian: `toggle_play()`, `stop_play()`, `ReviewDialog.get_text(text, audio, sample_rate)`.

- [ ] **Step 1: Przeczytaj** całą sekcję odtwarzania `review_window.py` i zachowaj zachowanie: `play_btn` „Odtwórz"/„Pauza", `±N s` (`_seek(delta)`), suwak (`sliderReleased`, `actionTriggered`), `time_label` `m:ss / m:ss`, brak kontrolek bez audio, błędy tylko do `ConfigManager.console_print`.
- [ ] **Step 2: Zaimplementuj** w `__init__` (tylko gdy `audio` niepuste): `QBuffer` z `build_wav(audio, sample_rate)` (atrybut dialogu), `QAudioOutput`, `QMediaPlayer.setAudioOutput`, `setSourceDevice(buffer)`, `setPitchCompensation(True)` + ostrzeżenie przy `Unavailable`, `_speed = read_speed(ConfigManager.get_config_value('training_data', 'review_playback_speed'))`, `_apply_speed(_speed)`.
- [ ] **Step 3: Zamień** pozycję na `player.position()` (ms) odświeżane `positionChanged` (zastępuje `_pos_timer` jeśli sygnał wystarcza do płynnego suwaka; inaczej zostaw timer 100 ms czytający `position()`); seek = `setPosition(ms)` z clampem do `[0, duration]`; koniec przez `mediaStatusChanged == EndOfMedia`; błędy przez `errorOccurred`.
- [ ] **Step 4: Sprzątanie:** w `done`/`closeEvent` (istniejący punkt zamknięcia): `_player.stop()`, `_player.setSourceDevice(None)`, `deleteLater()` playera i `QAudioOutput`.
- [ ] **Step 5: Weryfikacja:** skrypt smoke w scratchpadzie (`QT_QPA_PLATFORM=offscreen`): tworzy `ReviewDialog` z 3 s sinusa 16 kHz, czeka na `mediaStatus == LoadedMedia`, wypisuje `duration()` (oczekiwane ≈ 3000 ms), `setPosition(1000)` → `position()` ≈ 1000, `setPlaybackRate(1.8)` → `position()` po `play()` rośnie szybciej niż zegar ściany. Cytuj wynik. Jeśli brak urządzenia audio w środowisku → NIEPRZETESTOWANE + powód.
- [ ] **Step 6:** `[LintFixer]` na `src/ui/review_window.py` i `src/ui/review_audio.py`.

### Task 3: Przycisk prędkości i zapamiętywanie

**Files:**
- Modify: `src/ui/review_window.py` (wiersz `controls`: wstaw `speed_btn` po `fwd_btn`, przed `time_label`; zastosuj `NoFocus` jak reszta)

**Interfaces:**
- Consumes: `next_speed`, `_apply_speed`, `_speed` (Task 2), `ConfigManager.set_config_value(value, 'training_data', 'review_playback_speed')`, `ConfigManager.save_config()`.
- Produces: `ReviewDialog._on_speed_clicked() -> None`.

- [ ] **Step 1:** `speed_btn` z tekstem `f"{speed:g}×"` (np. `1.8×`, `1.25×`), `setToolTip("Prędkość odtwarzania")`, stała szerokość jak `play_btn` w proporcji, `NoFocus`.
- [ ] **Step 2:** `_on_speed_clicked`: `self._speed = next_speed(self._speed)` → `_apply_speed` → aktualizacja tekstu → zapis do configu w `try/except Exception` z `console_print` (błąd zapisu nie przerywa dialogu). Zmiana w trakcie grania nie resetuje pozycji.
- [ ] **Step 3:** Zaktualizuj `_HINT` tylko jeśli dodajesz skrót (nie dodajemy; hint bez zmian).
- [ ] **Step 4: Weryfikacja:** ten sam skrypt smoke + klik `speed_btn` 6× wypisuje kolejno `2.0×, 2.5×, 1×, 1.25×, 1.5×, 1.8×` zaczynając od `1.8×`; po kliknięciu `ConfigManager.get_config_value(...)` zwraca nową wartość; wymuszony wyjątek w `save_config` (monkeypatch) nie przerywa dialogu.
- [ ] **Step 5:** `[LintFixer]` + `[DocTyper]` na zmienionych plikach.

### Task 4: Dokumentacja

**Files:**
- Modify: `README.md` (sekcja „Review before paste", ok. linie 69-71), `docs/usage.md` (sekcja „Review dialog", ok. linie 91-102), `docs/configuration.md` (tabela `training_data`, po linii `review_seek_seconds`), `CHANGELOG.md` (nowy wpis w sekcji najnowszej/unreleased, w stylu istniejących)

- [ ] **Step 1:** Opisz przycisk prędkości, presety, domyślne 1.8×, zapamiętywanie i klucz `review_playback_speed` (typ `float`, domyślnie `1.8`, opis: „Playback speed of the review window; the last speed you pick is saved here. Pitch is preserved.").
- [ ] **Step 2:** `Grep` po `sounddevice` w `docs/` i `README.md` — usuń/popraw wzmianki, jeśli opisują odtwarzanie review przez sounddevice (troubleshooting dotyczy też nagrywania, zostaw).

### Task 5: Bramki końcowe

- [ ] **Step 1:** `[TestRunner]`: `uv run pytest tests -q`, oczekiwane: wszystko PASS.
- [ ] **Step 2:** `[Adversary]` na zmianach (`review_window.py`, `review_audio.py`) po zielonych weryfikatorach.
- [ ] **Step 3:** `[Structure]` gate (nowy plik `review_audio.py`, nowy katalog `tests/`; brak `CONVENTIONS.md` → audit).
- [ ] **Step 4: Człowiek:** użytkownik uruchamia `uv run python run.py`, dyktuje z `review_before_paste: true` i odsłuchuje: pitch przy 1.8×, pauza/wznowienie, seek, zmiana prędkości w trakcie, zamknięcie okna w trakcie grania. Do czasu odsłuchu stan to NIEPRZETESTOWANE w zakresie dźwięku.
