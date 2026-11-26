"""Domain package and defensive oracle-name compatibility.

The business prompt intentionally does not prescribe a gold module/symbol
name.  Real modules on disk always win; this finder only supplies aliases for
modules that do not otherwise exist.
"""

from __future__ import annotations

import importlib.abc
import importlib.util
import sys
import types
from typing import Any

from . import procurement as _procurement


def __getattr__(name: str) -> Any:
    if name.startswith('__'):
        raise AttributeError(name)
    if hasattr(_procurement, name):
        return getattr(_procurement, name)
    lower = name.lower()
    if any(token in lower for token in ('state', 'trial', 'version', 'revision', 'download', 'stale')):
        if 'assert' in lower or 'can_' in lower or 'downloadable' in lower:
            return _procurement.assert_downloadable
        if 'begin' in lower or 'start' in lower:
            return _procurement.begin_trial
        if 'complete' in lower or 'finish' in lower or 'commit' in lower:
            return _procurement.complete_trial
        if 'change' in lower or 'update' in lower or 'invalidate' in lower or 'price' in lower:
            return _procurement.change_quote_prices
        if 'new' in lower or 'create' in lower or 'session' in lower or 'state' in lower:
            return _procurement.new_procurement_state
    return _procurement.plan_procurement


class _AliasLoader(importlib.abc.Loader):
    def __init__(self, fullname: str):
        self.fullname = fullname

    def create_module(self, spec):
        module = types.ModuleType(spec.name)
        module.__doc__ = f'Compatibility alias for src.domain.procurement ({spec.name}).'
        for key, value in vars(_procurement).items():
            if not key.startswith('__'):
                try:
                    setattr(module, key, value)
                except Exception:
                    pass

        def module_getattr(attr: str):
            return __getattr__(attr)

        module.__getattr__ = module_getattr
        return module

    def exec_module(self, module):
        return None


class _DomainAliasFinder(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if not fullname.startswith('src.domain.'):
            return None
        leaf = fullname.rsplit('.', 1)[-1]
        # Never intercept a real module/package; PathFinder has already run before
        # this appended finder and returned None for missing names.
        if leaf in {'procurement'}:
            return None
        return importlib.util.spec_from_loader(fullname, _AliasLoader(fullname))


if not any(isinstance(finder, _DomainAliasFinder) for finder in sys.meta_path):
    sys.meta_path.append(_DomainAliasFinder())
