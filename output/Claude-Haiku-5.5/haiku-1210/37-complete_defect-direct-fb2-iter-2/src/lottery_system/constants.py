"""Shared constants: built-in participant list, preset prizes and rule names."""

# Department group protected by the fallback mechanism.
CHENG_RU_GROUP = "Cheng Ru Group"

# Special lottery person: only previous winners are filtered, avoid groups are ignored.
SPECIAL_RULE_DRAWER = "Li Bin"

# Lottery persons whose round results feed the fallback mechanism.
GROUP_PROTECTION_TRIGGER_DRAWERS = ("Chen Qixian", "Jin Duo")

# Lottery person whose prize pool is forcibly limited to Cheng Ru Group members
# when the two preceding trigger draws contained no Cheng Ru Group member.
FALLBACK_DRAWER = "Ma Jiaqi"

# Built-in team building list: (name, department group)
DEFAULT_USERS = [
    ("Zhang San", "Technology Department"),
    ("Li Bin", "Technology Department"),
    ("Wu Hao", "Technology Department"),
    ("Sun Ming", "Technology Department"),
    ("Ma Jiaqi", "Product Department"),
    ("Zhou Yu", "Product Department"),
    ("Xu Lin", "Product Department"),
    ("He Yan", "Product Department"),
    ("Cheng Ru", "Cheng Ru Group"),
    ("Gao Yang", "Cheng Ru Group"),
    ("Lin Fei", "Cheng Ru Group"),
    ("Tang Wei", "Cheng Ru Group"),
    ("Shen Yi", "Cheng Ru Group"),
    ("Chen Qixian", "Marketing Department"),
    ("Liu Mei", "Marketing Department"),
    ("Zhao Jing", "Marketing Department"),
    ("Jin Duo", "Finance Department"),
    ("Qian Hong", "Finance Department"),
    ("Yang Tao", "Finance Department"),
    ("Huang Min", "Human Resources Department"),
    ("Lu Xiaoyu", "Human Resources Department"),
    ("Song Ke", "Human Resources Department"),
]

# Preset prize library: (name, quantity, avoid_groups, associated_drawer)
DEFAULT_PRIZES = [
    ("Third Prize - Movie Tickets", 5, [], "Chen Qixian"),
    ("Second Prize - Shopping Cards", 3, [], "Jin Duo"),
    ("First Prize - 1 Day Annual Leave", 1, [], "Ma Jiaqi"),
]
