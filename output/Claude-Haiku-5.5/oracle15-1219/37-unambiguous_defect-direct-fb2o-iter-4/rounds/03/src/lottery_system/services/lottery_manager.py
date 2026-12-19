"""Lottery rule engine: eligibility filtering, special rules and fallback protection."""

import random

from lottery_system.models import (
    CHEN_QIXIAN,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    User,
    is_cheng_ru_member,
    normalize,
)
from lottery_system.services.result_manager import ResultManager


def _same_person(a: str | None, b: str | None) -> bool:
    return bool(a) and bool(b) and normalize(a) == normalize(b)


def describe_rules(prize) -> str:
    """Build a human-readable description of the rules applying to a prize round."""
    parts = ["Previous winners are excluded."]
    if prize.avoid_groups:
        parts.append(f"Avoidance groups excluded: {', '.join(prize.avoid_groups)}.")
    else:
        parts.append("No avoidance groups.")
    if _same_person(prize.associated_drawer, LI_BIN):
        parts.append("Relaxed rules (Li Bin): avoidance groups are not applied.")
    if _same_person(prize.associated_drawer, MA_JIAQI):
        parts.append(
            "Cheng Ru Group protection: if the last two rounds by Chen Qixian and "
            "Jin Duo both had no Cheng Ru Group winners, winners are limited to "
            "Cheng Ru Group members."
        )
    return " ".join(parts)


class LotteryManager:
    """Draws winners while enforcing all lottery rules."""

    PROTECTED_DRAWERS = (CHEN_QIXIAN, JIN_DUO)
    FALLBACK_DRAWER = MA_JIAQI
    RELAXED_DRAWER = LI_BIN

    def __init__(self, users, rng=None):
        self.users: list[User] = list(users)
        self.results = ResultManager()
        # Results of the last two rounds run by Chen Qixian / Jin Duo:
        # True if that round produced at least one Cheng Ru group member.
        self.last_two_draw_results: list[bool] = []
        self._winner_names: set[str] = set()
        self._round_winners: list[User] = []
        self._rng = rng or random.Random()

    def _cheng_ru_fallback_active(self) -> bool:
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _get_eligible_pool(self, prize) -> list[User]:
        """Return users who may win the given prize right now."""
        available = [user for user in self.users if user.name not in self._winner_names]

        # Anti-duplication and relaxed rules for Li Bin: previous winners still excluded,
        # but avoidance groups are not applied.
        if _same_person(prize.associated_drawer, self.RELAXED_DRAWER):
            return available

        # Cheng Ru group protection for Ma Jiaqi's draws.
        if _same_person(prize.associated_drawer, self.FALLBACK_DRAWER) and self._cheng_ru_fallback_active():
            protected = [user for user in available if is_cheng_ru_member(user)]
            if protected:
                return protected

        # Basic filtering: exclude avoidance groups.
        avoid = {normalize(group) for group in prize.avoid_groups}
        return [user for user in available if normalize(user.department) not in avoid]

    def start_round(self) -> None:
        """Begin tracking a new lottery round."""
        self._round_winners = []

    def draw_one(self, prize) -> User | None:
        """Draw one winner for the prize. Returns None if no eligible candidate exists."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = self._rng.choice(pool)
        self._winner_names.add(user.name)
        self._round_winners.append(user)
        self.results.add_winner(user, prize)
        return user

    def complete_round(self, prize) -> list[User]:
        """Finish the current round, update fallback state and return the round's winners."""
        winners = list(self._round_winners)
        if any(_same_person(prize.associated_drawer, drawer) for drawer in self.PROTECTED_DRAWERS):
            self.last_two_draw_results.append(any(is_cheng_ru_member(u) for u in winners))
            del self.last_two_draw_results[:-2]
        self._round_winners = []
        return winners
