"""Lottery rule engine: eligibility pools, special rules and fallback protection."""

import random

from lottery_system import config
from lottery_system.models import Prize, User


def _norm(text) -> str:
    """Normalize a name or group for tolerant comparison (case and whitespace insensitive)."""
    return "".join(str(text or "").lower().split())


_CHENG_RU_KEY = _norm(config.CHENG_RU_GROUP)  # "chengrugroup"
_CHENG_RU_CORE = "chengru"


def _is_same(a, b) -> bool:
    return _norm(a) == _norm(b)


class LotteryManager:
    """Performs draws while enforcing all lottery rules."""

    def __init__(self, users):
        self.users: list[User] = list(users)
        self.winners: list[User] = []
        self._winner_names: set[str] = set()
        # Per-person-round results for Chen Qixian / Jin Duo, in draw order:
        # each entry is (prize name, whether the round's winners contained a Cheng Ru Group member).
        self._person_rounds: list[tuple[str, bool]] = []
        # Results of the last two consecutive Chen Qixian / Jin Duo rounds.
        self.last_two_draw_results: list[bool] = []

    # ----- helpers -----

    def _is_winner(self, user: User) -> bool:
        return _norm(user.name) in self._winner_names

    @staticmethod
    def _is_cheng_ru(user: User) -> bool:
        return _CHENG_RU_CORE in _norm(user.department)

    @staticmethod
    def _is_drawer(prize: Prize, person: str) -> bool:
        return prize.associated_drawer is not None and _is_same(prize.associated_drawer, person)

    def _fallback_active(self) -> bool:
        """True when the last two consecutive Chen/Jin person results contain no Cheng Ru member."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def is_fallback_active(self, prize: Prize) -> bool:
        """Whether the Cheng Ru fallback restricts this prize's pool."""
        if not self._is_drawer(prize, config.MA_JIAQI):
            return False
        return self._fallback_active()

    # ----- rule engine -----

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the users who may win the given prize right now."""
        pool = [u for u in self.users if not self._is_winner(u)]

        # Special rule: Li Bin only excludes previous winners.
        if self._is_drawer(prize, config.LI_BIN):
            return pool

        # Fallback: Ma Jiaqi's pool is forced to Cheng Ru Group members,
        # overriding avoidance groups.
        if self._is_drawer(prize, config.MA_JIAQI) and self._fallback_active():
            cheng_ru = [u for u in pool if self._is_cheng_ru(u)]
            if cheng_ru:
                return cheng_ru

        # Default: exclude previous winners and avoidance groups.
        avoid = {_norm(g) for g in prize.avoid_groups}
        return [u for u in pool if _norm(u.department) not in avoid]

    def _record(self, winner: User, prize: Prize) -> None:
        self.winners.append(winner)
        self._winner_names.add(_norm(winner.name))

        if self._is_drawer(prize, config.CHEN_QIXIAN) or self._is_drawer(prize, config.JIN_DUO):
            cheng_in_round = self._is_cheng_ru(winner)
            if self._person_rounds and self._person_rounds[-1][0] == prize.name:
                # Same person's round: the round result is true if any winner is Cheng Ru.
                prev_name, prev_flag = self._person_rounds[-1]
                self._person_rounds[-1] = (prev_name, prev_flag or cheng_in_round)
            else:
                self._person_rounds.append((prize.name, cheng_in_round))
            self.last_two_draw_results = [flag for _, flag in self._person_rounds[-2:]]

    def draw_one(self, prize: Prize) -> User | None:
        """Draw a single winner for the prize. Returns None if no eligible candidate exists."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = random.choice(pool)
        self._record(winner, prize)
        return winner

    def describe_rules(self, prize: Prize) -> str:
        """Human-readable description of the rules applied to a prize."""
        parts: list[str] = []
        if prize.associated_drawer:
            parts.append(f"lottery person: {prize.associated_drawer}")

        if self._is_drawer(prize, config.LI_BIN):
            parts.append("special rule: only previous winners are excluded, avoidance groups not applied")
            return "; ".join(parts)

        parts.append("previous winners are excluded")
        if prize.avoid_groups:
            parts.append("avoid groups: " + ", ".join(prize.avoid_groups))
        if self._is_drawer(prize, config.MA_JIAQI):
            status = "ACTIVE" if self._fallback_active() else "inactive"
            parts.append(
                f"Cheng Ru Group protection ({status}): if the last two Chen Qixian/Jin Duo "
                "lottery results contain no Cheng Ru Group member, the pool is limited to Cheng Ru Group members"
            )
        return "; ".join(parts)
