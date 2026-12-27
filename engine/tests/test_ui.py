"""Selectores con teclas simuladas (sin consola real)."""

from contextlib import contextmanager
from unittest import mock

import pytest
from prompt_toolkit.application import create_app_session
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.output import DummyOutput
from rich.console import Console
from rich.theme import Theme

from spoti_dl import menu, ui

UP, DOWN, SPACE, ENTER = "\x1b[A", "\x1b[B", " ", "\r"
console = Console(quiet=True, theme=Theme({"accent": "green"}))


@contextmanager
def keys(text: str):
    with (
        create_pipe_input() as inp,
        create_app_session(input=inp, output=DummyOutput()),
        mock.patch("spoti_dl.ui.interactive", return_value=True),
    ):
        inp.send_text(text)
        yield


def test_select_moves_with_arrows():
    with keys(DOWN + DOWN + ENTER):
        assert ui.select("m", [("a", 1), ("b", 2), ("c", 3)], console) == 3


def test_select_default():
    with keys(ENTER):
        assert ui.select("m", [("a", 1), ("b", 2)], console, default=2) == 2


def test_select_rejects_none_values():
    with pytest.raises(ValueError):
        ui.select("m", [("Volver", None)], console)


def test_checkbox():
    with keys(SPACE + DOWN + DOWN + SPACE + ENTER):
        assert ui.checkbox("m", [("t1", 1), ("t2", 2), ("t3", 3)], console) == [1, 3]


def test_checkbox_toggle_all():
    with keys("a" + ENTER):
        assert ui.checkbox("m", [("t1", 1), ("t2", 2)], console) == [1, 2]


def test_settings_volver_exits(tmp_path, monkeypatch):
    """Bug real: '← Volver' dejaba al usuario atrapado en Opciones."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(menu, "_clear", lambda: None)
    monkeypatch.setattr(menu, "console", console)
    with keys(UP + ENTER):  # desde la primera opción, ↑ va a la última: "← Volver"
        menu._settings()  # si no sale, se cuelga esperando más teclas y el test falla


ESC = "\x1b"


def test_escape_goes_back_in_select():
    with keys(DOWN + ESC):
        assert ui.select("m", [("a", 1), ("b", 2)], console) is None


def test_escape_goes_back_in_checkbox():
    with keys(SPACE + ESC):
        assert ui.checkbox("m", [("t1", 1), ("t2", 2)], console) is None


def _typed(text: str, clip: str = ""):
    chars = iter(text)
    out: list[str] = []
    return ui.read_keys(lambda: next(chars), out.append, lambda: clip), "".join(out)


def test_read_keys_enter_and_backspace():
    assert _typed("abx\x08c\r")[0] == "abc"


def test_read_keys_escape_returns_none():
    assert _typed("abc\x1b")[0] is None


def test_read_keys_ctrl_v_pastes_clipboard():
    assert _typed("\x16\r", clip="https://open.spotify.com/track/x\r\n")[0] == (
        "https://open.spotify.com/track/x "
    )


def test_read_keys_ignores_arrows():
    assert _typed("a\xe0Kb\r")[0] == "ab"


def test_menu_options_by_mode():
    def labels(mode):
        return [label for label, _ in menu.menu_options(mode)]

    assert "Claves de Spotify" in labels("spotify")
    assert "Claves de Spotify" not in labels("youtube")
    assert "Claves de Spotify" not in labels("soundcloud")
    for mode in ("spotify", "youtube", "soundcloud"):
        assert ("Cambiar de modo (Spotify / YouTube / SoundCloud)", "mode") in menu.menu_options(
            mode
        )


def test_mode_selector_and_escape_back(tmp_path, monkeypatch):
    """Elige YouTube, Esc en el menú vuelve al selector, y ahí 'Salir' cierra."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("SPOTI_MODE", "spotify")  # save_setting lo pisa; monkeypatch lo restaura
    monkeypatch.setattr(menu, "_clear", lambda: None)
    monkeypatch.setattr(menu, "console", console)
    # selector: ↓ (YouTube) Enter · menú: Esc · selector (arranca en YouTube): ↓↓ (Salir) Enter
    with keys(DOWN + ENTER + ESC + DOWN + DOWN + ENTER):
        assert menu.main() == 0
    assert "SPOTI_MODE=youtube" in (tmp_path / ".env").read_text(encoding="utf-8")


def test_mode_selector_soundcloud(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("SPOTI_MODE", "spotify")
    monkeypatch.setattr(menu, "_clear", lambda: None)
    monkeypatch.setattr(menu, "console", console)
    # selector: ↓↓ (SoundCloud) Enter · menú: Esc · selector: ↓ (Salir) Enter
    with keys(DOWN + DOWN + ENTER + ESC + DOWN + ENTER):
        assert menu.main() == 0
    assert "SPOTI_MODE=soundcloud" in (tmp_path / ".env").read_text(encoding="utf-8")
