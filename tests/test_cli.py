"""Tests de la commande `jarvis`."""

import pytest

from jarvis import __version__
from jarvis.cli import main


def test_no_argument_prints_help(capsys: pytest.CaptureFixture[str]) -> None:
    """Sans sous-commande, `jarvis` affiche l'aide et réussit."""
    assert main([]) == 0
    assert "usage: jarvis" in capsys.readouterr().out


def test_help_shows_description(capsys: pytest.CaptureFixture[str]) -> None:
    """`jarvis --help` décrit l'outil en français."""
    with pytest.raises(SystemExit) as exit_info:
        main(["--help"])
    assert exit_info.value.code == 0
    assert "100 % local" in capsys.readouterr().out


def test_version(capsys: pytest.CaptureFixture[str]) -> None:
    """`jarvis --version` affiche la version du paquet."""
    with pytest.raises(SystemExit):
        main(["--version"])
    assert __version__ in capsys.readouterr().out
