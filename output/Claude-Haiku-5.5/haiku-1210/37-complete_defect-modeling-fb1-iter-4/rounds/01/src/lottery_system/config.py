"""Built-in configuration data: default participants, preset prizes and rule constants."""

CHENG_RU_GROUP = "Cheng Ru Group"
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"

# Fallback mechanism: if neither of the last two results of these drawers
# contain Cheng Ru Group members, the next drawer's pool is forced to Cheng Ru Group.
FALLBACK_WATCHED_DRAWERS = (CHEN_QIXIAN, JIN_DUO)
FALLBACK_TARGET_DRAWER = MA_JIAQI

# Drawer whose rounds ignore avoidance groups (only previous winners are filtered).
SPECIAL_NO_AVOID_DRAWER = LI_BIN

# Built-in team building list: (name, department group)
DEFAULT_PARTICIPANTS = [
    ("Zhang San", "Technology Department"),
    ("Li Si", "Technology Department"),
    ("Wang Wu", "Technology Department"),
    ("Zhao Liu", "Technology Department"),
    ("Sun Qi", "Technology Department"),
    ("Zhou Ba", "Product Department"),
    ("Wu Jiu", "Product Department"),
    ("Zheng Shi", "Product Department"),
    ("Feng Yi", "Product Department"),
    ("Chen Er", "Product Department"),
    ("Liu Hao", "Cheng Ru Group"),
    ("Yang Lan", "Cheng Ru Group"),
    ("Huang Mei", "Cheng Ru Group"),
    ("Xu Peng", "Cheng Ru Group"),
    ("Chen Qixian", "Marketing Department"),
    ("Lin Xiao", "Marketing Department"),
    ("He Jing", "Marketing Department"),
    ("Guo Tao", "Marketing Department"),
    ("Ma Ling", "Marketing Department"),
    ("Jin Duo", "Operations Department"),
    ("Luo Yan", "Operations Department"),
    ("Song Wei", "Operations Department"),
    ("Tang Rui", "Operations Department"),
    ("Han Bo", "Operations Department"),
    ("Li Bin", "Human Resources Department"),
    ("Xie Ning", "Human Resources Department"),
    ("Deng Hua", "Human Resources Department"),
    ("Cao Jun", "Human Resources Department"),
    ("Peng Yu", "Human Resources Department"),
    ("Ma Jiaqi", "Finance Department"),
    ("Fu Xin", "Finance Department"),
    ("Dong Mei", "Finance Department"),
    ("Yuan Hao", "Finance Department"),
    ("Shi Lei", "Finance Department"),
]

# Preset prize library, in default sequence order.
DEFAULT_PRIZES = [
    {
        "name": "Third Prize - Movie Tickets",
        "quantity": 10,
        "avoid_groups": [],
        "associated_drawer": CHEN_QIXIAN,
    },
    {
        "name": "Second Prize - Shopping Cards",
        "quantity": 5,
        "avoid_groups": ["Product Department"],
        "associated_drawer": JIN_DUO,
    },
    {
        "name": "First Prize - 1 Day Annual Leave",
        "quantity": 2,
        "avoid_groups": ["Technology Department"],
        "associated_drawer": MA_JIAQI,
    },
]
