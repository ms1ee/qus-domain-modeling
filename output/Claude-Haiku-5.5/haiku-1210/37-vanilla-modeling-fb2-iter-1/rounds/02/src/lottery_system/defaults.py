"""Built-in default data: team building participants and prize library."""

CHENG_RU_GROUP = "Cheng Ru Group"

DEFAULT_PARTICIPANTS: list[tuple[str, str]] = [
    ("Chen Qixian", "Technology Department"),
    ("Jin Duo", "Marketing Department"),
    ("Ma Jiaqi", "Product Department"),
    ("Li Bin", "Finance Department"),
    ("Zhang San", "Technology Department"),
    ("Li Si", "Technology Department"),
    ("Wang Wu", "Product Department"),
    ("Zhao Liu", "Product Department"),
    ("Sun Qi", CHENG_RU_GROUP),
    ("Zhou Ba", CHENG_RU_GROUP),
    ("Wu Jiu", CHENG_RU_GROUP),
    ("Zheng Shi", CHENG_RU_GROUP),
    ("Feng Yi", "Marketing Department"),
    ("Chu Er", "Marketing Department"),
    ("Wei San", "Finance Department"),
    ("Jiang Si", "Finance Department"),
    ("Shen Wu", "Administration Department"),
    ("Han Liu", "Administration Department"),
    ("Yang Qi", "Administration Department"),
    ("Zhu Ba", "Operations Department"),
]

DEFAULT_PRIZES: list[dict] = [
    {
        "name": "Third Prize - Movie Tickets",
        "quantity": 5,
        "avoid_groups": [],
        "associated_drawer": "Chen Qixian",
    },
    {
        "name": "Second Prize - Shopping Cards",
        "quantity": 3,
        "avoid_groups": [],
        "associated_drawer": "Jin Duo",
    },
    {
        "name": "Technology Department Exclusive Coupon",
        "quantity": 2,
        "avoid_groups": ["Product Department"],
        "associated_drawer": "Ma Jiaqi",
    },
    {
        "name": "First Prize - 1 Day Annual Leave",
        "quantity": 1,
        "avoid_groups": [],
        "associated_drawer": "Li Bin",
    },
]
