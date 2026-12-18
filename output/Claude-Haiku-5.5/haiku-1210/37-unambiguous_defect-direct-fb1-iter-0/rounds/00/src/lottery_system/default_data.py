"""Built-in default team building participant list and preset prizes."""

# Each line: "Name,Department"
DEFAULT_USER_LINES = [
    "Li Bin,Technology Department",
    "Chen Qixian,Cheng Ru group",
    "Jin Duo,Product Department",
    "Ma Jiaqi,Operations Department",
    "Zhang Wei,Technology Department",
    "Wang Fang,Technology Department",
    "Liu Yang,Technology Department",
    "Chen Hao,Product Department",
    "Zhao Min,Product Department",
    "Sun Lei,Product Department",
    "Zhou Jing,Marketing Department",
    "Wu Tao,Marketing Department",
    "Zheng Xin,Marketing Department",
    "Feng Yu,Marketing Department",
    "Chu Ming,Cheng Ru group",
    "Lin Na,Cheng Ru group",
    "He Qiang,Cheng Ru group",
    "Gao Ping,Cheng Ru group",
    "Xu Ling,Cheng Ru group",
    "Han Bo,HR Department",
    "Tang Hui,HR Department",
    "Song Yan,HR Department",
    "Deng Jun,Operations Department",
    "Cao Rui,Operations Department",
    "Peng Li,Operations Department",
    "Yuan Shuai,Operations Department",
    "Xiao Mei,Finance Department",
    "Fan Hong,Finance Department",
    "Lu Gang,Finance Department",
]

# Each item: (prize name, quantity, associated drawer or None)
DEFAULT_PRIZES = [
    ("Third Prize - Movie Tickets", 6, None),
    ("Second Prize - Shopping Cards", 3, "Chen Qixian"),
    ("First Prize - 1 Day Annual Leave", 2, "Ma Jiaqi"),
]
