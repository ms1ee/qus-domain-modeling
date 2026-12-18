"""Built-in default team building list and preset prizes."""

# Format: Name,Department (one person per line)
DEFAULT_USER_LINES: list[str] = [
    "Zhang Wei,Technology Department",
    "Li Na,Technology Department",
    "Wang Qiang,Technology Department",
    "Liu Yang,Technology Department",
    "Chen Hao,Product Department",
    "Zhao Min,Product Department",
    "Sun Lei,Product Department",
    "Zhou Jing,Product Department",
    "Ma Jiaqi,Cheng Ru group",
    "Xu Ting,Cheng Ru group",
    "Gao Feng,Cheng Ru group",
    "Lin Xiao,Cheng Ru group",
    "Li Bin,Marketing Department",
    "He Yan,Marketing Department",
    "Guo Peng,Marketing Department",
    "Luo Mei,Marketing Department",
    "Chen Qixian,Operations Department",
    "Song Jie,Operations Department",
    "Tang Hui,Operations Department",
    "Han Bo,Operations Department",
    "Jin Duo,Finance Department",
    "Wu Qing,Finance Department",
    "Feng Tao,Finance Department",
    "Deng Lan,Finance Department",
    "Cao Yu,HR Department",
    "Xie Ling,HR Department",
    "Yuan Kai,HR Department",
    "Qian Rui,HR Department",
]

# (prize name, quantity, associated lottery person)
DEFAULT_PRIZES: list[tuple[str, int, str | None]] = [
    ("Third Prize - Movie Tickets", 10, "Chen Qixian"),
    ("Second Prize - Shopping Cards", 5, "Jin Duo"),
    ("First Prize - 1 Day Annual Leave", 2, "Ma Jiaqi"),
]
