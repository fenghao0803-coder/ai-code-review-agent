from __future__ import annotations

from abc import ABC, abstractmethod

from ai_code_review_agent.config import AgentConfig
from ai_code_review_agent.models import Finding, ReviewContext


class Scanner(ABC):
    def __init__(self, config: AgentConfig) -> None:
        self.config = config

    @abstractmethod
    def scan(self, context: ReviewContext) -> list[Finding]:
        raise NotImplementedError
