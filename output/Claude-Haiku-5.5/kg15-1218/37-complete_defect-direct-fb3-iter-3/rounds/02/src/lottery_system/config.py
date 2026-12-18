"""Constants and built-in default data for the lottery system."""

CHENG_RU_GROUP = "Cheng Ru Group"

CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
LI_BIN = "Li Bin"

# Built-in team building list: (name, department group)
DEFAULT_USERS: list[tuple[str, str]] = [
    ("Chen Qixian", "Technology Department"),
    ("Jin Duo", "Product Department"),
    ("Ma Jiaqi", CHENG_RU_GROUP),
    ("Li Bin", "Marketing Department"),
    ("Zhang San", "Technology Department"),
    ("Wang Wu", "Technology Department"),
    ("Zhao Liu", "Technology Department"),
    ("Qian Qi", "Product Department"),
    ("Sun Ba", "Product Department"),
    ("Zhou Jiu", "Product Department"),
    ("Wu Shi", CHENG_RU_GROUP),
    ("Zheng Yi", CHENG_RU_GROUP),
    ("Feng Er", CHENG_RU_GROUP),
    ("Chu San", "Marketing Department"),
    ("Wei Si", "Marketing Department"),
    ("Shen Wu", "Finance Department"),
    ("Han Liu", "Finance Department"),
    ("Yang Qi", "Human Resources Department"),
    ("Zhu Ba", "Human Resources Department"),
]

# Preset prize library, in default addition order.
DEFAULT_PRIZES: list[dict] = [
    {
        "name": "Third Prize - Movie Tickets",
        "quantity": 5,
        "avoid_groups": [],
        "associated_drawer": None,
    },
    {
        "name": "Technology Department Exclusive Coupon",
        "quantity": 2,
        "avoid_groups": ["Product Department"],
        "associated_drawer": CHEN_QIXIAN,
    },
    {
        "name": "Second Prize - Shopping Cards",
        "quantity": 3,
        "avoid_groups": [],
        "associated_drawer": JIN_DUO,
    },
    {
        "name": "Special Prize - Team Gift Box",
        "quantity": 2,
        "avoid_groups": [CHENG_RU_GROUP],
        "associated_drawer": MA_JIAQI,
    },
    {
        "name": "First Prize - 1 Day Annual Leave",
        "quantity": 1,
        "avoid_groups": [],
        "associated_drawer": LI_BIN,
    },
]
