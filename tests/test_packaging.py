from __future__ import annotations

import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

from importlib.resources import files

from pyradgui_web import __version__
from pyradgui_web.cli import main


def test_version_is_alpha_release():
    assert __version__ == "2.0.0a2"


def test_logo_asset_is_available_as_package_resource():
    logo = files("pyradgui_web") / "assets" / "PyRadGUI Web Radiomics Logo.png"
    assert logo.is_file()


def test_cli_resolves_app_file_relative_to_installed_package(monkeypatch):
    captured = {}

    def fake_main():
        captured["argv"] = list(sys.argv)
        return 0

    streamlit_module = ModuleType("streamlit")
    web_module = ModuleType("streamlit.web")
    web_module.cli = SimpleNamespace(main=fake_main)
    streamlit_module.web = web_module
    monkeypatch.setitem(sys.modules, "streamlit", streamlit_module)
    monkeypatch.setitem(sys.modules, "streamlit.web", web_module)
    monkeypatch.setattr(sys, "argv", ["pyradgui-web", "--server.port", "8502"])

    try:
        main()
    except SystemExit as exc:
        assert exc.code == 0

    argv = captured["argv"]
    assert argv[0:2] == ["streamlit", "run"]
    assert Path(argv[2]).name == "app.py"
    assert argv[-2:] == ["--server.port", "8502"]
