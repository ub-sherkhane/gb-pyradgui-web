"""CLI entry point for the Streamlit web application."""
from __future__ import annotations

import sys
from pathlib import Path


def main() -> None:
    """Start PyRadGUI Web on localhost by default."""
    # Import Streamlit only when the command is invoked. This keeps the
    # package's metadata and CLI module importable during lightweight checks.
    from streamlit.web import cli as stcli

    app_file = Path(__file__).with_name("app.py")
    argv = ["streamlit", "run", str(app_file)]
    # Forward Streamlit options supplied by the user.
    argv.extend(sys.argv[1:])
    sys.argv = argv
    raise SystemExit(stcli.main())


if __name__ == "__main__":
    main()
