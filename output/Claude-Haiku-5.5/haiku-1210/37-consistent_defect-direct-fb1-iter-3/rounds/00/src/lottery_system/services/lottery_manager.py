import random

from lottery_system.constants import (
    CHEN_QIXIAN,
    CHENG_RU_GROUP,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
)
from lottery_system.services.result_manager import ResultManager, Winner


def _norm(text) -> str:
    return (text or "").strip().casefold()


class LotteryManager:
    """Applies the lottery rule engine to draw winners for each prize."""

    def __init__(self, users, result_manager=None, rng=None):
        self.users = list(users)
        self.result_manager = result_manager if result_manager is not None else ResultManager()
        # Results of the last two Chen Qixian / Jin Duo rounds:
        # True if that round produced at least one Cheng Ru Group winner.
        self.last_two_draw_results: list[bool] = []
        self._rng = rng if rng is not None else random.Random()

    def _is_cheng_ru_protection_active(self) -> bool:
        return len(self.last_two_draw_results) >= 2 and not any(self.last_two_draw_results[-2:])

    def _get_eligible_pool(self, prize):
        candidates = [u for u in self.users if not self.result_manager.has_won(u)]
        drawer = _norm(prize.associated_drawer)

        # Special rule: Li Bin only filters previous winners.
        if drawer == _norm(LI_BIN):
            return candidates

        # Fallback rule: Ma Jiaqi is limited to Cheng Ru Group members when
        # neither Chen Qixian nor Jin Duo drew any Cheng Ru Group member.
        if drawer == _norm(MA_JIAQI) and self._is_cheng_ru_protection_active():
            protected = [u for u in candidates if _norm(u.department) == _norm(CHENG_RU_GROUP)]
            if protected:
                return protected

        # Avoidance groups: their members are drawn only after all other members.
        avoid = {_norm(group) for group in prize.avoid_groups}
        primary = [u for u in candidates if _norm(u.department) not in avoid]
        if primary:
            return primary
        return [u for u in candidates if _norm(u.department) in avoid]

    def draw_one(self, prize) -> Winner | None:
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = self._rng.choice(pool)
        return self.result_manager.add_winner(user, prize)

    def finish_round(self, prize, winners) -> None:
        """Update fallback tracking once a round has ended."""
        drawer = _norm(prize.associated_drawer)
        if drawer in (_norm(CHEN_QIXIAN), _norm(JIN_DUO)):
            has_cheng_ru = any(_norm(u.department) == _norm(CHENG_RU_GROUP) for u in winners)
            self.last_two_draw_results = (self.last_two_draw_results + [has_cheng_ru])[-2:]

    def describe_rules(self, prize) -> str:
        drawer = (prize.associated_drawer or "").strip()
        rules = [f"Lottery person: {drawer}" if drawer else "Lottery person: not specified"]
        rules.append("previous winners excluded")
        if _norm(drawer) == _norm(LI_BIN):
            rules.append("avoidance groups not applied (special rule)")
        else:
            if prize.avoid_groups:
                rules.append(
                    "avoidance groups " + ", ".join(prize.avoid_groups)
                    + " drawn after other members"
                )
            if _norm(drawer) == _norm(MA_JIAQI) and self._is_cheng_ru_protection_active():
                rules.append(f"{CHENG_RU_GROUP} protection active: only its members are eligible")
        return "; ".join(rules)
