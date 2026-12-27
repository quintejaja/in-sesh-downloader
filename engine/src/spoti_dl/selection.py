"""Selección de temas por número: "1-5,8,12-", "!3", "todos". Sin I/O.

Reglas:
- Números 1-based, separados por coma o espacio. Rangos `a-b`, abiertos `a-` y `-b`.
- Un `!` adelante excluye (`!3`, `!10-12`).
- Si solo hay exclusiones (o la expresión está vacía / es "todos", "all", "*"), se parte de todos.
"""

from __future__ import annotations

import re

_ALL = {"", "*", "all", "todos", "todo"}
_TOKEN = re.compile(r"^(!?)(\d*)(-?)(\d*)$")


class SelectionError(ValueError):
    pass


def _expand(token: str, total: int) -> tuple[bool, set[int]]:
    m = _TOKEN.match(token)
    if not m or (not m[2] and not m[4]):
        raise SelectionError(f"No entiendo '{token}'. Ejemplos: 1-5,8  !3  10-")
    neg, a, dash, b = m[1] == "!", m[2], m[3], m[4]
    if dash:
        start, end = int(a) if a else 1, int(b) if b else total
    else:
        start = end = int(a)
    if start < 1 or end > total or start > end:
        raise SelectionError(f"'{token}' está fuera de rango (hay {total} temas)")
    return neg, set(range(start, end + 1))


def parse_selection(expr: str | None, total: int) -> list[int]:
    """Devuelve los números (1-based, ordenados) elegidos."""
    expr = (expr or "").strip().lower()
    if expr in _ALL:
        return list(range(1, total + 1))
    include: set[int] = set()
    exclude: set[int] = set()
    only_negative = True
    for token in re.split(r"[,\s]+", expr):
        if not token:
            continue
        neg, nums = _expand(token, total)
        if neg:
            exclude |= nums
        else:
            include |= nums
            only_negative = False
    if only_negative:
        include = set(range(1, total + 1))
    return sorted(include - exclude)


def combine(only: str | None, exclude: str | None, total: int) -> list[int]:
    """`--only` y `--exclude` juntos: primero filtra por only, después saca exclude."""
    chosen = set(parse_selection(only, total))
    if exclude and exclude.strip():
        chosen -= set(parse_selection(exclude, total))
    return sorted(chosen)
