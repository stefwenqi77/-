import sys

from nl2sql.database import DEFAULT_DB_PATH, initialize_database


def _configure_console() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


if __name__ == "__main__":
    _configure_console()
    db_path = initialize_database(DEFAULT_DB_PATH)
    print(f"Database initialized: {db_path}")
