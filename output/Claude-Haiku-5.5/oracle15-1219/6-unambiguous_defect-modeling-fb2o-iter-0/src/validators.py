"""Input validation utilities. All user-facing messages are in Chinese."""

import math
import re
from typing import Mapping, Optional, Sequence, Tuple

TRUE_WORDS = {"y", "yes", "是", "1"}
FALSE_WORDS = {"n", "no", "否", "0"}


class ValidationError(Exception):
    """Raised when user input is invalid. Carries a Chinese message."""

    def __init__(self, message_zh: str):
        super().__init__(message_zh)
        self.message_zh = message_zh


def parse_int(text, name: str = "数值", minimum: Optional[int] = None,
              maximum: Optional[int] = None, default: Optional[int] = None) -> int:
    raw = "" if text is None else str(text).strip()
    if raw == "":
        if default is not None:
            return default
        raise ValidationError(f"{name}不能为空，请输入整数。")
    try:
        value = int(raw)
    except ValueError:
        raise ValidationError(f"{name}必须为整数，请重新输入。") from None
    if minimum is not None and value < minimum:
        raise ValidationError(f"{name}不能小于 {minimum}，请重新输入。")
    if maximum is not None and value > maximum:
        raise ValidationError(f"{name}不能大于 {maximum}，请重新输入。")
    return value


def parse_float(text, name: str = "数值", minimum: Optional[float] = None,
                maximum: Optional[float] = None, default: Optional[float] = None) -> float:
    raw = "" if text is None else str(text).strip()
    if raw == "":
        if default is not None:
            return default
        raise ValidationError(f"{name}不能为空，请输入数值。")
    try:
        value = float(raw)
    except ValueError:
        raise ValidationError(f"{name}必须为数值，请重新输入。") from None
    if math.isnan(value) or math.isinf(value):
        raise ValidationError(f"{name}必须为有限数值，请重新输入。")
    if minimum is not None and value < minimum:
        raise ValidationError(f"{name}不能小于 {minimum}，请重新输入。")
    if maximum is not None and value > maximum:
        raise ValidationError(f"{name}不能大于 {maximum}，请重新输入。")
    return value


def parse_choice(text, choices: Mapping[str, Tuple[str, str]], name: str = "选项") -> Tuple[str, str]:
    key = "" if text is None else str(text).strip()
    if key not in choices:
        valid = "、".join(choices.keys())
        raise ValidationError(f"{name}无效，请输入以下编号之一: {valid}。")
    return choices[key]


def parse_index(text, count: int, name: str = "编号") -> int:
    """Parse a 1-based menu number and return the 0-based index."""
    if count <= 0:
        raise ValidationError(f"当前没有可选的{name}。")
    value = parse_int(text, name=name, minimum=1, maximum=count)
    return value - 1


def parse_yes_no(text, default: Optional[bool] = None) -> bool:
    raw = ("" if text is None else str(text)).strip().lower()
    if raw == "" and default is not None:
        return default
    if raw in TRUE_WORDS:
        return True
    if raw in FALSE_WORDS:
        return False
    raise ValidationError("请输入 y(是) 或 n(否)。")


def parse_column(text, columns: Sequence, name: str = "字段"):
    """Resolve a column by its name, or by its 1-based position in `columns`."""
    cols = list(columns)
    raw = "" if text is None else str(text).strip()
    if raw == "":
        raise ValidationError(f"{name}不能为空，请输入字段名称或编号。")
    for col in cols:
        if str(col) == raw:
            return col
    if raw.isdigit():
        idx = int(raw)
        if 1 <= idx <= len(cols):
            return cols[idx - 1]
    raise ValidationError(f"{name} '{raw}' 不存在，请输入列表中的字段名称或编号。")


def parse_column_list(text, columns: Sequence, name: str = "字段") -> list:
    parts = [p.strip() for p in re.split(r"[,，]", "" if text is None else str(text)) if p.strip()]
    if not parts:
        raise ValidationError(f"{name}不能为空，请输入至少一个字段。")
    result = []
    for part in parts:
        col = parse_column(part, columns, name)
        if col not in result:
            result.append(col)
    return result


def ensure_nonempty(text, name: str) -> str:
    raw = "" if text is None else str(text).strip()
    if raw == "":
        raise ValidationError(f"{name}不能为空，请重新输入。")
    return raw
