from __future__ import annotations

from typing import Any


class FakeCompiledGraph:
    def __init__(self, result: Any = None, error: Exception | None = None) -> None:
        self.result = result
        self.error = error
        self.calls: list[Any] = []

    @property
    def call_count(self) -> int:
        return len(self.calls)

    def invoke(self, state: Any, *args: Any, **kwargs: Any) -> Any:
        self.calls.append({"state": state, "args": args, "kwargs": kwargs})
        if self.error:
            raise self.error
        return self.result if self.result is not None else state

    async def ainvoke(self, state: Any, *args: Any, **kwargs: Any) -> Any:
        return self.invoke(state, *args, **kwargs)