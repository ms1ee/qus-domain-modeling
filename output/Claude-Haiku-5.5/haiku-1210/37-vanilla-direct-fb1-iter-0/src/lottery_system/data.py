"""Built-in data and shared constants."""

from __future__ import annotations

CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
LI_BIN = "Li Bin"
CHENG_RU_GROUP = "Cheng Ru Group"

# Lottery persons whose round results feed the Cheng Ru group fallback check.
FALLBACK_DRAWERS: tuple[str, ...] = (CHEN_QIXIAN, JIN_DUO)
# Lottery person whose prize pool is limited by the fallback mechanism.
FALLBACK_TARGET = MA_JIAQI

DEFAULT_USER_LINES = """\
Chen Qixian,Technology Department
Jin Duo,Product Department
Ma Jiaqi,Marketing Department
Li Bin,Human Resources Department
Zhang San,Technology Department
Li Si,Technology Department
Wang Wu,Product Department
Zhao Liu,Product Department
Sun Qi,Finance Department
Zhou Ba,Finance Department
Wu Jiu,Marketing Department
Zheng Shi,Marketing Department
Feng Yi,Human Resources Department
Chu Er,Administration Department
Wei San,Administration Department
Shen Si,Cheng Ru Group
Han Wu,Cheng Ru Group
Yang Liu,Cheng Ru Group
Zhu Qi,Cheng Ru Group
Qin Ba,Cheng Ru Group
Xu Jiu,Customer Service Department
He Shi,Customer Service Department
Lv Yi,Customer Service Department
Gao Er,Technology Department
"""

DEFAULT_PRIZES: list[dict] = [
    {
        "name": "Third Prize - Movie Tickets",
        "quantity": 5,
        "avoid_groups": [],
        "associated_drawer": CHEN_QIXIAN,
    },
    {
        "name": "Second Prize - Shopping Cards",
        "quantity": 3,
        "avoid_groups": [],
        "associated_drawer": JIN_DUO,
    },
    {
        "name": "First Prize - 1 Day Annual Leave",
        "quantity": 1,
        "avoid_groups": [],
        "associated_drawer": MA_JIAQI,
    },
]
