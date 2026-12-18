"""Built-in default participant list and preset prizes."""

# Format: "Name,Department" (one person per line)
DEFAULT_USER_LINES: list[str] = [
    "Li Bin,Technology Department",
    "Zhang Wei,Technology Department",
    "Liu Yang,Technology Department",
    "Wang Lei,Technology Department",
    "Sun Hao,Technology Department",
    "Chen Qixian,Product Department",
    "Zhou Min,Product Department",
    "Wu Tao,Product Department",
    "Xu Jing,Product Department",
    "He Ying,Product Department",
    "Jin Duo,Cheng Ru Group",
    "Ma Jiaqi,Cheng Ru Group",
    "Gao Yuan,Cheng Ru Group",
    "Luo Xin,Cheng Ru Group",
    "Tang Rui,Cheng Ru Group",
    "Xie Qian,Marketing Department",
    "Han Bo,Marketing Department",
    "Feng Lu,Marketing Department",
    "Cao Li,Marketing Department",
    "Deng Hui,Marketing Department",
    "Yuan Chao,Operations Department",
    "Peng Fei,Operations Department",
    "Lu Na,Operations Department",
    "Su Ming,Operations Department",
    "Jiang Yan,Operations Department",
    "Fu Gang,Finance Department",
    "Shen Yi,Finance Department",
    "Qin Hao,Finance Department",
    "Lin Mei,Finance Department",
    "Ye Tian,Finance Department",
    "Ding Jie,HR Department",
    "Wei Ting,HR Department",
    "Dong Lan,HR Department",
    "Ren Kai,HR Department",
    "Meng Xue,HR Department",
]

# (prize name, quantity) in the default addition order
DEFAULT_PRIZES: list[tuple[str, int]] = [
    ("Third Prize - Movie Tickets", 5),
    ("Second Prize - Shopping Cards", 3),
    ("First Prize - 1 Day Annual Leave", 1),
]
