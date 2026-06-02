from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RollPlan:
    single_rolls: int
    ten_rolls: int


class RollPlanner:
    @staticmethod
    def plan(key_count: int) -> RollPlan:
        if key_count < 0:
            raise ValueError("key_count must be non-negative")
        return RollPlan(single_rolls=key_count % 10, ten_rolls=key_count // 10)
