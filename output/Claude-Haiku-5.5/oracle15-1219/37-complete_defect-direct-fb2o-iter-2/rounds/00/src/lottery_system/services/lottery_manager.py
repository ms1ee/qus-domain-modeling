"""Lottery rule engine: eligibility pools, special rules and fallback protection."""

import random

from lottery_system import config
from lottery_system.models import Prize, User


class LotteryManager:
    """Performs draws while enforcing all lottery rules."""

    def __init__(self, users):
        self.users: list[User] = list(users)
        self.winners: list[User] = []
        self._winner_names: set[str] = set()
        # Whether each of the last two Chen Qixian / Jin Duo winners belonged to Cheng Ru Group.
        self.last_two_draw_results: list[bool] = []
        # Fallback decision per Ma Jiaqi prize (decided when that prize starts drawing).
        self._fallback_decisions: dict[str, bool] = {}

    # ----- helpers -----

    def _is_winner(self, user: User) -> bool:
        return user.name in self._winner_names

    @staticmethod
    def _is_cheng_ru(user: User) -> bool:
        return user.department == config.CHENG_RU_GROUP

    def _fallback_active(self) -> bool:
        """True when the last two consecutive Chen/Jin results contain no Cheng Ru member."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def is_fallback_active(self, prize: Prize) -> bool:
        """Whether the Cheng Ru fallback restricts this prize's pool."""
        if prize.associated_drawer != config.MA_JIAQI:
            return False
        return self._fallback_decisions.get(prize.name, self._fallback_active())

    # ----- rule engine -----

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the users who may win the given prize right now."""
        pool = [u for u in self.users if not self._is_winner(u)]
        drawer = prize.associated_drawer

        # Special rule: Li Bin only excludes previous winners.
        if drawer == config.LI_BIN:
            return pool

        # Fallback: Ma Jiaqi's pool is forced to Cheng Ru Group members,
        # overriding avoidance groups.
        if drawer == config.MA_JIAQI and self.is_fallback_active(prize):
            cheng_ru = [u for u in pool if self._is_cheng_ru(u)]
            if cheng_ru:
                return cheng_ru

        # Default: exclude previous winners and avoidance groups.
        return [u for u in pool if u.department not in prize.avoid_groups]

    def _record(self, winner: User, prize: Prize) -> None:
        self.winners.append(winner)
        self._winner_names.add(winner.name)

        drawer = prize.associated_drawer
        if drawer in (config.CHEN_QIXIAN, config.JIN_DUO):
            self.last_two_draw_results.append(self._is_cheng_ru(winner))
            del self.last_two_draw_results[:-2]

    def draw_one(self, prize: Prize) -> User | None:
        """Draw a single winner for the prize. Returns None if no eligible candidate exists."""
        if prize.associated_drawer == config.MA_JIAQI and prize.name not in self._fallback_decisions:
            # Decide the fallback once when Ma Jiaqi's prize starts, then consume the window.
            self._fallback_decisions[prize.name] = self._fallback_active()
            self.last_two_draw_results.clear()

        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = random.choice(pool)
        self._record(winner, prize)
        return winner

    def describe_rules(self, prize: Prize) -> str:
        """Human-readable description of the rules applied to a prize."""
        drawer = prize.associated_drawer
        parts: list[str] = []
        if drawer:
            parts.append(f"lottery person: {drawer}")

        if drawer == config.LI_BIN:
            parts.append("special rule: only previous winners are excluded, avoidance groups not applied")
            return "; ".join(parts)

        parts.append("previous winners are excluded")
        if prize.avoid_groups:
            parts.append("avoid groups: " + ", ".join(prize.avoid_groups))
        if drawer == config.MA_JIAQI:
            status = "ACTIVE" if self.is_fallback_active(prize) else "inactive"
            parts.append(
                f"Cheng Ru Group protection ({status}): if the last two Chen Qixian/Jin Duo "
                "winners were not Cheng Ru Group members, the pool is limited to Cheng Ru Group members"
            )
        return "; ".join(parts)
