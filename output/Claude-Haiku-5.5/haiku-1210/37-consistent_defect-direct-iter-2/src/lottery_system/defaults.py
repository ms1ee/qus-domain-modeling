"""Built-in default participant list and preset prize library."""

# Each line: "Name,Department Group"
DEFAULT_USER_LINES: list[str] = [
    "Zhang San,Technology Department",
    "Li Si,Technology Department",
    "Wang Wu,Technology Department",
    "Zhao Liu,Product Department",
    "Sun Qi,Product Department",
    "Zhou Ba,Product Department",
    "Wu Jiu,Marketing Department",
    "Zheng Shi,Marketing Department",
    "Feng Yi,Finance Department",
    "Chen Er,Finance Department",
    "Li Bin,Human Resources Department",
    "Chen Qixian,Cheng Ru group",
    "Jin Duo,Cheng Ru group",
    "Ma Jiaqi,Cheng Ru group",
    "Liu Mei,Cheng Ru group",
    "Gao Hao,Cheng Ru group",
    "Lin Jing,Operations Department",
    "Xu Ming,Operations Department",
    "Han Xue,Customer Service Department",
    "Tang Yan,Customer Service Department",
]

# Preset prize library, in default addition order.
DEFAULT_PRIZES: list[dict] = [
    {
        "name": "Third Prize - Movie Tickets",
        "quantity": 10,
        "avoid_groups": [],
        "associated_drawer": "Chen Qixian",
    },
    {
        "name": "Second Prize - Shopping Cards",
        "quantity": 5,
        "avoid_groups": [],
        "associated_drawer": "Jin Duo",
    },
    {
        "name": "First Prize - 1 Day Annual Leave",
        "quantity": 2,
        "avoid_groups": [],
        "associated_drawer": "Ma Jiaqi",
    },
]
