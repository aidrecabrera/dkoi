import importlib
import importlib.abc
import importlib.machinery
import sys
import warnings
from types import ModuleType
from typing import Any, Callable, Sequence

_ALIASES: dict[str, str] = {}


class _AliasLoader(importlib.abc.Loader):
    def __init__(self, target: str) -> None:
        self._target = target

    def create_module(self, spec: importlib.machinery.ModuleSpec) -> ModuleType:  # noqa: ARG002
        return importlib.import_module(self._target)

    def exec_module(self, module: ModuleType) -> None:
        pass  # the target module ran when it was imported


class _AliasFinder(importlib.abc.MetaPathFinder):
    def find_spec(
        self,
        fullname: str,
        path: Sequence[str] | None,  # noqa: ARG002
        target: ModuleType | None = None,  # noqa: ARG002
    ) -> importlib.machinery.ModuleSpec | None:
        old, _, rest = fullname.partition(".")
        new = _ALIASES.get(old)
        if new is None or not rest:
            return None
        return importlib.machinery.ModuleSpec(fullname, _AliasLoader(f"{new}.{rest}"))


_FINDER = _AliasFinder()


def package_getattr(new: str) -> Callable[[str], Any]:

    def __getattr__(name: str) -> Any:
        return getattr(importlib.import_module(new), name)

    return __getattr__


def alias_package(old: str, new: str) -> None:
    """Make `old.X` import as `new.X` and warn once that `old` is deprecated."""
    _ALIASES[old] = new
    if _FINDER not in sys.meta_path:
        sys.meta_path.insert(0, _FINDER)
    warnings.warn(
        f"the '{old}' package is deprecated since dkoi 1.1; import '{new}' instead. It is removed in 2.0.",
        DeprecationWarning,
        stacklevel=3,
    )
