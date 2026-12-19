"""Built-in default team building list and preset prizes."""

from lottery_system.models import (
    CHEN_QIXIAN,
    JIN_DUO,
    MA_JIAQI,
    LI_BIN,
)

DEFAULT_USERS: list[tuple[str, str]] = [
    ("Chen Qixian", "Technology Department"),
    ("Wu Jun", "Technology Department"),
    ("Feng Yu", "Technology Department"),
    ("Tang Rui", "Technology Department"),
    ("Jin Duo", "Product Department"),
    ("Shen Lu", "Product Department"),
    ("He Qing", "Product Department"),
    ("Lu Jie", "Product Department"),
    ("Ma Jiaqi", "Operations Department"),
    ("Qian Hui", "Operations Department"),
    ("Dong Bo", "Operations Department"),
    ("Li Bin", "Marketing Department"),
    ("Song Yi", "Marketing Department"),
    ("Zhao Kai", "Marketing Department"),
    ("Yan Fei", "Finance Department"),
    ("Ding Xin", "Finance Department"),
    ("Cao Min", "Finance Department"),
    ("Zhou Hao", "Cheng Ru Group"),
    ("Sun Ting", "Cheng Ru Group"),
    ("Xu Ning", "Cheng Ru Group"),
    ("Gao Peng", "Cheng Ru Group"),
    ("Han Xue", "Cheng Ru Group"),
]

# (prize name, quantity, associated lottery person)
DEFAULT_PRIZES: list[tuple[str, int, str | None]] = [
    ("Third Prize - Movie Tickets", 5, CHEN_QIXIAN),
    ("Second Prize - Shopping Cards", 3, JIN_DUO),
    ("First Prize - 1 Day Annual Leave", 1, MA_JIAQI),
]

# Lottery persons with special rules (kept here for reference by the CLI).
SPECIAL_DRAWERS: tuple[str, ...] = (CHEN_QIXIAN, JIN_DUO, MA_JIAQI, LI_BIN)
