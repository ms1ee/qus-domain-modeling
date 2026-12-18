"""Constants and built-in default data for the lottery system."""

# Lottery person names with special or protective rules.
SPECIAL_DRAWER = "Li Bin"            # Only previous winners are filtered; avoidance groups are ignored.
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
FALLBACK_DRAWER = "Ma Jiaqi"         # Subject to Cheng Ru group protection (fallback mechanism).
PROTECTED_GROUP = "Cheng Ru group"
PROTECTION_SOURCE_DRAWERS = (CHEN_QIXIAN, JIN_DUO)

# Built-in team building participant list, format: "Name,Department Group"
DEFAULT_USER_LINES = [
    "Li Bin,Product Department",
    "Chen Qixian,Technology Department",
    "Jin Duo,Technology Department",
    "Ma Jiaqi,Cheng Ru group",
    "Zhang San,Technology Department",
    "Li Si,Product Department",
    "Wang Wu,Marketing Department",
    "Zhao Liu,Cheng Ru group",
    "Sun Qi,Cheng Ru group",
    "Zhou Ba,Product Department",
    "Wu Jiu,HR Department",
    "Zheng Shi,Marketing Department",
    "Feng Yi,Cheng Ru group",
    "Chen Er,HR Department",
]

# Preset prize library: (name, quantity, avoid_groups, associated_drawer)
DEFAULT_PRIZE_SPECS = [
    ("Third Prize - Movie Tickets", 3, [], CHEN_QIXIAN),
    ("Second Prize - Shopping Cards", 2, [], JIN_DUO),
    ("First Prize - 1 Day Annual Leave", 1, [], FALLBACK_DRAWER),
    ("Technology Department Exclusive Coupon", 2, ["Product Department"], None),
]
