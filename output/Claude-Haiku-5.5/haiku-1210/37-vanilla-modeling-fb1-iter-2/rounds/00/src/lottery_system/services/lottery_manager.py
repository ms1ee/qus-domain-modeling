"""Lottery rule engine and draw execution."""

import random

from lottery_system.config import CHEN_QIXIAN, CHENG_RU_GROUP, JIN_DUO, LI_BIN, MA_JIAQI
from lottery_system.models import Prize, User, normalize_text


class LotteryManager:
    """Applies lottery rules and draws winners without repetition."""

    def __init__(self, users: list[User]) -> None:
        self._users: list[User] = list(users)
        self._winner_keys: set[str] = set()
        # Results (True = contained Cheng Ru group member) of the most recent
        # draws made by Chen Qixian / Jin Duo, keeping at most two entries.
        self.last_two_draw_results: list[bool] = []
        self._rng = random.Random()

    @staticmethod
    def _is_person(drawer: str | None, target: str) -> bool:
        return drawer is not None and normalize_text(drawer) == normalize_text(target)

    @staticmethod
    def _is_cheng_ru(user: User) -> bool:
        return normalize_text(user.department) == normalize_text(CHENG_RU_GROUP)

    def _is_fallback_active(self) -> bool:
        return len(self.last_two_draw_results) >= 2 and not any(self.last_two_draw_results[-2:])

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        pool = [u for u in self._users if normalize_text(u.name) not in self._winner_keys]
        drawer = prize.associated_drawer

        # Special rule: Li Bin only filters previous winners.
        if self._is_person(drawer, LI_BIN):
            return pool

        # Fallback rule: Ma Jiaqi's pool is forced to Cheng Ru group members
        # when neither of the last two Chen/Jin results contained one.
        if self._is_person(drawer, MA_JIAQI) and self._is_fallback_active():
            return [u for u in pool if self._is_cheng_ru(u)]

        # Basic rule: exclude avoidance groups.
        avoid = {normalize_text(g) for g in prize.avoid_groups}
        return [u for u in pool if normalize_text(u.department) not in avoid]

    def describe_rule(self, prize: Prize) -> str:
        drawer = prize.associated_drawer
        if self._is_person(drawer, LI_BIN):
            return "Special rule (Li Bin): only previous winners are excluded; avoidance groups are not applied."
        if self._is_person(drawer, MA_JIAQI) and self._is_fallback_active():
            return (
                f"Fallback rule (Cheng Ru group protection) active: only {CHENG_RU_GROUP} members "
                "are eligible; previous winners are excluded."
            )
        avoid = ", ".join(prize.avoid_groups) if prize.avoid_groups else "None"
        person = drawer if drawer else "None"
        text = f"Previous winners and avoidance groups ({avoid}) are excluded; lottery person: {person}."
        if self._is_person(drawer, MA_JIAQI):
            text += (
                f" Cheng Ru group protection applies if the last two results of "
                f"{CHEN_QIXIAN} and {JIN_DUO} contain no {CHENG_RU_GROUP} member."
            )
        return text

    def draw(self, prize: Prize) -> User | None:
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = self._rng.choice(pool)
        self._winner_keys.add(normalize_text(winner.name))

        drawer = prize.associated_drawer
        if self._is_person(drawer, CHEN_QIXIAN) or self._is_person(drawer, JIN_DUO):
            self.last_two_draw_results = (self.last_two_draw_results + [self._is_cheng_ru(winner)])[-2:]
        return winner
