"""Built-in default data: team building participant list and preset prizes."""

# Each line: "Name,Department Group"
DEFAULT_USER_LINES = [
    "Zhang San,Technology Department",
    "Li Si,Technology Department",
    "Wang Wu,Technology Department",
    "Zhao Liu,Technology Department",
    "Sun Qi,Product Department",
    "Zhou Ba,Product Department",
    "Wu Jiu,Product Department",
    "Zheng Shi,Product Department",
    "Feng Yi,Marketing Department",
    "Chu Er,Marketing Department",
    "Wei San,Marketing Department",
    "Jiang Si,Marketing Department",
    "Chen Qixian,Cheng Ru Group",
    "Jin Duo,Cheng Ru Group",
    "Ma Jiaqi,Cheng Ru Group",
    "Han Xu,Cheng Ru Group",
    "Li Bin,Operations Department",
    "Xu Ming,Operations Department",
    "Lu Hao,Operations Department",
    "Gao Yan,Operations Department",
    "Shen Ke,Finance Department",
    "Qin Lan,Finance Department",
    "Tang Wei,Finance Department",
    "Yuan Bo,Finance Department",
]

# Each entry: (prize name, quantity, avoid groups, associated lottery person)
# Preset prizes carry no special rules; rules are configured per prize by the operator.
DEFAULT_PRIZES = [
    ("Third Prize - Movie Tickets", 5, [], None),
    ("Second Prize - Shopping Cards", 3, [], None),
    ("First Prize - 1 Day Annual Leave", 1, [], None),
]
