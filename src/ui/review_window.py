"""Modal transcription-review dialog shown between transcription and typing.

Enter accepts, Shift+Enter inserts a newline, Esc cancels (nothing typed, nothing saved).
"""

import atexit
import contextlib
import os
import sys
import tempfile
import time
from pathlib import Path
from typing import override

import numpy as np
from PyQt6.QtCore import QEvent, QCoreApplication, Qt, QRectF, QTimer, QUrl
from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer
from PyQt6.QtGui import (
    QColor,
    QBrush,
    QPen,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QKeyEvent,
)
from PyQt6.QtWidgets import (
    QApplication,
    QDialog,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QTextEdit,
    QVBoxLayout,
)

from ui.review_audio import build_wav, next_speed, read_speed
from utils import ConfigManager

_RADIUS = 18
_SHADOW_MARGIN = 16  # empty ring around the card where the drop shadow is painted
_STYLE = """
QTextEdit {
    background-color: #202226;
    color: #E8E6E1;
    border: 1px solid #33363C;
    border-radius: 8px;
    padding: 12px 14px;
    font-family: "Segoe UI Variable Text", "Segoe UI";
    font-size: 12pt;
    selection-background-color: #4A4D55;
    selection-color: #E8E6E1;
}
QTextEdit:focus {
    border: 1px solid #8C8F96;
}
QPushButton {
    background-color: transparent;
    color: #E8E6E1;
    border: 1px solid #33363C;
    border-radius: 6px;
    padding: 5px 16px;
    font-family: "Segoe UI Variable Text", "Segoe UI";
    font-size: 10pt;
}
QPushButton:hover { background-color: #26282D; border-color: #4A4D55; }
QPushButton:pressed { background-color: #33363C; }
QPushButton:focus { border-color: #8C8F96; }
QSlider::groove:horizontal { height: 4px; background: #33363C; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #C9C7C2; border-radius: 2px; }
QSlider::handle:horizontal {
    background: #E8E6E1; width: 12px; height: 12px; margin: -4px 0; border-radius: 6px;
}
QSlider::handle:horizontal:hover { background: #FFFFFF; }
QPushButton:disabled { color: #8C8F96; }
QSlider::sub-page:horizontal:disabled { background: #8C8F96; }
QSlider::handle:horizontal:disabled { background: #8C8F96; }
QLabel#timeLabel { color: #8C8F96; font-family: "Segoe UI Variable Text", "Segoe UI"; font-size: 9pt; }
"""

# ponytail: plain text, no ⏪/⏩/⏸ — Windows renders those as colour emoji that clash with the palette
_PLAY_LABEL = "Odtwórz"
_PAUSE_LABEL = "Pauza"
_EDITOR_MIN_H = 64
_EDITOR_MAX_H = 380
_DIALOG_WIDTH = 760
_SEEK_FALLBACK = 5.0


def _read_seek_step() -> float:
    """Skok przewijania z ustawień, w sekundach.

    Wartość <= 0 wyłączyłaby przewijanie po cichu (przycisk klikalny, nic nie robi),
    a tekst z pola tekstowego w YAML-u wywaliłby konstruktor okna razem z transkrypcją
    w środku — stąd fallback zamiast zaufania schematowi.
    """
    raw: object = ConfigManager.get_config_value(
        "training_data", "review_seek_seconds"
    )
    if not isinstance(raw, (int, float)) or isinstance(raw, bool) or raw <= 0:
        return _SEEK_FALLBACK
    return float(raw)


def _remove_quietly(path: str) -> None:
    """Delete a temp WAV; a file that is already gone is not an error."""
    with contextlib.suppress(OSError):
        os.remove(path)


def _remove_stale_wavs() -> None:
    """Delete wwllm_review_*.wav orphans from earlier runs (dialogs never overlap, see _reviewing in main.py)."""
    try:
        for stale in Path(tempfile.gettempdir()).glob("wwllm_review_*.wav"):
            _remove_quietly(str(stale))
    except OSError:
        pass


_HINT = (
    '<span style="color:#C9C7C2;">Enter</span>'
    '<span style="color:#5E6168;"> zatwierdź &nbsp;&nbsp;&nbsp; </span>'
    '<span style="color:#C9C7C2;">Shift+Enter</span>'
    '<span style="color:#5E6168;"> nowa linia &nbsp;&nbsp;&nbsp; </span>'
    '<span style="color:#C9C7C2;">Esc</span>'
    '<span style="color:#5E6168;"> anuluj &nbsp;&nbsp;&nbsp; </span>'
    '<span style="color:#C9C7C2;">Ctrl+Space</span>'
    '<span style="color:#5E6168;"> odtwórz / pauza</span>'
)


def _wait_until_not_foreground(hwnd: int, timeout: float = 0.5) -> None:
    """Block until hwnd is no longer the foreground window (or timeout).

    hide() only posts the activation change; Windows hands focus back to the previous
    window a few messages later. The caller types immediately after us, so without this
    wait the keystrokes land in the dialog that is on its way out.

    Safe to block here — we only poll our OWN window and keep pumping our event loop.
    No AttachThreadInput, so a wedged foreign app cannot drag us down with it.
    """
    if sys.platform != "win32":
        return
    try:
        import win32gui

        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            QApplication.processEvents()
            if win32gui.GetForegroundWindow() != hwnd:
                return
            time.sleep(0.01)
    except Exception:
        pass


def _grab_foreground(hwnd: int) -> None:
    """Make hwnd the active, keyboard-focused window.

    Windows refuses SetForegroundWindow from a process that did not receive the last
    input event, so we briefly attach our input queue to the current foreground thread.

    Deliberately fire-and-forget: one attempt, no retry loop, no sleeps. Holding the
    attachment while blocking freezes input for BOTH processes — that is a desktop-wide
    hang, not a local one. The detach is unconditional.

    There is no counterpart for restoring focus on close: hiding a topmost window makes
    Windows re-activate the previous one by itself, so the risky call is not needed there.
    """
    if sys.platform != "win32":
        return
    try:
        import win32api
        import win32gui
        import win32process

        current = win32gui.GetForegroundWindow()
        if not current or current == hwnd:
            return

        our_tid = win32api.GetCurrentThreadId()
        fg_tid = win32process.GetWindowThreadProcessId(current)[0]
        attached = fg_tid and fg_tid != our_tid
        if attached:
            win32process.AttachThreadInput(fg_tid, our_tid, True)
        try:
            win32gui.BringWindowToTop(hwnd)
            win32gui.SetForegroundWindow(hwnd)
        finally:
            if attached:
                win32process.AttachThreadInput(fg_tid, our_tid, False)
    except Exception:
        pass


class _Editor(QTextEdit):
    """QTextEdit that treats bare Enter as "submit" instead of "newline".

    The key handling must live here, not on the dialog: the editor has focus, so it
    receives the key event first and would swallow Enter before the dialog sees it.
    """

    @override
    def keyPressEvent(self, e: QKeyEvent | None) -> None:
        if (
            e is not None
            and e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
            and not (e.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        ):
            dialog = self.window()
            if isinstance(dialog, QDialog):
                dialog.accept()
            return
        if (
            e is not None
            and e.key() == Qt.Key.Key_Space
            and e.modifiers() & Qt.KeyboardModifier.ControlModifier
        ):
            dialog = self.window()
            if isinstance(dialog, ReviewDialog):
                dialog.toggle_play()
            return
        super().keyPressEvent(e)


class ReviewDialog(QDialog):
    editor: _Editor
    play_btn: QPushButton | None
    _audio: np.ndarray | None
    stop_btn: QPushButton | None
    speed_btn: QPushButton | None
    slider: QSlider | None
    time_label: QLabel | None
    _pos_timer: QTimer
    _sample_rate: int
    _seek_step: float
    _speed: float
    _wav_path: str | None
    _audio_out: QAudioOutput | None
    _player: QMediaPlayer | None

    def __init__(
        self, text: str, audio: np.ndarray | None = None, sample_rate: int = 16000
    ):
        super().__init__()
        self._audio = audio
        self._sample_rate = sample_rate
        # Odczyt w __init__, nie przy każdym kliknięciu: etykieta przycisku i skok
        # muszą pokazywać tę samą liczbę przez całe życie okna.
        self._seek_step = _read_seek_step()
        self._speed = read_speed(
            ConfigManager.get_config_value("training_data", "review_playback_speed")
        )
        self._wav_path = None
        self._audio_out = None
        self._player = None
        self.setWindowTitle("Review transcription")
        self.setWindowFlags(
            Qt.WindowType.Dialog
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setStyleSheet(_STYLE)
        self.setFixedWidth(_DIALOG_WIDTH)

        # ponytail: Qt's own shadow instead of DWM Mica — Mica is not supported on a
        # layered (translucent) window, and mixing them made the card flicker.
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(38)
        shadow.setColor(QColor(0, 0, 0, 190))
        shadow.setOffset(0, 6)
        self.setGraphicsEffect(shadow)

        m = _SHADOW_MARGIN
        layout = QVBoxLayout(self)
        layout.setContentsMargins(m + 16, m + 14, m + 16, m + 12)
        layout.setSpacing(10)

        self.editor = _Editor(self)
        self.editor.setPlainText(text)
        self.editor.setAcceptRichText(False)
        self.editor.moveCursor(self.editor.textCursor().MoveOperation.End)
        self.editor.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        doc = self.editor.document()
        if doc is not None:
            _ = doc.contentsChanged.connect(self._fit_editor)
        layout.addWidget(self.editor)

        self.play_btn = None
        self.stop_btn = None
        self.speed_btn = None
        self.slider = None
        self.time_label = None
        if audio is not None and len(audio) > 0:
            self.play_btn = QPushButton(_PLAY_LABEL)
            self.play_btn.setFixedWidth(96)
            step = self._seek_step
            label = f"{step:g}" if step % 1 else f"{int(step)}"
            back_btn = QPushButton(f"−{label} s")
            fwd_btn = QPushButton(f"+{label} s")
            speed_btn = QPushButton(f"{self._speed:g}×")
            speed_btn.setFixedWidth(64)
            speed_btn.setToolTip("Prędkość odtwarzania")
            self.speed_btn = speed_btn

            self.slider = QSlider(Qt.Orientation.Horizontal)
            self.slider.setRange(0, int(self._duration() * 1000))
            # Clicking the groove jumps one seek step, same as the buttons
            self.slider.setPageStep(int(step * 1000))
            self.slider.setSingleStep(1000)  # arrows / wheel: 1 s
            _ = self.slider.sliderReleased.connect(self._seek_to_slider)
            _ = self.slider.actionTriggered.connect(self._on_slider_action)
            self.time_label = QLabel()
            self.time_label.setObjectName("timeLabel")
            self._setup_player()
            if self._player is None:
                # No playback (temp WAV failed): controls stay visible but inert.
                self.play_btn.setEnabled(False)
                self.play_btn.setToolTip("Odtwarzanie niedostępne")
                back_btn.setEnabled(False)
                fwd_btn.setEnabled(False)
                speed_btn.setEnabled(False)
                self.slider.setEnabled(False)
            self._update_position()

            controls = QHBoxLayout()
            controls.setSpacing(8)
            for w, slot in (
                (self.play_btn, self.toggle_play),
                (back_btn, lambda: self._seek(-self._seek_step)),
                (self.slider, None),
                (fwd_btn, lambda: self._seek(self._seek_step)),
                (speed_btn, self._on_speed_clicked),
                (self.time_label, None),
            ):
                # NoFocus: a control must never steal focus from the editor, or Enter would
                # click it instead of accepting the dialog.
                w.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                if slot is not None and isinstance(w, QPushButton):
                    _ = w.clicked.connect(slot)
                controls.addWidget(w, 1 if w is self.slider else 0)
            layout.addLayout(controls)

            self._pos_timer = QTimer(self)
            _ = self._pos_timer.timeout.connect(self._update_position)
            self._pos_timer.start(100)

        hint = QLabel(_HINT)
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint.setStyleSheet('font-family: "Segoe UI"; font-size: 9pt;')
        layout.addWidget(hint)

        self._fit_editor()
        self._center()
        self.editor.setFocus()
        # Document height depends on the viewport width, known only after the first layout
        QTimer.singleShot(0, self._fit_editor)

    def _duration(self) -> float:
        return 0.0 if self._audio is None else len(self._audio) / self._sample_rate

    def _setup_player(self) -> None:
        """QMediaPlayer over a temp WAV file, removed in release_player.

        QBuffer does not work here: on the ffmpeg backend a WAV read from a QIODevice is
        InvalidMedia ("Could not open file"), with or without a ".wav" URL hint (measured).
        So the audio goes to %TEMP% for the life of the dialog. Output and path are
        attributes so they outlive this method.
        """
        assert self._audio is not None
        _remove_stale_wavs()
        path = ""
        try:
            fd, path = tempfile.mkstemp(prefix="wwllm_review_", suffix=".wav")
            # os.fdopen owns fd: its with-block closes fd even when the write raises.
            with os.fdopen(fd, "wb") as f:
                _ = f.write(build_wav(self._audio, self._sample_rate))
        except OSError as e:
            if path:
                _remove_quietly(path)  # drop the half-written temp WAV
            ConfigManager.console_print(f"Playback unavailable, temp WAV failed: {e}")
            return
        self._wav_path = path
        # atexit covers only normal interpreter shutdown; after a crash/kill the stale sweep
        # in _remove_stale_wavs removes the file at the next dialog.
        _ = atexit.register(_remove_quietly, path)
        self._audio_out = QAudioOutput(self)
        self._player = QMediaPlayer(self)
        self._player.setAudioOutput(self._audio_out)
        self._player.setSource(QUrl.fromLocalFile(path))
        if (
            self._player.pitchCompensationAvailability()
            == QMediaPlayer.PitchCompensationAvailability.Unavailable
        ):
            ConfigManager.console_print(
                "Playback: pitch compensation unavailable, playing without it"
            )
        else:
            self._player.setPitchCompensation(True)
        _ = self._player.errorOccurred.connect(self._on_player_error)
        _ = self._player.mediaStatusChanged.connect(self._on_media_status)
        self._apply_speed(self._speed)

    def _apply_speed(self, speed: float) -> None:
        if self._player is not None:
            self._player.setPlaybackRate(speed)

    def _on_speed_clicked(self) -> None:
        """Advance to the next preset, apply it live (position kept) and persist it."""
        self._speed = next_speed(self._speed)
        self._apply_speed(self._speed)
        if self.speed_btn is not None:
            self.speed_btn.setText(f"{self._speed:g}×")
        try:
            ConfigManager.set_config_value(
                self._speed, "training_data", "review_playback_speed"
            )
            ConfigManager.save_config()
        except Exception as e:
            # A failed save must not take down the dialog holding the transcription.
            ConfigManager.console_print(f"Review playback speed not saved: {e}")

    def _position(self) -> float:
        """Playhead in seconds; slider, labels and seek steps all use original-recording seconds."""
        if self._player is None:
            return 0.0
        return min(self._player.position() / 1000, self._duration())

    def _update_position(self) -> None:
        if self.slider is None or self.time_label is None:
            return
        pos = self._position()
        if not self.slider.isSliderDown():
            self.slider.setValue(int(pos * 1000))
        else:
            pos = self.slider.value() / 1000
        dur = self._duration()
        self.time_label.setText(f"{int(pos) // 60}:{int(pos) % 60:02d} / {int(dur) // 60}:{int(dur) % 60:02d}")

    def _seek_to_slider(self) -> None:
        if self.slider is not None:
            self._set_position(self.slider.value() / 1000)

    def _on_slider_action(self, action: int) -> None:
        """Groove click, wheel, arrows, Home/End: seek now — nothing else would, and the
        position timer would snap the thumb back. Drags seek on release instead."""
        if self.slider is None or action == QSlider.SliderAction.SliderNoAction.value:
            return
        if action == QSlider.SliderAction.SliderMove.value and self.slider.isSliderDown():
            return
        # sliderPosition() already holds the target; value() is applied only after this signal
        self._set_position(self.slider.sliderPosition() / 1000)

    def _fit_editor(self) -> None:
        """Grow/shrink the editor with its text; past the cap the editor scrolls instead."""
        doc = self.editor.document()
        if doc is None:
            return
        margins = self.editor.contentsMargins()
        h = int(doc.size().height()) + margins.top() + margins.bottom() + 2 * int(doc.documentMargin()) + 26
        self.editor.setFixedHeight(max(_EDITOR_MIN_H, min(h, _EDITOR_MAX_H)))
        # Keep the top edge where it is while typing — re-centring would make the card jump
        top = self.y()
        self.adjustSize()
        self.move(self.x(), top)

    def _center(self) -> None:
        screen = QApplication.primaryScreen()
        if screen is None:
            return
        geo = screen.availableGeometry()
        self.move(
            geo.x() + (geo.width() - self.width()) // 2,
            geo.y() + (geo.height() - self.height()) // 2,
        )

    @override
    def paintEvent(self, a0: QPaintEvent | None) -> None:
        card = QRectF(self.rect()).adjusted(
            _SHADOW_MARGIN, _SHADOW_MARGIN, -_SHADOW_MARGIN, -_SHADOW_MARGIN
        )
        path = QPainterPath()
        path.addRoundedRect(card, _RADIUS, _RADIUS)

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(QBrush(QColor("#18191C")))
        painter.setPen(QPen(QColor("#33363C"), 1))
        painter.drawPath(path)

    def toggle_play(self) -> None:
        """Start playback, or pause it — resuming continues where the pause left off."""
        if self.play_btn is None or self._player is None:
            return
        try:
            if self._player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
                self._player.pause()
                self.play_btn.setText(_PLAY_LABEL)
                return
            self._player.play()
            self.play_btn.setText(_PAUSE_LABEL)
        except Exception as e:
            # No output device must not take down the dialog holding the transcription.
            ConfigManager.console_print(f"Playback failed: {e}")
            self.stop_play()

    def _set_position(self, seconds: float) -> None:
        """Move the playhead to `seconds` of the original recording.

        Past the end there is nothing left to play: seeking there simply ends playback
        (stop rewinds to 0) instead of parking the playhead at the very end.
        """
        if self._player is None:
            return
        if seconds >= self._duration():
            self.stop_play()
            return
        self._player.setPosition(int(max(seconds, 0.0) * 1000))

    def _seek(self, delta: float) -> None:
        """Move the playhead by `delta` seconds of the original recording, clamped at 0."""
        self._set_position(self._position() + delta)

    def stop_play(self) -> None:
        """Stop playback and rewind, so the next play starts from the beginning."""
        if self._player is not None:
            self._player.stop()
        if self.play_btn is not None:
            try:
                self.play_btn.setText(_PLAY_LABEL)
            except RuntimeError:
                # Dialog already torn down on the C++ side (accepted mid-playback) —
                # stopping the sound is all that is left to do.
                pass

    def _on_media_status(self, status: QMediaPlayer.MediaStatus) -> None:
        if status == QMediaPlayer.MediaStatus.EndOfMedia and self._player is not None:
            self._player.setPosition(0)
            if self.play_btn is not None:
                self.play_btn.setText(_PLAY_LABEL)

    def _on_player_error(self, _error: QMediaPlayer.Error, message: str) -> None:
        # A playback failure must not take the dialog down; the text is what matters.
        ConfigManager.console_print(f"Playback failed: {message}")
        if self.play_btn is not None:
            self.play_btn.setText(_PLAY_LABEL)

    def release_player(self) -> None:
        """Release the audio device: stop, drop the source, delete player and output.

        Runs on every exit path of get_text. Bluetooth headsets stay in HFP while an
        output stream is open, so pausing is not enough — the player must be deleted.
        """
        if self._player is None:
            return
        self._pos_timer.stop()
        self._player.stop()
        self._player.setSource(QUrl())  # drops the file handle before the remove below
        self._player.deleteLater()
        if self._audio_out is not None:
            self._audio_out.deleteLater()
        # Run the deferred deletes now: the player's backend holds the WAV open until then,
        # and Windows refuses os.remove on an open file.
        _ = QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)
        if self._wav_path is not None:
            try:
                os.remove(self._wav_path)
            except OSError as e:
                ConfigManager.console_print(f"Review temp WAV not removed: {e}")
        self._player = None
        self._audio_out = None
        self._wav_path = None

    @staticmethod
    def get_text(
        text: str, audio: np.ndarray | None = None, sample_rate: int = 16000
    ) -> str | None:
        """Show the dialog modally. Returns the edited text, or None if cancelled."""
        dialog = ReviewDialog(text, audio, sample_rate)
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()
        # Qt's activateWindow() alone loses to the Win32 foreground lock; force it, then
        # focus the editor (setFocus only takes effect once the window is active).
        _grab_foreground(int(dialog.winId()))
        dialog.editor.setFocus(Qt.FocusReason.ActiveWindowFocusReason)

        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        # One release for every exit path (Enter, Esc, close) — exec() returns on all of them.
        # The player is deleted before the dialog, so no end-of-media callback can fire
        # at a dialog whose buttons Qt has already destroyed.
        dialog.release_player()
        result = dialog.editor.toPlainText().strip() if accepted else None
        # hide() before returning: the caller types into the app underneath, and it only
        # regains focus once this topmost window is actually gone. deleteLater() alone
        # would not remove it until control returns to the main event loop.
        hwnd = int(dialog.winId())
        dialog.hide()
        _wait_until_not_foreground(hwnd)
        dialog.deleteLater()
        return result or None
