"""数据拆分与导出：按字段拆分、Excel 工作表名称合法性校验、CSV 批量导出。"""
import os
import re

import pandas as pd

MAX_SHEET_LEN = 31
_INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")


def is_valid_sheet_name(name):
    """判断名称是否可直接作为 Excel 工作表名。"""
    if not isinstance(name, str) or not name.strip():
        return False
    if len(name) > MAX_SHEET_LEN:
        return False
    if _INVALID_SHEET_CHARS.search(name):
        return False
    if name.startswith("'") or name.endswith("'"):
        return False
    return True


def make_sheet_name(name, used):
    """将任意名称转换为合法工作表名，并避免与 used 中已有名称重复（会修改 used）。"""
    cleaned = _INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'")
    if not cleaned:
        cleaned = "Sheet"
    cleaned = cleaned[:MAX_SHEET_LEN]
    candidate = cleaned
    lowered = {u.lower() for u in used}
    idx = 1
    while candidate.lower() in lowered:
        suffix = f"_{idx}"
        candidate = cleaned[:MAX_SHEET_LEN - len(suffix)] + suffix
        idx += 1
    used.add(candidate)
    return candidate


def resolve_sheet_name(name, used):
    """优先使用合法的原始值作为工作表名，否则转换。"""
    if is_valid_sheet_name(name) and name.lower() not in {u.lower() for u in used}:
        used.add(name)
        return name
    return make_sheet_name(name, used)


def split_by_column(df, column):
    """按字段取值拆分数据，返回 {取值字符串: DataFrame}。缺失值归入 '缺失值' 组。"""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    groups = {}
    for key, part in df.groupby(column, sort=False, dropna=False):
        name = "缺失值" if pd.isna(key) else str(key)
        if name in groups:
            groups[name] = pd.concat([groups[name], part]).reset_index(drop=True)
        else:
            groups[name] = part.copy()
    return groups


def safe_filename(name):
    """生成安全的文件名片段。"""
    text = re.sub(r'[\\/:*?"<>|\s]+', "_", str(name))[:80]
    return text or "空"


def build_format_transform(decimals=2):
    """构建导出格式化规则：去除文本首尾空格，浮点数保留指定小数位。"""
    def transform(df):
        out = df.copy()
        for col in out.columns:
            if pd.api.types.is_object_dtype(out[col]):
                out[col] = out[col].map(lambda v: v.strip() if isinstance(v, str) else v)
            elif pd.api.types.is_float_dtype(out[col]):
                out[col] = out[col].round(decimals)
        return out
    return transform


def export_split_excel(groups, out_dir, base_name, transform=None):
    """每组输出为一个独立 Excel 文件，工作表名使用合法的组名。返回 [(文件路径, 工作表名)]。"""
    os.makedirs(out_dir, exist_ok=True)
    results = []
    for name, part in groups.items():
        data = transform(part) if transform else part
        sheet = resolve_sheet_name(name, set())
        path = os.path.join(out_dir, f"{base_name}_{safe_filename(name)}.xlsx")
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=sheet, index=False)
        results.append((path, sheet))
    return results


def export_split_csv(groups, out_dir, base_name, encoding="utf-8-sig", sep=",", transform=None):
    """批量导出 CSV，每组一个文件。返回文件路径列表。"""
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    for name, part in groups.items():
        data = transform(part) if transform else part
        path = os.path.join(out_dir, f"{base_name}_{safe_filename(name)}.csv")
        data.to_csv(path, index=False, sep=sep, encoding=encoding)
        paths.append(path)
    return paths
