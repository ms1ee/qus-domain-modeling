"""Built-in default team building list and preset prize library."""

# Each line: "Name,Department Group"
DEFAULT_USER_LINES = (
    "Chen Qixian,Cheng Ru Group",
    "Jin Duo,Product Department",
    "Ma Jiaqi,Technology Department",
    "Li Bin,Marketing Department",
    "Zhang San,Technology Department",
    "Li Si,Product Department",
    "Wang Wu,Human Resources Department",
    "Zhao Liu,Finance Department",
    "Sun Qi,Cheng Ru Group",
    "Zhou Ba,Technology Department",
    "Wu Jiu,Marketing Department",
    "Zheng Shi,Cheng Ru Group",
    "Feng Yi,Product Department",
    "Chu Er,Finance Department",
    "Wei San,Human Resources Department",
    "Jiang Si,Technology Department",
    "Shen Wu,Cheng Ru Group",
    "Han Liu,Marketing Department",
    "Yang Qi,Product Department",
    "Zhu Ba,Finance Department",
    "Qin Jiu,Cheng Ru Group",
    "Xu Shi,Human Resources Department",
    "He Yi,Technology Department",
    "Lv Er,Product Department",
)

# Preset prizes in default addition order.
DEFAULT_PRIZES = (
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
)
