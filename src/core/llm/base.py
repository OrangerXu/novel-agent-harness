from abc import ABC, abstractmethod
from typing import AsyncGenerator, Optional


class LLMClient(ABC):
    @abstractmethod
    async def generate(self, prompt: str, system_prompt: Optional[str] = None, max_tokens: int = 2000, temperature: float = 0.7) -> str:
        pass

    @abstractmethod
    async def generate_json(self, prompt: str, system_prompt: Optional[str] = None, max_tokens: int = 4000) -> dict:
        pass

    @abstractmethod
    async def stream_generate(self, prompt: str, system_prompt: Optional[str] = None, max_tokens: int = 2000) -> AsyncGenerator[str, None]:
        pass
