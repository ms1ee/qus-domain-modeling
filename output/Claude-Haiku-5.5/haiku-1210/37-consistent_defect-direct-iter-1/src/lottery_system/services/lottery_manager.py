"""Lottery rule engine: eligibility filtering, special rules and fallback protection."""

import random

from ..config import CHEN_QIXIAN, CHENG_RU_GROUP, JIN_DUO, LI_BIN, MA_JIAQI
from ..models import Prize, User


def _norm(text: str | None) -> str:
    return " ".join((text or "").split()).casefold()


def _is_person(drawer: str | None, target: str) -> bool:
    return drawer is not None and _norm(drawer) == _norm(target)


class LotteryManager:
    """Draws winners for prizes while enforcing the lottery rules.

    Rules:
    - Previous winners are always excluded (anti-duplication).
    - Special person Li Bin: only previous winners are excluded; avoid groups ignored.
    - Other prizes: members of avoid groups stay eligible but are drawn only after
      all other eligible members.
    - Cheng Ru group protection: if the last two draws by Chen Qixian and Jin Duo
      both contained no Cheng Ru Group member, Ma Jiaqi's prize pool is forcibly
      limited to Cheng Ru Group members (regardless of avoid groups).
    """

    def __init__(self, users: list[User], rng: random.Random | None = None) -> None:
        self._users = list(users)
        self._winner_keys: set[str] = set()
        self._winners: list[User] = []
        self._rng = rng or random.Random()
        # Results (True = winner belonged to Cheng Ru Group) of the last two draws
        # performed by Chen Qixian or Jin Duo.
        self.last_two_draw_results: list[bool] = []

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
    @property
    def winners(self) -> list[User]:
        return list(self._winners)

    def is_winner(self, user: User) -> bool:
        return _norm(user.name) in self._winner_keys

    def get_eligible_pool(self, prize: Prize) -> list[User]:
        return self._get_eligible_pool(prize)

    def get_rule_description(self, prize: Prize) -> str:
        drawer = prize.associated_drawer
        if self._is_fallback_active(prize):
            return (
                "Cheng Ru Group protection is active: only Cheng Ru Group members "
                "who have not won yet are eligible."
            )
        if _is_person(drawer, LI_BIN):
            return (
                "Special rule (Li Bin): only previous winners are excluded; "
                "avoid groups do not apply."
            )
        if prize.avoid_groups:
            groups = ", ".join(prize.avoid_groups)
            return (
                f"Avoid groups [{groups}]: members remain eligible but are drawn "
                "only after all other members."
            )
        return "Standard rule: previous winners are excluded."

    def draw(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no one is eligible."""
        primary, secondary = self._split_pool(prize)
        if primary:
            chosen = self._rng.choice(primary)
        elif secondary:
            chosen = self._rng.choice(secondary)
        else:
            return None
        self._record(chosen, prize)
        return chosen

    # ------------------------------------------------------------------ #
    # Internal helpers
    # ------------------------------------------------------------------ #
    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """All currently eligible users, ordered: preferred members first,
        then avoid-group members."""
        primary, secondary = self._split_pool(prize)
        return primary + secondary

    def _split_pool(self, prize: Prize) -> tuple[list[User], list[User]]:
        """Return (primary pool, deferred pool). Deferred is drawn only when
        the primary pool is empty."""
        available = [user for user in self._users if not self.is_winner(user)]

        if self._is_fallback_active(prize):
            cheng_ru = [user for user in available if self._is_cheng_ru(user)]
            return cheng_ru, []

        if _is_person(prize.associated_drawer, LI_BIN) or not prize.avoid_groups:
            return available, []

        avoid = {_norm(group) for group in prize.avoid_groups}
        primary = [user for user in available if _norm(user.department) not in avoid]
        deferred = [user for user in available if _norm(user.department) in avoid]
        return primary, deferred

    def _is_fallback_active(self, prize: Prize) -> bool:
        if not _is_person(prize.associated_drawer, MA_JIAQI):
            return False
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _is_cheng_ru(self, user: User) -> bool:
        return _norm(user.department) == _norm(CHENG_RU_GROUP)

    def _record(self, user: User, prize: Prize) -> None:
        self._winner_keys.add(_norm(user.name))
        self._winners.append(user)
        drawer = prize.associated_drawer
        if _is_person(drawer, CHEN_QIXIAN) or _is_person(drawer, JIN_DUO):
            self.last_two_draw_results.append(self._is_cheng_ru(user))
            self.last_two_draw_results = self.last_two_draw_results[-2:]
