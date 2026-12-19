"""Built-in default data: team building participant list and preset prizes."""

# Each line: "Name,Department Group"
DEFAULT_USER_LINES = [
    "Zhang San,Technology Department",
    "Li Si,Technology Department",
    "Wang Wu,Technology Department",
    "Chen Qixian,Technology Department",
    "Zhao Liu,Product Department",
    "Sun Qi,Product Department",
    "Ma Jiaqi,Product Department",
    "Zhou Ba,Product Department",
    "Wu Jiu,Marketing Department",
    "Zheng Shi,Marketing Department",
    "Jin Duo,Marketing Department",
    "Feng Yi,Marketing Department",
    "Chu Er,Human Resources Department",
    "Wei San,Human Resources Department",
    "Li Bin,Finance Department",
    "Jiang Si,Finance Department",
    "Shen Wu,Finance Department",
    "Han Liu,Cheng Ru Group",
    "Yang Qi,Cheng Ru Group",
    "Zhu Ba,Cheng Ru Group",
    "Qin Jiu,Cheng Ru Group",
    "Xu Shi,Cheng Ru Group",
    "Kong Yi,Operations Department",
    "Cao Er,Operations Department",
]

# Each entry: (name, quantity, avoid_groups, associated_drawer)
DEFAULT_PRIZES = [
    ("Third Prize - Movie Tickets", 5, [], "Chen Qixian"),
    ("Second Prize - Shopping Cards", 3, [], "Jin Duo"),
    ("Technology Department Exclusive Coupon", 2, ["Product Department"], "Ma Jiaqi"),
    ("First Prize - 1 Day Annual Leave", 1, [], "Li Bin"),
]
