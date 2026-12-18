"""Built-in default data: team building participant list and preset prizes."""

DEFAULT_LIST_LINES: list[str] = [
    "Zhang San,Technology Department",
    "Li Si,Technology Department",
    "Wang Wu,Technology Department",
    "Xu Er,Technology Department",
    "Zhao Liu,Product Department",
    "Sun Qi,Product Department",
    "Zhou Ba,Product Department",
    "Wu Jiu,Marketing Department",
    "Zheng Shi,Marketing Department",
    "Feng Yi,Marketing Department",
    "Chen Er,Human Resources Department",
    "Chu San,Human Resources Department",
    "Wei Si,Finance Department",
    "Jiang Wu,Finance Department",
    "Shen Liu,Operations Department",
    "Han Qi,Operations Department",
    "Yang Ba,Cheng Ru Group",
    "Zhu Jiu,Cheng Ru Group",
    "Qin Shi,Cheng Ru Group",
    "You Yi,Cheng Ru Group",
    "Li Bin,Administration Department",
    "Chen Qixian,Administration Department",
    "Jin Duo,Administration Department",
    "Ma Jiaqi,Administration Department",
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
        "name": "First Prize - 1 Day Annual Leave",
        "quantity": 1,
        "avoid_groups": [],
        "associated_drawer": "Ma Jiaqi",
    },
]
