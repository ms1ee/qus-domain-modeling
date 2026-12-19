"""数据格式操作与缺失值处理：缺失值填充/删除、枚举替换、数值/日期/字符串格式化、行列转换。"""

import math
import re

import pandas as pd

from utils import check_column, is_numeric_series

MARK_CHOICES = {"none": "", "single": "'", "double": '"'}
STRING_MODES = {"upper", "lower", "title", "strip", "remove_spaces", "filter_special"}


def handle_missing_values_fill(df, column, method):
    """填充缺失值。

    method 取值：
      - "mode"：众数（适用于任意字段，包括文本/分类字段）
      - "mean"：均值；"median"：中位数（仅适用于数值型字段）
      - 数值字符串或 "custom:<数值>"：自定义填充值（仅适用于数值型字段）
    返回填充后的 DataFrame（原 DataFrame 不被修改）。
    """
    check_column(df, column)
    series = df[column]
    key = str(method).strip().lower()
    if key == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError("该字段没有有效众数，无法填充。")
        fill_value = modes.iloc[0]
    else:
        if not is_numeric_series(series):
            raise ValueError(f"字段“{column}”不是数值型字段，该填充方式仅适用于数值型字段。")
        if key == "mean":
            fill_value = series.mean()
        elif key == "median":
            fill_value = series.median()
        else:
            raw = str(method).strip()
            if raw.lower().startswith("custom:"):
                raw = raw[len("custom:"):].strip()
            try:
                fill_value = float(raw)
            except ValueError:
                raise ValueError(f"无效的填充方式或自定义值：“{method}”，应为 mode/mean/median 或数值。")
            if not math.isfinite(fill_value):
                raise ValueError("自定义填充值必须为有限数值。")
    if fill_value is None or pd.isna(fill_value):
        raise ValueError("无法计算填充值，字段可能全部为缺失值。")
    result = df.copy()
    result[column] = series.fillna(fill_value)
    return result


def missing_record_statistics(df):
    """按记录维度统计缺失情况（不提供逐字段缺失统计）。"""
    total = len(df)
    missing_mask = df.isna().any(axis=1)
    missing_rows = int(missing_mask.sum())
    return {
        "总记录数": total,
        "含缺失值记录数": missing_rows,
        "完整记录数": total - missing_rows,
        "含缺失值记录比例": (missing_rows / total) if total else 0.0,
        "缺失单元格总数": int(df.isna().sum().sum()),
    }


def delete_missing_records(df, subset=None):
    """删除含缺失值的记录。subset 为 None 时任一字段缺失即删除，否则仅考虑指定字段。"""
    if subset:
        for col in subset:
            check_column(df, col)
    return df.dropna(subset=subset).reset_index(drop=True)


def parse_mapping_text(text):
    """解析枚举映射文本，格式如 男=M,女=F（分隔符支持 , ; ， ； 换行）。"""
    mapping = {}
    for item in re.split(r"[,;，；\n]", text):
        item = item.strip()
        if not item:
            continue
        if "=" not in item:
            raise ValueError(f"映射格式错误：“{item}”，应为 原值=新值。")
        key, value = item.split("=", 1)
        key = key.strip()
        value = value.strip()
        if not key:
            raise ValueError(f"映射格式错误：“{item}”的原值不能为空。")
        mapping[key] = value
    if not mapping:
        raise ValueError("映射规则不能为空。")
    return mapping


def replace_enum_values(df, columns, mapping):
    """按映射替换指定字段中的枚举值。"""
    result = df.copy()
    for col in columns:
        check_column(result, col)
        result[col] = result[col].apply(
            lambda v: mapping[str(v).strip()] if pd.notna(v) and str(v).strip() in mapping else v
        )
    return result


def format_numeric_columns(df, columns, decimals=2, mode="decimal"):
    """数值格式化。

    mode: decimal（保留小数位，仍为数值）、percent（百分比字符串）、scientific（科学计数法字符串）。
    """
    if mode not in ("decimal", "percent", "scientific"):
        raise ValueError(f"无效的数值格式模式：{mode}")
    result = df.copy()
    for col in columns:
        check_column(result, col)
        if not is_numeric_series(result[col]):
            raise ValueError(f"字段“{col}”不是数值型字段，无法进行数值格式化。")
        series = result[col]
        if mode == "decimal":
            result[col] = series.round(decimals)
        elif mode == "percent":
            result[col] = series.apply(lambda v: f"{v * 100:.{decimals}f}%" if pd.notna(v) else v)
        else:
            result[col] = series.apply(lambda v: f"{v:.{decimals}e}" if pd.notna(v) else v)
    return result


def standardize_dates(df, columns, with_time=False):
    """将日期字段统一为 ISO 8601 格式（YYYY-MM-DD，或 with_time=True 时 YYYY-MM-DDTHH:MM:SS）。
    无法解析的值保持原样。"""
    fmt = "%Y-%m-%dT%H:%M:%S" if with_time else "%Y-%m-%d"
    result = df.copy()
    for col in columns:
        check_column(result, col)
        parsed = pd.to_datetime(result[col], errors="coerce")
        formatted = parsed.dt.strftime(fmt)
        result[col] = formatted.where(parsed.notna(), result[col])
    return result


def process_strings(df, columns, mode):
    """字符串处理：upper/lower/title/strip/remove_spaces/filter_special。"""
    if mode not in STRING_MODES:
        raise ValueError(f"无效的字符串处理模式：{mode}")
    funcs = {
        "upper": lambda s: s.upper(),
        "lower": lambda s: s.lower(),
        "title": lambda s: s.title(),
        "strip": lambda s: s.strip(),
        "remove_spaces": lambda s: re.sub(r"\s+", "", s),
        "filter_special": lambda s: re.sub(r"[^0-9A-Za-z\u4e00-\u9fa5]", "", s),
    }
    fn = funcs[mode]
    result = df.copy()
    for col in columns:
        check_column(result, col)
        result[col] = result[col].apply(lambda v: fn(str(v)) if pd.notna(v) else v)
    return result


def row_to_column(df, key_column, value_column, delimiter=",", connector="", prefix="", suffix=""):
    """行转列（聚合）：按聚合键分组，将值字段的多行合并为一个单元格。

    每个元素文本 = prefix + 值 + suffix；相邻元素之间的拼接串 = connector + delimiter。
    返回包含 键字段 与 “值字段_合并” 两列的 DataFrame。
    """
    check_column(df, key_column)
    check_column(df, value_column)
    sep = connector + delimiter
    result_col = f"{value_column}_合并"
    rows = []
    valid = df[[key_column, value_column]].dropna(subset=[key_column])
    for key, group in valid.groupby(key_column, sort=False):
        items = [f"{prefix}{v}{suffix}" for v in group[value_column].dropna()]
        rows.append({key_column: key, result_col: sep.join(items)})
    return pd.DataFrame(rows, columns=[key_column, result_col])


def column_to_row(df, columns, connector="", prefix="", suffix="", mark="none"):
    """列转行（逐行模式）：每条记录的指定字段值按英文逗号拼接为一个字符串。

    mark: none / single（单引号）/ double（双引号），用于包裹每个元素。
    返回包含 行号 与 合并结果 两列的 DataFrame。
    """
    if mark not in MARK_CHOICES:
        raise ValueError(f"无效的文本标记方式：{mark}")
    for col in columns:
        check_column(df, col)
    quote = MARK_CHOICES[mark]
    sep = connector + ","
    outputs = []
    for _, row in df[columns].iterrows():
        items = []
        for col in columns:
            value = row[col]
            if pd.isna(value):
                continue
            items.append(f"{quote}{prefix}{value}{suffix}{quote}")
        outputs.append(sep.join(items))
    return pd.DataFrame({"行号": range(1, len(df) + 1), "合并结果": outputs})
