from importlib.metadata import distribution
from pathlib import Path

import mae


def test_installed_package_matches_distribution():
    installed = distribution("mae")
    assert mae.__version__ == installed.version
    installed_path = installed.locate_file("mae/__init__.py").resolve()
    assert Path(mae.__file__).resolve() == installed_path
