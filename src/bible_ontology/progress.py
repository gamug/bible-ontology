"""Progress bars for every conversion stage (adr-026).

`track` wraps what a stage loops over. When bars are off, which is how the tests run and what a log file
gets, it returns the iterable itself, so nothing is printed and nothing written changes. The bars go to
stderr only.
"""

from __future__ import annotations

import sys
from collections.abc import Iterable, Iterator

from tqdm import tqdm

_STATE = {"bars": False}


def enable(on: bool = True) -> None:
    """Turn the bars on or off for everything that runs after this call."""
    _STATE["bars"] = on


def enabled() -> bool:
    return _STATE["bars"]


def _bar(**kwargs) -> tqdm:
    return tqdm(file=sys.stderr, dynamic_ncols=True, mininterval=0.5, **kwargs)


def track[T](items: Iterable[T], desc: str, unit: str = "row") -> Iterable[T] | Iterator[T]:
    """Yield the items one by one under a bar named `desc`; with the bars off, return `items` unchanged."""
    if not _STATE["bars"]:
        return items
    try:
        total = len(items)  # type: ignore[arg-type]
    except TypeError:
        total = None
    return _bar(iterable=items, desc=desc, total=total, unit=unit)


class ChunkBar:
    """The bar of the shape check: it is told where the run stands, after each chunk (see `checking.Progress`)."""

    def __init__(self, desc: str = "[3/4] shape check") -> None:
        self._desc = desc
        self._bar: tqdm | None = None

    def __call__(self, state) -> None:
        if self._bar is None:
            self._bar = _bar(total=state.chunks, desc=self._desc, unit="chunk", initial=state.done)
        bar = self._bar
        bar.n = state.done
        bar.set_postfix(warnings=state.warnings, violations=state.violations, reused=state.reused, refresh=False)
        bar.refresh()
        if state.done >= state.chunks:
            self.close()

    def close(self) -> None:
        if self._bar is not None:
            self._bar.close()
            self._bar = None
