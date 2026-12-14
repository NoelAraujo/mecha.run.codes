"""Local storage for the session cookie.

The CLI never stores the account password.  After ``runcodes login`` the only
persisted material is the cookie pair ``sessionid`` + ``csrftoken`` written with
mode ``0600``.  ``RUNCODES_SESSION`` keeps overriding the file, so scripts and
CI can inject a cookie without touching the disk.
"""

import os
import stat
from pathlib import Path

FILE_NAME = "session"
DIRECTORY_NAME = "runcodes"


class SessionStoreError(RuntimeError):
    """Raised when the session file cannot be read or written safely."""


def default_path() -> Path:
    override = os.environ.get("RUNCODES_SESSION_FILE", "").strip()
    if override:
        return Path(override).expanduser()
    config_home = os.environ.get("XDG_CONFIG_HOME", "").strip()
    base = Path(config_home).expanduser() if config_home else Path.home() / ".config"
    return base / DIRECTORY_NAME / FILE_NAME


def resolve(path: str | os.PathLike[str] | None = None) -> Path:
    return Path(path).expanduser() if path else default_path()


def load(path: str | os.PathLike[str] | None = None) -> str:
    """Returns the saved cookie string, or ``""`` when no file exists."""
    target = resolve(path)
    try:
        content = target.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return ""
    except OSError as error:
        raise SessionStoreError(
            f"Não foi possível ler o arquivo de sessão {target}: {error}"
        ) from error
    return content


def save(cookie: str, path: str | os.PathLike[str] | None = None) -> Path:
    """Writes the cookie with mode ``0600``; returns the file path."""
    target = resolve(path)
    if not cookie.strip():
        raise SessionStoreError("A sessão vazia não pode ser salva.")
    try:
        target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        # O_NOFOLLOW avoids writing through a symlink planted in the path.
        flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        descriptor = os.open(target, flags, 0o600)
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            stream.write(cookie.strip() + "\n")
        os.chmod(target, 0o600)
    except OSError as error:
        raise SessionStoreError(
            f"Não foi possível salvar o arquivo de sessão {target}: {error}"
        ) from error
    return target


def clear(path: str | os.PathLike[str] | None = None) -> bool:
    """Removes the session file; returns whether a file was removed."""
    target = resolve(path)
    try:
        target.unlink()
    except FileNotFoundError:
        return False
    except OSError as error:
        raise SessionStoreError(
            f"Não foi possível remover o arquivo de sessão {target}: {error}"
        ) from error
    return True


def permissions(path: str | os.PathLike[str] | None = None) -> int | None:
    """Returns the file mode (e.g. ``0o600``) or ``None`` when absent."""
    target = resolve(path)
    try:
        return stat.S_IMODE(target.stat().st_mode)
    except FileNotFoundError:
        return None
    except OSError as error:
        raise SessionStoreError(
            f"Não foi possível inspecionar o arquivo de sessão {target}: {error}"
        ) from error
