"""Built-in default data and rule constants."""

# Department group used by the fallback (protection) rule.
CHENG_RU_GROUP = "Cheng Ru group"
PRODUCT_DEPARTMENT = "Product Department"
TECHNOLOGY_DEPARTMENT = "Technology Department"

# Lottery persons referenced by special rules.
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"

# Built-in team building list: (name, department)
DEFAULT_USERS: list[tuple[str, str]] = [
    ("Li Bin", "Technology Department"),
    ("Zhang Wei", "Technology Department"),
    ("Wang Fang", "Technology Department"),
    ("Liu Yang", "Technology Department"),
    ("Chen Qixian", "Cheng Ru group"),
    ("Ma Jiaqi", "Cheng Ru group"),
    ("Sun Hao", "Cheng Ru group"),
    ("Zhou Ting", "Cheng Ru group"),
    ("Jin Duo", "Product Department"),
    ("Xu Lei", "Product Department"),
    ("Gao Min", "Product Department"),
    ("Hu Jun", "Product Department"),
    ("He Xin", "Marketing Department"),
    ("Lin Na", "Marketing Department"),
    ("Luo Qiang", "Marketing Department"),
    ("Song Yu", "Marketing Department"),
    ("Tang Li", "Finance Department"),
    ("Han Bo", "Finance Department"),
    ("Feng Jing", "Finance Department"),
    ("Cao Yi", "HR Department"),
    ("Deng Ya", "HR Department"),
    ("Yuan Kai", "HR Department"),
]

# Preset prize library: (name, quantity, avoid_groups, associated_drawer)
DEFAULT_PRIZES: list[tuple[str, int, list[str], str | None]] = [
    ("Third Prize - Movie Tickets", 5, [], CHEN_QIXIAN),
    ("Second Prize - Shopping Cards", 3, [], JIN_DUO),
    ("Technology Department Exclusive Coupon", 2, [PRODUCT_DEPARTMENT], MA_JIAQI),
    ("First Prize - 1 Day Annual Leave", 1, [], LI_BIN),
]
