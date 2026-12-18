"""Built-in default team building list and preset prize library."""

# Each line: "Name,Department Group"
DEFAULT_USER_LINES = [
    "Zhang San,Technology Department",
    "Li Si,Technology Department",
    "Wang Wu,Technology Department",
    "Chen Qixian,Product Department",
    "Jin Duo,Cheng Ru Group",
    "Ma Jiaqi,Cheng Ru Group",
    "Li Bin,Marketing Department",
    "Zhao Liu,Cheng Ru Group",
    "Sun Qi,Human Resources Department",
    "Zhou Ba,Finance Department",
    "Wu Jiu,Product Department",
    "Zheng Shi,Marketing Department",
    "Feng Yi,Cheng Ru Group",
    "Chen Er,Finance Department",
    "Liu Ming,Human Resources Department",
    "Gao Yang,Product Department",
    "Lin Hao,Technology Department",
    "He Xin,Marketing Department",
    "Guo Lei,Finance Department",
    "Xu Ran,Cheng Ru Group",
]

# Each entry: (prize name, quantity, avoid groups, associated lottery person)
DEFAULT_PRIZES = [
    ("Third Prize - Movie Tickets", 5, [], "Chen Qixian"),
    ("Second Prize - Shopping Cards", 3, [], "Jin Duo"),
    ("First Prize - 1 Day Annual Leave", 1, ["Product Department"], "Ma Jiaqi"),
]
