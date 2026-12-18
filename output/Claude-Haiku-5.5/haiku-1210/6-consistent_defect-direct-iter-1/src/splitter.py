"""按字段拆分数据集，并校验工作表名称的合法性。"""

import pandas as pd

ILLEGAL_SHEET_CHARS = set("[]:*?/\\")
MAX_SHEET_NAME_LENGTH = 31
MISSING_LABEL = "缺失值"


def sanitize_sheet_name(value, used):
    """
    将取值转换为合法的 Excel 工作表名。
    规则：去除非法字符 [ ] : * ? / \\，首尾单引号去除，长度不超过 31，
    名称不重复（不区分大小写）。返回 (工作表名, 是否被修改)。
    """
    name = str(value)
    cleaned = "".join("_" if ch in ILLEGAL_SHEET_CHARS else ch for ch in name).strip()
    cleaned = cleaned[:MAX_SHEET_NAME_LENGTH].strip("' ") or "Sheet"
    changed = cleaned != name

    base = cleaned
    candidate = cleaned
    index = 1
    lowered = {item.lower() for item in used}
    while candidate.lower() in lowered:
        index += 1
        suffix = f"_{index}"
        candidate = base[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        changed = True
    used.add(candidate)
    return candidate, changed


def split_by_field(df, field):
    """
    按字段取值拆分数据集。
    返回 (工作表名 -> DataFrame 的字典, 修改说明列表)。
    """
    if field not in df.columns:
        raise ValueError(f"字段不存在：{field}")
    keys = df[field].map(lambda v: MISSING_LABEL if pd.isna(v) else str(v))
    used = set()
    parts = {}
    notices = []
    for value in pd.unique(keys):
        sheet, changed = sanitize_sheet_name(value, used)
        if changed:
            notices.append(f"取值 '{value}' 含非法字符、超长或重名，工作表名已修改为 '{sheet}'。")
        parts[sheet] = df.loc[keys == value].reset_index(drop=True)
    if not parts:
        raise ValueError("该字段没有有效取值，无法拆分。")
    return parts, notices
