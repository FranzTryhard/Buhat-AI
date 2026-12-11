"""Agent adapter interfaces and implementations."""

from .fake import FakeAgentAdapter
from .opencode import OpenCodeAdapter
from .base import AgentAdapter, AgentResult

__all__ = ["AgentAdapter", "AgentResult", "FakeAgentAdapter", "OpenCodeAdapter"]