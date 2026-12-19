"""Shared constants and helper functions used across the lottery system."""

import re

CHENG_RU_GROUP = "Cheng Ru Group"

# Fallback (Cheng Ru group protection) configuration
FALLBACK_SOURCE_DRAWERS = ("Chen Qixian", "Jin Duo")
FALLBACK_TARGET_DRAWER = "Ma Jiaqi"

# Special lottery person with relaxed filtering rules
RELAXED_DRAWER = "Li Bin"

# Built-in team building list. Format: Name,Department
DEFAULT_LIST_LINES = [
    "# Name,Department",
    "Chen Qixian,Technology Department",
    "Jin Duo,Product Department",
    "Ma Jiaqi,Operations Department",
    "Li Bin,Marketing Department",
    "Zhang Wei,Cheng Ru Group",
    "Liu Yang,Cheng Ru Group",
    "Wang Fang,Cheng Ru Group",
    "Zhao Lei,Cheng Ru Group",
    "Sun Hao,Cheng Ru Group",
    "Xu Ming,Technology Department",
    "He Jing,Technology Department",
    "Gao Yue,Technology Department",
    "Lin Tao,Technology Department",
    "Luo Mei,Technology Department",
    "Zheng Hui,Product Department",
    "Xie Ling,Product Department",
    "Han Bo,Product Department",
    "Tang Yan,Product Department",
    "Feng Jie,Marketing Department",
    "Cao Ran,Marketing Department",
    "Deng Xin,Marketing Department",
    "Yuan Ping,Operations Department",
    "Song Kai,Operations Department",
    "Qian Rui,Operations Department",
    "Shi Yu,Finance Department",
    "Ye Lan,Finance Department",
    "Pan Jun,Finance Department",
]

# Preset prize library: (name, quantity, avoid_groups, associated_drawer)
DEFAULT_PRIZES = [
    ("Third Prize - Movie Tickets", 10, [], "Chen Qixian"),
    ("Second Prize - Shopping Cards", 5, [], "Jin Duo"),
    ("First Prize - 1 Day Annual Leave", 2, [], "Ma Jiaqi"),
]


def normalize(text):
    """Return a normalized form of a text value for comparisons."""
    return (text or "").strip().casefold()


def is_cheng_ru(user):
    """Return True if the user belongs to the Cheng Ru group."""
    return normalize(user.department) == normalize(CHENG_RU_GROUP)


def ordinal(number):
    """Return the English ordinal form of a positive integer, e.g. 1st, 2nd."""
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


_LEVEL_PATTERN = re.compile(r"\b(first|second|third)\b", re.IGNORECASE)
_LEVEL_MAP = {"first": 1, "second": 2, "third": 3}


def prize_level(prize_name):
    """Return the prize level (1 = first, 2 = second, 3 = third); others sort last."""
    match = _LEVEL_PATTERN.search(prize_name or "")
    if match:
        return _LEVEL_MAP[match.group(1).lower()]
    return 99
