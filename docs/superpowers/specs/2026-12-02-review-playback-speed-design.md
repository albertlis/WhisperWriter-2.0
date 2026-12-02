# Prędkość odtwarzania w oknie review — projekt (mały)

## Cel i dlaczego
`ReviewDialog` (`src/ui/review_window.py`) pozwala odsłuchać nagranie przy poprawianiu tekstu. Użytkownik chce słuchać szybciej: **domyślnie 1.8×**, bez zmiany wysokości głosu.

## Cele / nie-cele
- Cel: wybór prędkości w oknie; start od 1.8×; pitch zachowany.
- Cel: pauza, seek, suwak, `±N s`, `Ctrl+Space`, etykieta czasu działają jak dotąd, w sekundach oryginału.
- Nie-cel: własny time-stretch, nowe zależności, edycja prędkości w Settings (tylko wartość domyślna w configu).
- Anty-cel: hack dający chipmunk-pitch albo rozjazd pozycji suwaka z dźwiękiem.

## Podejścia (rozważone)
1. Resampling `sd.play(audio, sr*rate)` — podnosi wysokość głosu. Odrzucone.
2. Własny/zewnętrzny WSOLA przed `sd.play` — nowy kod/zależność, zostaje ręczny zegar pozycji. Odrzucone przez użytkownika.
3. **`QMediaPlayer` + `setPlaybackRate`** — wybrane przez użytkownika. Zmierzone w venv: Qt 6.11.0, `pitchCompensationAvailability()` = `Available`, `pitchCompensation()` = `True`, `setPlaybackRate(1.8)` przyjęte.

## Projekt
- **Źródło dźwięku:** numpy float32 → WAV PCM16 w pamięci (`wave` + `io.BytesIO`) → `QBuffer` → `QMediaPlayer.setSourceDevice`. Bufor trzymany jako atrybut dialogu (żyje tak długo jak player).
- **Odtwarzanie:** `QMediaPlayer` + `QAudioOutput`. `play()`, `pause()`, `setPosition(ms)`. Wyłączam własny zegar `time.monotonic()` i `_offset`; pozycję czytam z `player.position()` (do weryfikacji: ms materiału, nie przeskalowane przez rate). `sounddevice` zostaje w repo (nagrywanie), z review_window znika.
- **Koniec odtwarzania:** `mediaStatusChanged` → `EndOfMedia` zastępuje `QTimer.singleShot` + generation counter. Błędy: `errorOccurred` → `console_print`, dialog nie pada (jak dziś).
- **Kontrolka:** przycisk `1.8×` w wierszu kontrolek, po `+N s`, przed etykietą czasu. Klik przełącza presety 1.0 → 1.25 → 1.5 → 1.8 → 2.0 → 2.5 → 1.0. `NoFocus`, bez wypełnienia (`DESIGN.md`).
- **Pitch:** jawnie `setPitchCompensation(True)`. Gdy `pitchCompensationAvailability()` = `Unavailable`, log ostrzeżenia w konsoli i granie bez kompensacji.
- **Config:** `training_data.review_playback_speed` (float, domyślnie 1.8) w `config_schema.yaml`, odczyt w `__init__` z fallbackiem na 1.8 dla wartości ≤0 / nie-liczby, w stylu `_read_seek_step`.
- **Zapamiętywanie (MOJA DECYZJA, do potwierdzenia):** wybór przyciskiem zapisuje się do `config.yaml` (`set_config_value` + `save_config`, bez restartu), więc kolejne okno startuje z ostatnią prędkością.
- **Brak audio:** bez zmian, brak kontrolek.
- **Dokumentacja:** `README.md` (sekcja Review before paste), `docs/usage.md`, `docs/configuration.md`, `CHANGELOG.md`.

## Do zweryfikowania w trakcie (nie wiadomo z docs)
- Czy `QMediaPlayer` czyta WAV z `QBuffer` na Windows (backend ffmpeg) i czy `position()` jest w ms oryginału.
- Zmiana rate w trakcie grania bez przeskoku pozycji.
- Odsłuch pitch przy 1.8× — tylko człowiek (NIEPRZETESTOWANE po stronie agenta).
- Czy `QMediaPlayer` nie trzyma urządzenia audio po zamknięciu dialogu (Bluetooth HFP, patrz CLAUDE.md): `stop()`, `setSourceDevice(None)`, `deleteLater()` w `closeEvent`/`done`.

## Zostaje wykonawcy
Nazwy symboli, dokładny kod presetów, układ przycisku, testy czystej funkcji budującej WAV.
