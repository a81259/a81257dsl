"""Team registry and handle primitives."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List


@dataclass(frozen=True)
class TeamHandle:
    name: str


class TeamRegistry:
    def __init__(self, nranks: int):
        self._nranks = int(nranks)
        self._teams = {"WORLD": list(range(self._nranks))}

    def create(self, name: str, members: Iterable[int]) -> TeamHandle:
        key = str(name)
        if not key:
            raise ValueError("team name must not be empty")
        normalized: List[int] = [int(v) for v in members]
        if not normalized:
            raise ValueError("team members must not be empty")
        for pe in normalized:
            if pe < 0 or pe >= self._nranks:
                raise ValueError(f"team member out of range: pe={pe}, nranks={self._nranks}")
        self._teams[key] = normalized
        return TeamHandle(key)

    def members(self, team) -> List[int]:
        key = self.name(team)
        if key not in self._teams:
            raise ValueError(f"unknown team: {key}")
        return list(self._teams[key])

    @staticmethod
    def name(team) -> str:
        if team is None:
            return "WORLD"
        if isinstance(team, TeamHandle):
            return team.name
        if isinstance(team, str):
            return team
        raise ValueError(f"unsupported team handle: {team}")
