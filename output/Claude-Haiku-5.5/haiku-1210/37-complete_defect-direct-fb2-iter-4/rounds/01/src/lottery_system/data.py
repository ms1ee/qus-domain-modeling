"""Built-in default data for the lottery system."""

# Each line: "Name,Department Group"
DEFAULT_USER_LINES = [
    "Chen Qixian,Operations Department",
    "Jin Duo,Operations Department",
    "Ma Jiaqi,HR Department",
    "Li Bin,Technology Department",
    "Zhang San,Technology Department",
    "Li Si,Product Department",
    "Wang Wu,Marketing Department",
    "Zhao Liu,Cheng Ru Group",
    "Sun Qi,Cheng Ru Group",
    "Zhou Ba,Cheng Ru Group",
    "Wu Jiu,Product Department",
    "Zheng Shi,Marketing Department",
    "Feng Yi,Technology Department",
    "Chu Er,HR Department",
    "Wei San,Product Department",
    "Jiang Si,Cheng Ru Group",
    "Shen Wu,Operations Department",
    "Han Liu,Marketing Department",
    "Yang Qi,Technology Department",
]

# Each tuple: (prize name, quantity, avoid groups, associated lottery person)
DEFAULT_PRIZES = [
    ("Third Prize - Movie Tickets", 5, [], "Chen Qixian"),
    ("Second Prize - Shopping Cards", 3, ["Product Department"], "Jin Duo"),
    ("First Prize - 1 Day Annual Leave", 1, [], "Ma Jiaqi"),
]
