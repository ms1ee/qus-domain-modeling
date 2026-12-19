"""Constants and built-in default data for the lottery system."""

# Department group that receives "fallback" protection.
CHENG_RU_GROUP = "Cheng Ru Group"

# Lottery person who triggers special rules.
SPECIAL_DRAWER = "Li Bin"

# Lottery person whose pool is forced to Cheng Ru group when fallback is active.
FALLBACK_DRAWER = "Ma Jiaqi"

# Lottery persons whose draw results are tracked for the fallback mechanism.
FALLBACK_TRIGGER_DRAWERS = ("Chen Qixian", "Jin Duo")

# Number of consecutive results that must be tracked for the fallback mechanism.
FALLBACK_HISTORY_LENGTH = 2

# Built-in default team building list: "Name,Department Group" per line.
DEFAULT_PARTICIPANTS_TEXT = """Chen Qixian,Technology Department
Jin Duo,Product Department
Ma Jiaqi,Operations Department
Li Bin,Marketing Department
Zhang San,Technology Department
Li Si,Product Department
Wang Wu,Finance Department
Zhao Liu,Marketing Department
Sun Qi,Technology Department
Zhou Ba,Operations Department
Wu Jiu,Cheng Ru Group
Zheng Shi,Cheng Ru Group
Feng Yi,Cheng Ru Group
Chu Er,Finance Department
Wei San,Product Department
Jiang Si,Technology Department
Shen Wu,Marketing Department
Han Liu,Operations Department
Yang Qi,Cheng Ru Group
Zhu Ba,Finance Department
"""

# Preset prizes: (name, quantity, avoid_groups, associated_drawer)
DEFAULT_PRIZES = [
    ("Third Prize - Movie Tickets", 5, [], "Chen Qixian"),
    ("Second Prize - Shopping Cards", 3, [], "Jin Duo"),
    ("First Prize - 1 Day Annual Leave", 1, [], "Ma Jiaqi"),
]
