"""Selectores interactivos (flechas, casillas, ventana de carpeta) con fallback a texto.

Con terminal real usa questionary (flechas + Enter, Espacio para marcar).
Sin terminal (stdin redirigido, tests) cae a prompts de texto de rich, así nada se cuelga.
Todas las funciones devuelven None si el usuario cancela (Esc / Ctrl+C).
"""

from __future__ import annotations

import contextlib
import os
import sys
from pathlib import Path

from rich.console import Console
from rich.prompt import Prompt

STYLE = [
    ("qmark", "fg:#1db954 bold"),
    ("question", "bold"),
    ("pointer", "fg:#1db954 bold"),
    ("highlighted", "fg:#1db954 bold"),
    ("selected", "fg:#1db954"),
    ("answer", "fg:#1db954 bold"),
    ("instruction", "fg:#888888 italic"),
    ("separator", "fg:#888888"),
]


_ACCENT_KEYS = ("qmark", "pointer", "highlighted", "selected", "answer")
_accent_theme_pushed = False


def set_accent(color: str, console: Console) -> None:
    """Color del modo (verde Spotify / rojo YouTube) para flechas, marcos y selección."""
    global _accent_theme_pushed
    from rich.theme import Theme

    for i, (key, style) in enumerate(STYLE):
        if key in _ACCENT_KEYS:
            STYLE[i] = (key, " ".join([f"fg:{color}", *style.split()[1:]]))
    if _accent_theme_pushed:
        console.pop_theme()
    console.push_theme(Theme({"accent": color}))
    _accent_theme_pushed = True


def interactive() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()


def _style():
    from questionary import Style

    return Style(STYLE)


def _footer(text: str) -> list:
    """Ayuda de teclas abajo de las opciones, separada por una línea en blanco.
    Son Separators: no se pueden elegir y las flechas los saltean."""
    from questionary import Separator

    return [Separator(" "), Separator(text)]


def _ask(question, escape: bool = True):
    """Corre un prompt de questionary; con `escape`, la tecla Esc vuelve atrás (None)."""
    if escape:
        from prompt_toolkit.key_binding import KeyBindings, merge_key_bindings

        kb = KeyBindings()

        @kb.add("escape", eager=True)
        def _(event) -> None:
            event.app.exit(result=None)

        app = question.application
        app.key_bindings = merge_key_bindings([app.key_bindings or KeyBindings(), kb])
    return question.ask()


def select[T](
    message: str,
    options: list[tuple[str, T]],
    console: Console,
    default: T | None = None,
    escape: bool = True,
) -> T | None:
    """Lista para elegir con flechas + Enter (sin números adelante).

    Ningún valor puede ser None: questionary lo reemplaza por el texto de la opción
    y "Volver"/"Cancelar" dejarían de funcionar. Usar strings como "back".
    """
    if any(value is None for _, value in options):
        raise ValueError("ui.select: usá un valor distinto de None (ej. 'back')")
    if interactive():
        import questionary

        choices = [questionary.Choice(title=label, value=value) for label, value in options]
        default_choice = next((c for c in choices if c.value == default), None)
        hint = "(↑ ↓ y Enter · Esc vuelve)" if escape else "(↑ ↓ y Enter)"
        question = questionary.select(
            message,
            choices=[*choices, *_footer(hint)],
            default=default_choice,
            style=_style(),
            qmark="♪",
            instruction=" ",  # la ayuda va abajo (_footer)
        )
        return _ask(question, escape)
    for i, (label, _) in enumerate(options, 1):
        console.print(f"  [cyan]{i}[/] {label}")
    keys = [str(i) for i in range(1, len(options) + 1)]
    try:
        n = Prompt.ask(message, choices=keys, show_choices=False, console=console)
    except (KeyboardInterrupt, EOFError):
        return None
    return options[int(n) - 1][1]


def confirm(message: str, console: Console, default: bool = True) -> bool | None:
    opts = [("Sí", True), ("No", False)]
    if not default:
        opts.reverse()
    return select(message, opts, console, default=default)


def checkbox[T](message: str, options: list[tuple[str, T]], console: Console) -> list[T] | None:
    """Lista con casillas: Espacio marca, A marca/desmarca todo, I invierte, Enter confirma."""
    if interactive():
        import questionary

        question = questionary.checkbox(
            message,
            choices=[
                *(questionary.Choice(title=label, value=value) for label, value in options),
                *_footer(
                    "(↑ ↓ · Espacio marca · A = todos · I = invertir · Enter confirma · Esc vuelve)"
                ),
            ],
            style=_style(),
            qmark="♪",
            instruction=" ",
        )
        return _ask(question)
    from .selection import SelectionError, parse_selection

    for i, (label, _) in enumerate(options, 1):
        console.print(f"  [cyan]{i:>3}[/] {label}")
    while True:
        try:
            expr = Prompt.ask(f"{message} (ej: 1-5,8 · !3)", default="todos", console=console)
            return [options[i - 1][1] for i in parse_selection(expr, len(options))]
        except SelectionError as e:
            console.print(f"[red]{e}[/]")
        except (KeyboardInterrupt, EOFError):
            return None


def text(message: str, console: Console, default: str = "", secret: bool = False) -> str | None:
    if interactive():
        import questionary

        ask = questionary.password if secret else questionary.text
        kwargs = {} if secret else {"default": default}
        return _ask(ask(message, style=_style(), qmark="♪", **kwargs))
    try:
        return Prompt.ask(message, default=default, password=secret, console=console)
    except (KeyboardInterrupt, EOFError):
        return None


ESC, CTRL_C, CTRL_V, BACKSPACE = "\x1b", "\x03", "\x16", "\x08"


def read_keys(getch, write, paste=lambda: "") -> str | None:
    """Arma una línea tecla por tecla. Enter confirma, Esc / Ctrl+C devuelven None.

    El pegado con clic derecho llega como teclas comunes; Ctrl+V se resuelve con `paste`
    por si la consola no lo maneja sola. Separado de la consola para poder testearlo.
    """
    buf: list[str] = []
    while True:
        ch = getch()
        if ch in ("\r", "\n"):
            write("\n")
            return "".join(buf)
        if ch in (ESC, CTRL_C):
            write("\n")
            return None
        if ch in ("\x00", "\xe0"):  # flechas / F1..: vienen en dos partes, se ignoran
            getch()
            continue
        if ch == BACKSPACE:
            if buf:
                buf.pop()
                write("\b \b")
            continue
        text = paste().replace("\r", "").replace("\n", " ") if ch == CTRL_V else ch
        if text and text.isprintable():
            buf.append(text)
            write(text)


def line(message: str, console: Console) -> str | None:
    """Entrada de texto donde funcionan Ctrl+V, clic derecho y Esc (= volver, None).

    (Los prompts de questionary en la consola clásica de Windows no reciben bien el
    pegado; para links y rutas usar esta función.)
    """
    console.print(f"[accent]♪[/] {message} [dim](Esc vuelve)[/]: ", end="")
    if os.name != "nt" or not interactive():
        try:
            return input()
        except (KeyboardInterrupt, EOFError):
            return None
    import msvcrt

    def write(text: str) -> None:
        sys.stdout.write(text)
        sys.stdout.flush()

    return read_keys(msvcrt.getwch, write, clipboard_text)


def wait_key(message: str, console: Console) -> None:
    """Pausa tipo "Enter para seguir": acepta Enter o Esc."""
    console.print(f"\n[dim]{message}[/]", end="")
    if os.name == "nt" and interactive():
        import msvcrt

        while msvcrt.getwch() not in ("\r", ESC, CTRL_C):
            pass
        console.print()
        return
    with contextlib.suppress(KeyboardInterrupt, EOFError):
        input()


def clipboard_text() -> str:
    """Texto del portapapeles, o "" si no se puede leer."""
    try:
        import tkinter as tk

        root = tk.Tk()
        root.withdraw()
        try:
            return root.clipboard_get()
        finally:
            root.destroy()
    except Exception:  # portapapeles vacío, con imagen, o sin Tk
        return ""


def pick_folder(initial: Path, title: str = "Elegí la carpeta de descargas") -> Path | None:
    """Ventana nativa de Windows para elegir carpeta. None si se cancela o no hay GUI."""
    try:
        import tkinter as tk
        from tkinter import filedialog
    except ImportError:
        return None
    try:
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)  # que la ventana no quede atrás de la consola
        initial.mkdir(parents=True, exist_ok=True)
        chosen = filedialog.askdirectory(
            parent=root, initialdir=str(initial.resolve()), title=title, mustexist=False
        )
        root.destroy()
    except Exception:  # sin display / Tk roto
        return None
    return Path(chosen) if chosen else None
