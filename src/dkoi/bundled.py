from pathlib import Path

PACKAGE = Path(__file__).resolve().parent
# a wheel holds dkoi/examples; a source checkout keeps them at the top of the tree
_CHECKOUT = {"devices": PACKAGE.parents[1] / "schemas", "sut": PACKAGE.parents[1] / "examples" / "sut"}
_INSTALLED = {"devices": PACKAGE / "examples" / "schemas", "sut": PACKAGE / "examples" / "sut"}
NAMES = tuple(_INSTALLED)


def example_path(name: str = "devices") -> Path:
    """The folder of an example: devices, the six example devices, or sut, the system-under-test project."""
    if name not in _INSTALLED:
        raise KeyError(name)
    installed = _INSTALLED[name]
    return installed if installed.is_dir() else _CHECKOUT[name]
