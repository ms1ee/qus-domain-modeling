"""Built-in default data: team building participant list and preset prizes."""

# Each line: "Name,Department Group"
DEFAULT_LIST_LINES: tuple[str, ...] = (
    "Li Bin,Human Resources Department",
    "Chen Qixian,Technology Department",
    "Jin Duo,Product Department",
    "Ma Jiaqi,Cheng Ru Group",
    "Zhang San,Technology Department",
    "Li Si,Product Department",
    "Wang Wu,Marketing Department",
    "Zhao Liu,Cheng Ru Group",
    "Sun Qi,Technology Department",
    "Zhou Ba,Finance Department",
    "Wu Jiu,Cheng Ru Group",
    "Zheng Shi,Product Department",
    "Feng Yi,Marketing Department",
    "Chen Er,Cheng Ru Group",
    "Chu San,Technology Department",
    "Wei Si,Finance Department",
    "Jiang Wu,Product Department",
    "Shen Liu,Cheng Ru Group",
    "Han Qi,Human Resources Department",
    "Yang Ba,Technology Department",
    "Zhu Jiu,Marketing Department",
    "Qin Shi,Cheng Ru Group",
    "You Yi,Finance Department",
    "Xu Er,Product Department",
    "He Chu,Technology Department",
    "Lv San,Cheng Ru Group",
    "Shi Si,Marketing Department",
    "Zhang Wu,Finance Department",
    "Kong Liu,Technology Department",
    "Cao Qi,Cheng Ru Group",
)

# (prize name, quantity, avoid groups, associated lottery person)
DEFAULT_PRIZES: tuple[tuple[str, int, tuple[str, ...], str | None], ...] = (
    ("Third Prize - Movie Tickets", 10, (), "Chen Qixian"),
    ("Second Prize - Shopping Cards", 5, (), "Jin Duo"),
    ("First Prize - 1 Day Annual Leave", 2, (), "Li Bin"),
    ("Technology Department Exclusive Coupon", 3, ("Product Department",), "Ma Jiaqi"),
)
