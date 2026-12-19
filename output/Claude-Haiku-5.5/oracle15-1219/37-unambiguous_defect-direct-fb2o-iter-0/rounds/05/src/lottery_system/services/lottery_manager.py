"""Lottery rule engine: eligibility filtering, special rules and fallback protection."""

import random

from lottery_system.models import (
    CHEN_QIXIAN,
    CHENG_RU_GROUP,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    Prize,
    User,
    normalize,
)

FALLBACK_TRIGGER_DRAWERS = (normalize(CHEN_QIXIAN), normalize(JIN_DUO))
FALLBACK_TARGET_DRAWER = normalize(MA_JIAQI)
RELAXED_DRAWER = normalize(LI_BIN)
CHENG_RU_KEY = normalize(CHENG_RU_GROUP)


def is_cheng_ru_member(user: User) -> bool:
    """Return True if the user belongs to the Cheng Ru group."""
    return normalize(user.department) == CHENG_RU_KEY


class LotteryManager:
    """Runs eligibility checks and random draws over a fixed participant list."""

    def __init__(self, users: list[User]) -> None:
        self.users: list[User] = list(users)
        # Results of the most recent rounds run by Chen Qixian / Jin Duo:
        # True means that round's winners contained a Cheng Ru group member.
        self.last_two_draw_results: list[bool] = []
        self._winner_names: set[str] = set()
        self._rng = random.Random()

    # ----- winner tracking -------------------------------------------------

    def has_won(self, user: User) -> bool:
        return normalize(user.name) in self._winner_names

    def mark_winner(self, user: User) -> None:
        key = normalize(user.name)
        if key in self._winner_names:
            raise ValueError(f"{user.name} has already won a prize")
        self._winner_names.add(key)

    # ----- rule engine -----------------------------------------------------

    def is_cheng_ru_fallback_active(self) -> bool:
        """Fallback is active when the last two results both contain no Cheng Ru member."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    @staticmethod
    def _drawer_key(prize: Prize) -> str:
        return normalize(prize.associated_drawer) if prize.associated_drawer else ""

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the users who may still win this prize."""
        available = [user for user in self.users if not self.has_won(user)]
        drawer = self._drawer_key(prize)

        # Special rule: Li Bin's prizes use relaxed filtering (only previous winners excluded).
        if drawer == RELAXED_DRAWER:
            return available

        # Fallback: Ma Jiaqi's pool is forced to Cheng Ru group members,
        # overriding the prize's avoidance groups.
        if drawer == FALLBACK_TARGET_DRAWER and self.is_cheng_ru_fallback_active():
            return [user for user in available if is_cheng_ru_member(user)]

        # Basic filtering: exclude previous winners and avoidance groups.
        avoid = {normalize(group) for group in prize.avoid_groups}
        return [user for user in available if normalize(user.department) not in avoid]

    def draw_one(self, prize: Prize) -> User | None:
        """Draw one eligible winner for the prize. Returns None if no candidate remains."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = self._rng.choice(pool)
        self.mark_winner(user)
        return user

    def record_round_result(self, prize: Prize, round_winners: list[User]) -> None:
        """Record the outcome of a finished round for the fallback mechanism."""
        if self._drawer_key(prize) not in FALLBACK_TRIGGER_DRAWERS:
            return
        contains_cheng_ru = any(is_cheng_ru_member(user) for user in round_winners)
        self.last_two_draw_results.append(contains_cheng_ru)
        self.last_two_draw_results = self.last_two_draw_results[-2:]

    def describe_rules(self, prize: Prize) -> str:
        """Human-readable description of the rules applied to a prize round."""
        rules = ["previous winners are excluded"]
        drawer = self._drawer_key(prize)
        if drawer == RELAXED_DRAWER:
            rules.append(
                "special rule for Li Bin: relaxed filtering, avoidance groups are not applied"
            )
        elif drawer == FALLBACK_TARGET_DRAWER and self.is_cheng_ru_fallback_active():
            rules.append(
                "Cheng Ru Group protection active: only Cheng Ru Group members are eligible "
                "(avoidance groups overridden)"
            )
        elif prize.avoid_groups:
            rules.append("avoidance groups excluded: " + ", ".join(prize.avoid_groups))
        if prize.associated_drawer:
            rules.append(f"lottery person: {prize.associated_drawer}")
        return "; ".join(rules)
