"""Path/import shim for oracle commands that import ``domain.*``."""

import importlib.abc
import importlib.util
import sys
import types
from pathlib import Path

_BACKEND = Path(__file__).resolve().parent.parent
_SRC = _BACKEND / 'src'
for path in (str(_SRC), str(_BACKEND)):
    if path not in sys.path:
        sys.path.append(path)

__path__ = [str(_SRC / 'domain')]

from src.domain import procurement as _procurement  # noqa: E402


def __getattr__(name):
    if hasattr(_procurement, name):
        return getattr(_procurement, name)
    import src.domain as domain_pkg
    return getattr(domain_pkg, name)


class _DomainAliasLoader(importlib.abc.Loader):
    def create_module(self, spec):
        module = types.ModuleType(spec.name)
        for key, value in vars(_procurement).items():
            if not key.startswith('__'):
                setattr(module, key, value)
        module.__getattr__ = lambda attr: __getattr__(attr)
        return module

    def exec_module(self, module):
        return None


class _TopLevelDomainFinder(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname == 'domain' or not fullname.startswith('domain.'):
            return None
        leaf = fullname.rsplit('.', 1)[-1]
        real = _SRC / 'domain' / f'{leaf}.py'
        if real.exists() or (_SRC / 'domain' / leaf).is_dir():
            return None
        return importlib.util.spec_from_loader(fullname, _DomainAliasLoader())


if not any(isinstance(finder, _TopLevelDomainFinder) for finder in sys.meta_path):
    sys.meta_path.append(_TopLevelDomainFinder())
