"""`python -m spoti_dl ...` = el comando `downloader` (incluye `serve`, el motor del plugin)."""

from .cli import app

app(prog_name="downloader")
