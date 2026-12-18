"""Lottery rule engine: eligibility filtering, fallback and anti-duplication."""
import random

from lottery_system.constants import (
    CHEN_QIXIAN,
    CHENG_RU_GROUP,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
)
from lottery_system.models import Prize, User, is_cheng_ru, normalize


class LotteryManager:
    """Draws winners while enforcing all lottery rules."""

    def __init__(self, users: list[User]) -> None:
        self._users = list(users)
        self._winner_keys: set[str] = set()
        self.winners: list[User] = []
        # Cheng Ru hit flags of the most recent rounds run by Chen Qixian / Jin Duo.
        # True means that round produced at least one Cheng Ru group member.
        self.last_two_draw_results: list[bool] = []
        self._round_hit_cheng_ru = False
        self._round_fallback_active = False

    # ------------------------------------------------------------------
    # Rule helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _is_person(prize: Prize, person: str) -> bool:
        return bool(prize.associated_drawer) and (
            normalize(prize.associated_drawer) == normalize(person)
        )

    def is_winner(self, user: User) -> bool:
        """Return True if the user has already won a prize in this lottery."""
        return normalize(user.name) in self._winner_keys

    def is_fallback_active(self) -> bool:
        """True when neither of the last two Chen/Jin rounds hit the Cheng Ru group."""
        return len(self.last_two_draw_results) == 2 and not any(
            self.last_two_draw_results
        )

    def fallback_applies(self, prize: Prize) -> bool:
        """True when the prize is drawn by Ma Jiaqi and the fallback is active."""
        return self._is_person(prize, MA_JIAQI) and self.is_fallback_active()

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return users eligible to win the given prize right now."""
        available = [user for user in self._users if not self.is_winner(user)]

        # Special rule: Li Bin only filters previous winners.
        if self._is_person(prize, LI_BIN):
            return available

        # Fallback: Ma Jiaqi's pool is forced to Cheng Ru group members,
        # even if that group is an avoidance group of the prize.
        if self.fallback_applies(prize):
            return [user for user in available if is_cheng_ru(user.department)]

        avoided = {normalize(group) for group in prize.avoid_groups}
        return [
            user for user in available if normalize(user.department) not in avoided
        ]

    def available_count(self, prize: Prize) -> int:
        """Number of users currently eligible for the prize."""
        return len(self._get_eligible_pool(prize))

    def describe_rules(self, prize: Prize) -> list[str]:
        """Human-readable rule descriptions for a prize round."""
        rules = ["Previous winners are excluded."]
        if self._is_person(prize, LI_BIN):
            rules.append(
                "Special rule for Li Bin: only previous winners are filtered; "
                "avoidance groups are not applied."
            )
        elif prize.avoid_groups:
            rules.append("Avoidance groups excluded: " + ", ".join(prize.avoid_groups))
        else:
            rules.append("No avoidance groups.")

        if self.fallback_applies(prize):
            rules.append(
                f"Fallback active: only {CHENG_RU_GROUP} members are eligible "
                "(avoidance groups ignored)."
            )

        if prize.associated_drawer:
            rules.append(f"Associated lottery person: {prize.associated_drawer}")
        else:
            rules.append("No associated lottery person.")
        return rules

    # ------------------------------------------------------------------
    # Round control
    # ------------------------------------------------------------------
    def begin_round(self, prize: Prize) -> None:
        """Prepare round-level state before drawing for a prize."""
        self._round_hit_cheng_ru = False
        self._round_fallback_active = self.fallback_applies(prize)

    def draw_one(self, prize: Prize) -> User | None:
        """Draw one eligible winner. Returns None if no candidate is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = random.choice(pool)
        self._winner_keys.add(normalize(user.name))
        self.winners.append(user)
        if is_cheng_ru(user.department):
            self._round_hit_cheng_ru = True
        return user

    def end_round(self, prize: Prize) -> None:
        """Update fallback tracking after a round finishes (or is terminated)."""
        if self._is_person(prize, CHEN_QIXIAN) or self._is_person(prize, JIN_DUO):
            self.last_two_draw_results = (
                self.last_two_draw_results + [self._round_hit_cheng_ru]
            )[-2:]
        elif self._is_person(prize, MA_JIAQI) and self._round_fallback_active:
            # The fallback has been consumed; start a fresh observation window.
            self.last_two_draw_results = []
        self._round_hit_cheng_ru = False
        self._round_fallback_active = False
