"""Built-in default data: team building participant list and preset prizes."""
from __future__ import annotations

# Each line: "Name,Department Group"
DEFAULT_LIST_TEXT = """\
Zhang San,Technology Department
Li Si,Product Department
Wang Wu,Marketing Department
Zhao Liu,Finance Department
Sun Qi,Human Resources Department
Zhou Ba,Technology Department
Wu Jiu,Cheng Ru Group
Zheng Shi,Cheng Ru Group
Chen Qixian,Product Department
Jin Duo,Technology Department
Ma Jiaqi,Marketing Department
Li Bin,Finance Department
Liu Yi,Cheng Ru Group
Qian Er,Product Department
Sun San,Technology Department
Zhou Si,Marketing Department
Wu Wu,Cheng Ru Group
Feng Liu,Human Resources Department
Chu Qi,Product Department
Wei Ba,Technology Department
Shen Jiu,Finance Department
Han Shi,Marketing Department
"""

# Each entry: (prize name, quantity, avoid groups, associated lottery person)
DEFAULT_PRIZES: list[tuple[str, int, list[str], str | None]] = [
    ("Third Prize - Movie Tickets", 5, [], "Chen Qixian"),
    ("Second Prize - Shopping Cards", 3, ["Product Department"], "Jin Duo"),
    ("First Prize - 1 Day Annual Leave", 1, [], "Ma Jiaqi"),
]
