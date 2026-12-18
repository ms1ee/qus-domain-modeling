"""Lottery rule engine: filtering, special rules and fallback protection."""

from __future__ import annotations

import random

from lottery_system.models import Prize, User

RELAXED_DRAWER = "Li Bin"
PRECEDING_DRAWERS = ("Chen Qixian", "Jin Duo")
PROTECTED_DRAWER = "Ma Jiaqi"
CHENG_RU_GROUP = "Cheng Ru Group"


def _normalize(text: str) -> str:
    return " ".join(text.split()).casefold()


def is_cheng_ru_member(user: User) -> bool:
    """True if the user belongs to the Cheng Ru group."""
    return _normalize(user.department) == _normalize(CHENG_RU_GROUP)


def _is_drawer(prize: Prize, drawer_name: str) -> bool:
    return prize.associated_drawer is not None and _normalize(prize.associated_drawer) == _normalize(
        drawer_name
    )


def _is_preceding(prize: Prize) -> bool:
    return any(_is_drawer(prize, drawer) for drawer in PRECEDING_DRAWERS)


class LotteryManager:
    """Draws winners while enforcing the lottery rules.

    Rules:
    - Previous winners are never drawn again (regardless of prize type).
    - Members of the prize's avoidance groups are excluded.
    - Lottery person "Li Bin": relaxed rules, avoidance groups are waived.
    - Cheng Ru protection: each round of Chen Qixian / Jin Duo produces one result
      (True if the round contained a Cheng Ru member), stored in last_two_draw_results
      (the last two such rounds, updated live). If both are False when Ma Jiaqi's round
      starts, her whole round is limited to Cheng Ru members, overriding avoidance groups.
      The protection decision is taken when her round starts, and the history is cleared
      at that point so the cycle restarts.
    """

    HISTORY_SIZE = 2

    def __init__(self, users, rng: random.Random | None = None):
        self._users: list[User] = list(users)
        self._won_names: set[str] = set()
        self._rng = rng or random.Random()
        self.last_two_draw_results: list[bool] = []
        self._current_round_prize: str | None = None
        self._current_round_flag: bool = False
        self._ma_round_prize: str | None = None
        self._ma_round_protected: bool = False

    def _is_available(self, user: User) -> bool:
        return _normalize(user.name) not in self._won_names

    def _protection_active(self) -> bool:
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _ma_protected(self, prize: Prize) -> bool:
        if self._ma_round_prize == prize.name:
            return self._ma_round_protected
        return self._protection_active()

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        available = [u for u in self._users if self._is_available(u)]

        if _is_drawer(prize, RELAXED_DRAWER):
            return available

        if _is_drawer(prize, PROTECTED_DRAWER) and self._ma_protected(prize):
            return [u for u in available if is_cheng_ru_member(u)]

        avoid = {_normalize(group) for group in prize.avoid_groups}
        return [u for u in available if _normalize(u.department) not in avoid]

    def get_eligible_pool(self, prize: Prize) -> list[User]:
        """Public accessor for the eligible candidates of a prize."""
        return self._get_eligible_pool(prize)

    def draw_one(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no eligible candidate exists."""
        if _is_drawer(prize, PROTECTED_DRAWER) and self._ma_round_prize != prize.name:
            # First draw of Ma Jiaqi's round: lock the protection decision and restart the cycle.
            self._ma_round_prize = prize.name
            self._ma_round_protected = self._protection_active()
            self.last_two_draw_results.clear()

        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = self._rng.choice(pool)
        self._won_names.add(_normalize(winner.name))

        if _is_preceding(prize):
            cheng = is_cheng_ru_member(winner)
            if self._current_round_prize == prize.name and self.last_two_draw_results:
                # Same round: fold this winner into the round's result.
                self._current_round_flag = self._current_round_flag or cheng
                self.last_two_draw_results[-1] = self._current_round_flag
            else:
                # New round: start a new result entry.
                self._current_round_prize = prize.name
                self._current_round_flag = cheng
                self.last_two_draw_results.append(cheng)
                del self.last_two_draw_results[: -self.HISTORY_SIZE]
        return winner

    def finish_round(self, prize: Prize) -> None:
        """Optional hook called after each round. Ends the preceding-drawer round tracking."""
        if self._current_round_prize == prize.name:
            self._current_round_prize = None
            self._current_round_flag = False

    def describe_rules(self, prize: Prize) -> list[str]:
        """Human-readable description of the rules applied to a prize round."""
        rules = ["Previous winners are excluded (no one wins twice)."]
        if _is_drawer(prize, RELAXED_DRAWER):
            rules.append("Relaxed rules: avoidance groups are waived for this lottery person.")
        elif _is_drawer(prize, PROTECTED_DRAWER) and self._ma_protected(prize):
            rules.append(
                "Cheng Ru Group protection active: only Cheng Ru Group members are eligible "
                "(overrides avoidance groups)."
            )
        else:
            if prize.avoid_groups:
                rules.append("Avoided groups: " + ", ".join(prize.avoid_groups))
            else:
                rules.append("No avoided groups.")
        if prize.associated_drawer:
            rules.append(f"Lottery person: {prize.associated_drawer}")
        return rules
