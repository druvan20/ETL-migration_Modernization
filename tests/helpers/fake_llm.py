from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class FakeLLMResponse:
    content: Any


class FakeLLM:
    def __init__(self, *responses: Any, wrap_content: bool = False) -> None:
        self.responses = list(responses)
        self.wrap_content = wrap_content
        self.prompts: list[Any] = []

    @property
    def call_count(self) -> int:
        return len(self.prompts)

    def invoke(self, prompt: Any) -> Any:
        self.prompts.append(prompt)
        response = self.responses.pop(0) if self.responses else ""
        return FakeLLMResponse(response) if self.wrap_content else response

    async def ainvoke(self, prompt: Any) -> Any:
        return self.invoke(prompt)