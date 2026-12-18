"""数据格式操作、数据清洗与转换模块。"""

import os
import re
import warnings
from typing import Any, Dict, List, Optional, Sequence, Tuple

import pandas as pd

from analysis import iqr_bounds, require_column, require_columns, to_numeric_series, zscore_series

DELIMITERS = {",": "逗号(,)", ";": "分号(;)", " ": "空格( )", "\t": "Tab制表符"}

QUOTE_MODES = {
    "none": ("", "", "不加引号"),
    "double": ('"', '"', '双引号 ""'),
    "single": ("'", "'", "单引号 ''"),
    "bracket": ("[", "]", "方括号 []"),
}

FILL_METHODS = {
    "mean": "均值",
    "median": "中位数",
    "mode": "众数",
    "zero": "填充为0",
    "ffill": "前向填充",
    "bfill": "后向填充",
}

OUTLIER_ACTIONS = {
    "mark": "标记异常值（新增标记列）",
    "clip": "截断至边界值（Winsorize）",
    "median": "替换为中位数",
    "delete": "删除异常值所在记录",
}

STRING_MODES = {
    "upper": "转换为大写",
    "lower": "转换为小写",
    "title": "首字母大写",
    "trim": "去除首尾空格",
    "remove_spaces": "去除全部空白字符",
    "remove_special": "过滤特殊字符（保留字母、数字、中文）",
}

NUMBER_FORMAT_MODES = {
    "decimal": "小数位数（数值保留）",
    "percent": "百分比（如 12.34%）",
    "scientific": "科学计数法（如 1.23e+04）",
}

ISO_DATE_PATTERN = "%Y-%m-%d"


# ---------------------------------------------------------------------------
# 行列转换模块
# ---------------------------------------------------------------------------

def rows_to_columns(df: pd.DataFrame, key_column: str, value_columns: Sequence[str],
                    connector: str = "_", prefix: str = "", suffix: str = "") -> pd.DataFrame:
    """行转列：按聚合键分组，同一键下的多行值展开为多列。

    新列名格式：前缀 + 值字段名 + 连接符 + 序号 + 后缀。
    """
    require_columns(df, [key_column, *value_columns])
    if not value_columns:
        raise ValueError("请至少选择一个值字段")
    if key_column in value_columns:
        raise ValueError("聚合键字段不能同时作为值字段")

    work = df[[key_column, *value_columns]].copy()
    work["__seq__"] = work.groupby(key_column, sort=False).cumcount() + 1

    pieces = []
    for col in value_columns:
        pivoted = work.pivot(index=key_column, columns="__seq__", values=col)
        pivoted.columns = [f"{prefix}{col}{connector}{int(seq)}{suffix}" for seq in pivoted.columns]
        pieces.append(pivoted)

    result = pd.concat(pieces, axis=1).reset_index()
    return result


def detect_delimiter(series: pd.Series) -> Optional[str]:
    """自动识别字段中最常见的分隔符（逗号/分号/空格/Tab）。无法识别时返回 None。"""
    counts = {d: 0 for d in DELIMITERS}
    for value in series.dropna().astype(str).head(500):
        for d in counts:
            counts[d] += value.count(d)
    best = max(counts, key=counts.get)
    return best if counts[best] > 0 else None


def _split_value(value: Any, delimiter: Optional[str]) -> List[Any]:
    if delimiter is None or pd.isna(value):
        return [value]
    parts = [p.strip() for p in str(value).split(delimiter)]
    parts = [p for p in parts if p != ""]
    return parts if parts else [value]


def _decorate_value(value: Any, prefix: str, suffix: str, quote_mode: str) -> Any:
    if pd.isna(value):
        return value
    left, right, _ = QUOTE_MODES[quote_mode]
    return f"{prefix}{left}{value}{right}{suffix}"


def columns_to_rows(df: pd.DataFrame, column: str, delimiter: Optional[str] = None,
                    quote_mode: str = "none", prefix: str = "", suffix: str = "") -> pd.DataFrame:
    """列转行：将字段中以分隔符连接的多个值拆分为多行。

    delimiter 为 None 时自动识别分隔符；quote_mode 为文本标记方式；
    prefix/suffix 为附加的前缀与后缀文本。
    """
    require_column(df, column)
    if quote_mode not in QUOTE_MODES:
        raise ValueError(f"不支持的文本标记方式：{quote_mode}")
    if delimiter is not None and delimiter not in DELIMITERS:
        raise ValueError("不支持的分隔符")
    if delimiter is None:
        delimiter = detect_delimiter(df[column])

    work = df.copy()
    work[column] = work[column].apply(lambda v: _split_value(v, delimiter))
    result = work.explode(column, ignore_index=True)
    result[column] = result[column].apply(lambda v: _decorate_value(v, prefix, suffix, quote_mode))
    return result


# ---------------------------------------------------------------------------
# 数据格式化模块
# ---------------------------------------------------------------------------

def load_mapping_file(path: str) -> Dict[str, str]:
    """读取枚举映射表（Excel 或 CSV），首行为表头，前两列为原值与新值。"""
    if not os.path.isfile(path):
        raise ValueError(f"映射表文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xls"):
        table = pd.read_excel(path, header=0)
    elif ext == ".csv":
        table = pd.read_csv(path, header=0, encoding="utf-8-sig")
    else:
        raise ValueError("映射表仅支持 .xlsx/.xls/.csv 格式")
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列（原值、新值）")

    mapping: Dict[str, str] = {}
    for old, new in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(old):
            continue
        mapping[str(old).strip()] = "" if pd.isna(new) else new
    if not mapping:
        raise ValueError("映射表中没有有效的映射规则")
    return mapping


def map_enum_values(df: pd.DataFrame, column: str, mapping: Dict[Any, Any]) -> pd.DataFrame:
    """枚举值替换：根据映射表替换字段中的值，未命中的值保持不变。"""
    require_column(df, column)
    str_map = {str(k): v for k, v in mapping.items()}
    result = df.copy()

    def _replace(value: Any) -> Any:
        if pd.isna(value):
            return value
        return str_map.get(str(value), value)

    result[column] = result[column].map(_replace)
    return result


def format_numeric(df: pd.DataFrame, columns: Sequence[str], mode: str = "decimal",
                   decimals: int = 2) -> pd.DataFrame:
    """数值格式化：decimal（保留小数）、percent（百分比字符串）、scientific（科学计数法字符串）。"""
    if mode not in NUMBER_FORMAT_MODES:
        raise ValueError(f"不支持的数值格式：{mode}")
    if decimals < 0:
        raise ValueError("小数位数不能为负数")
    require_columns(df, columns)
    result = df.copy()
    for col in columns:
        values = pd.to_numeric(result[col], errors="coerce")
        if mode == "decimal":
            result[col] = values.round(decimals)
        elif mode == "percent":
            result[col] = values.map(
                lambda x: f"{x * 100:.{decimals}f}%" if pd.notna(x) else x
            )
        else:
            result[col] = values.map(
                lambda x: f"{x:.{decimals}e}" if pd.notna(x) else x
            )
    return result


def standardize_dates(df: pd.DataFrame, column: str, fmt: str = "ISO") -> pd.DataFrame:
    """日期标准化。fmt 为 ISO（输出 YYYY-MM-DD）或自定义 strftime 格式（如 %Y/%m/%d）。无法解析的值保持原样。"""
    require_column(df, column)
    pattern = ISO_DATE_PATTERN if fmt.upper() in ("ISO", "ISO8601", "ISO 8601") else fmt
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(df[column], errors="coerce")
    formatted = parsed.dt.strftime(pattern)
    result = df.copy()
    result[column] = formatted.where(parsed.notna(), df[column])
    return result


def _apply_string_mode(value: Any, mode: str) -> Any:
    if pd.isna(value):
        return value
    text = str(value)
    if mode == "upper":
        return text.upper()
    if mode == "lower":
        return text.lower()
    if mode == "title":
        return text.title()
    if mode == "trim":
        return text.strip()
    if mode == "remove_spaces":
        return re.sub(r"\s+", "", text)
    if mode == "remove_special":
        return re.sub(r"[^0-9A-Za-z\u4e00-\u9fa5]", "", text)
    raise ValueError(f"不支持的字符串处理模式：{mode}")


def process_strings(df: pd.DataFrame, column: str, mode: str) -> pd.DataFrame:
    """字符串处理：大小写转换、空格去除、特殊字符过滤。"""
    require_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError(f"不支持的字符串处理模式：{mode}")
    result = df.copy()
    result[column] = result[column].map(lambda v: _apply_string_mode(v, mode))
    return result


# ---------------------------------------------------------------------------
# 数据内容清洗模块
# ---------------------------------------------------------------------------

def missing_statistics(df: pd.DataFrame) -> Tuple[pd.DataFrame, Dict[str, float]]:
    """缺失值统计：返回（按字段统计表, 按记录统计字典）。"""
    total = len(df)
    missing_counts = [int(df[c].isna().sum()) for c in df.columns]
    field_stats = pd.DataFrame({
        "字段名": [str(c) for c in df.columns],
        "缺失数": missing_counts,
        "缺失比例": [(n / total if total else 0.0) for n in missing_counts],
    })
    rows_with_missing = int(df.isna().any(axis=1).sum()) if total else 0
    record_info = {
        "总记录数": total,
        "含缺失值记录数": rows_with_missing,
        "含缺失值记录比例": (rows_with_missing / total if total else 0.0),
    }
    return field_stats, record_info


def delete_missing(df: pd.DataFrame, column: Optional[str] = None) -> pd.DataFrame:
    """删除缺失值记录。column 为 None 时删除任意字段存在缺失的记录，否则仅考虑指定字段。"""
    if column is not None:
        require_column(df, column)
        return df.dropna(subset=[column]).reset_index(drop=True)
    return df.dropna().reset_index(drop=True)


def handle_missing_values_fill(df, column, method):
    """缺失值填充。method 可选：mean（均值）、median（中位数）、mode（众数）、
    zero（填充0）、ffill（前向填充）、bfill（后向填充）。返回填充后的 DataFrame。"""
    require_column(df, column)
    if method not in FILL_METHODS:
        raise ValueError(f"不支持的填充方法：{method}")

    result = df.copy()
    series = result[column]

    if method in ("mean", "median"):
        if pd.api.types.is_numeric_dtype(series):
            numeric = series.astype(float)
        else:
            try:
                numeric = pd.to_numeric(series).astype(float)
            except (ValueError, TypeError):
                raise ValueError("该字段不是数值型，无法使用均值或中位数填充")
        if numeric.dropna().empty:
            raise ValueError("该字段没有有效数值，无法计算填充值")
        fill_value = numeric.mean() if method == "mean" else numeric.median()
        result[column] = numeric.fillna(fill_value)
    elif method == "mode":
        modes = series.dropna().mode()
        if modes.empty:
            raise ValueError("该字段没有有效值，无法计算众数")
        result[column] = series.fillna(modes.iloc[0])
    elif method == "zero":
        result[column] = series.fillna(0)
    elif method == "ffill":
        result[column] = series.ffill()
    elif method == "bfill":
        result[column] = series.bfill()
    return result


def _outlier_mask_and_bounds(df: pd.DataFrame, column: str, detect: str,
                             threshold: float) -> Tuple[pd.Series, float, float]:
    s = to_numeric_series(df, column)
    if detect == "iqr":
        _, _, lower, upper = iqr_bounds(s)
    elif detect == "zscore":
        if threshold <= 0:
            raise ValueError("Z-score 阈值必须大于0")
        clean = s.dropna()
        if clean.size < 2:
            raise ValueError("有效数据量不足，无法计算 Z-score")
        mean = clean.mean()
        std = clean.std(ddof=1)
        lower, upper = mean - threshold * std, mean + threshold * std
    else:
        raise ValueError("异常检测方法仅支持 iqr 或 zscore")
    mask = ((s < lower) | (s > upper)).fillna(False).astype(bool)
    return mask, float(lower), float(upper)


def handle_outliers(df: pd.DataFrame, column: str, detect: str = "iqr", action: str = "mark",
                    threshold: float = 3.0) -> pd.DataFrame:
    """异常值处理：标记、截断、替换为中位数或删除。"""
    require_column(df, column)
    if action not in OUTLIER_ACTIONS:
        raise ValueError(f"不支持的异常值处理方式：{action}")
    mask, lower, upper = _outlier_mask_and_bounds(df, column, detect, threshold)
    s = to_numeric_series(df, column)
    result = df.copy()

    if action == "mark":
        result[f"{column}_异常标记"] = mask.values
    elif action == "clip":
        result[column] = s.clip(lower=lower, upper=upper).values
    elif action == "median":
        median = float(s.median())
        result[column] = s.mask(mask, median).values
    elif action == "delete":
        result = result.loc[~mask.values].reset_index(drop=True)
    return result


def zscore_normalize(df: pd.DataFrame, column: str, new_column: Optional[str] = None) -> pd.DataFrame:
    """Z-score 标准化：新增标准化列（默认名为 字段名_zscore）。"""
    require_column(df, column)
    z = zscore_series(df, column)
    result = df.copy()
    result[new_column or f"{column}_zscore"] = z.values
    return result
