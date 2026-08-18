"""The composability contract every subagent follows.

Every subagent module exposes a module-level `run(ctx, ...)` function. `ctx`
(AgentContext) is always the first argument and is the only thing subagents
use to reach external data/LLM access -- never a concrete provider class.
A few subagents take one extra explicit argument for an upstream result they
inherently depend on per the spec (10-Q risk deltas need the 10-K baseline;
the maturity-mismatch loop needs both earnings and sector output) -- that
dependency is a plain typed parameter, not a hidden import, so it stays easy
to test and swap in isolation.
"""
from typing import Protocol, TypeVar

from data_sources.base import AgentContext

T = TypeVar("T", covariant=True)


class SubAgent(Protocol[T]):
    def __call__(self, ctx: AgentContext) -> T:
        ...
