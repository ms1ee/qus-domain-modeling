"""数据格式操作、缺失值处理与异常值处理模块。"""

import os
import re
import warnings
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

import analysis

QUOTE_MODES = ("none", "double", "single", "non_numeric")
FILL_METHODS = ("mean", "median", "mode", "ffill", "bfill", "zero")
STRING_MODES = ("upper", "lower", "title", "strip", "remove_spaces", "filter_special")
NUMERIC_FORMAT_MODES = ("fixed", "percent", "scientific")
OUTLIER_ACTIONS = ("mark", "clip", "remove", "median")
DATE_FORMATS = {
    "ISO 8601 日期 (YYYY-MM-DD)": "%Y-%m-%d",
    "ISO 8601 日期时间 (YYYY-MM-DDTHH:MM:SS)": "%Y-%m-%dT%H:%M:%S",
    "YYYY/MM/DD": "%Y/%m/%d",
    "DD/MM/YYYY": "%d/%m/%Y",
    "YYYY年MM月DD日": "%Y年%m月%d日",
}


# ---------------------------------------------------------------------------
# 行列转换
# ---------------------------------------------------------------------------

def detect_delimiter(values: pd.Series) -> str:
    """自动识别常见分隔符（逗号/分号/Tab/空格）。"""
    texts = values.dropna().astype(str).head(500)
    counts = {",": 0, ";": 0, "\t": 0, " ": 0}
    for text in texts:
        for sep in counts:
            counts[sep] += text.count(sep)
    best = max((",", ";", "\t"), key=lambda d: counts[d])
    if counts[best] > 0:
        return best
    if counts[" "] > 0:
        return " "
    return ","


def split_column_to_rows(
    df: pd.DataFrame,
    column: str,
    delimiter: str = "auto",
    prefix: str = "",
    suffix: str = "",
) -> pd.DataFrame:
    """列转行：按分隔符拆分单元格内容为多行，可添加前缀与后缀。"""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    sep = detect_delimiter(df[column]) if delimiter == "auto" else delimiter
    if sep == "":
        raise ValueError("分隔符不能为空。")

    def _split(value: Any) -> List[Any]:
        if pd.isna(value):
            return [value]
        text = str(value)
        if sep == " ":
            parts = text.split()
        else:
            parts = [p.strip() for p in text.split(sep)]
        parts = [p for p in parts if p != ""]
        return parts if parts else [np.nan]

    result = df.copy()
    result[column] = result[column].map(_split)
    result = result.explode(column, ignore_index=True)
    if prefix or suffix:
        mask = result[column].notna()
        result.loc[mask, column] = result.loc[mask, column].map(lambda v: f"{prefix}{v}{suffix}")
    return result


def pivot_rows_to_columns(df: pd.DataFrame, key_column: str, value_columns: Sequence[str]) -> pd.DataFrame:
    """行转列：以聚合键分组，将同一键下的多行值展开为多列。"""
    if key_column not in df.columns:
        raise KeyError(f"字段不存在：{key_column}")
    value_columns = list(value_columns)
    if not value_columns:
        raise ValueError("请至少选择一个值字段。")
    if key_column in value_columns:
        raise ValueError("聚合键字段不能同时作为值字段。")
    work = df[[key_column] + value_columns].dropna(subset=[key_column]).copy()
    work["__seq__"] = work.groupby(key_column).cumcount() + 1
    parts = []
    for col in value_columns:
        tmp = work[[key_column, "__seq__", col]]
        wide = tmp.pivot(index=key_column, columns="__seq__", values=col)
        wide.columns = [f"{col}_{int(c)}" for c in wide.columns]
        parts.append(wide)
    result = pd.concat(parts, axis=1).reset_index()
    return result


def join_rows_to_text(
    df: pd.DataFrame,
    columns: Sequence[str],
    delimiter: str = ",",
    connector: str = "",
    prefix: str = "",
    suffix: str = "",
    quote_mode: str = "none",
    result_column: str = "合并文本",
) -> pd.DataFrame:
    """行拼接：逐行将选中字段合并为一段文本，支持连接符、前后缀与文本标记。"""
    if not columns:
        raise ValueError("请至少选择一个字段。")
    if quote_mode not in QUOTE_MODES:
        raise ValueError("文本标记方式无效。")
    for col in columns:
        if col not in df.columns:
            raise KeyError(f"字段不存在：{col}")
    if delimiter == "":
        raise ValueError("分隔符不能为空。")

    result = df.copy()
    numeric_flags = {c: pd.api.types.is_numeric_dtype(result[c]) for c in columns}

    def _quote(text: str, is_numeric: bool) -> str:
        if quote_mode == "double" or (quote_mode == "non_numeric" and not is_numeric):
            return '"' + text.replace('"', '""') + '"'
        if quote_mode == "single":
            return "'" + text.replace("'", "''") + "'"
        return text

    def _row_text(row: pd.Series) -> str:
        items = []
        for col in columns:
            value = row[col]
            if pd.isna(value):
                continue
            body = _quote(str(value), numeric_flags[col])
            body = f"{prefix}{body}{suffix}"
            if connector:
                body = f"{col}{connector}{body}"
            items.append(body)
        return delimiter.join(items)

    if result.empty:
        result[result_column] = pd.Series(dtype=object)
    else:
        result[result_column] = result.apply(_row_text, axis=1)
    return result


# ---------------------------------------------------------------------------
# 数据格式化
# ---------------------------------------------------------------------------

def load_mapping_table(path: str) -> Dict[str, Any]:
    """读取枚举映射表：第一列为原值，第二列为新值。"""
    if not path or not os.path.isfile(path):
        raise FileNotFoundError(f"映射表文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xls"):
        table = pd.read_excel(path)
    elif ext == ".csv":
        table = pd.read_csv(path, encoding="utf-8-sig")
    else:
        raise ValueError("映射表仅支持 .xlsx、.xls 或 .csv 格式。")
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列：原值与新值。")
    mapping: Dict[str, Any] = {}
    for key, value in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(key):
            continue
        mapping[str(key).strip()] = value
    if not mapping:
        raise ValueError("映射表中没有有效的映射记录。")
    return mapping


def replace_enum(df: pd.DataFrame, column: str, mapping: Dict[str, Any], keep_unmapped: bool = True) -> pd.DataFrame:
    """枚举值替换：依据映射表替换字段中的取值。"""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    result = df.copy()

    def _map(value: Any) -> Any:
        if pd.isna(value):
            return value
        key = str(value).strip()
        if key in mapping:
            return mapping[key]
        return value if keep_unmapped else np.nan

    result[column] = result[column].map(_map)
    return result


def format_numeric(df: pd.DataFrame, column: str, decimals: int = 2, mode: str = "fixed") -> pd.DataFrame:
    """数值格式化：固定小数位、百分比或科学计数法。"""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    if mode not in NUMERIC_FORMAT_MODES:
        raise ValueError("数值格式模式无效。")
    if decimals < 0:
        raise ValueError("小数位数不能为负数。")
    result = df.copy()
    values = pd.to_numeric(result[column], errors="coerce")
    if mode == "fixed":
        result[column] = values.round(decimals)
    elif mode == "percent":
        result[column] = values.map(lambda v: f"{v * 100:.{decimals}f}%" if pd.notna(v) else np.nan)
    else:
        result[column] = values.map(lambda v: f"{v:.{decimals}e}" if pd.notna(v) else np.nan)
    return result


def standardize_dates(df: pd.DataFrame, column: str, date_format: str = "%Y-%m-%d") -> pd.DataFrame:
    """日期标准化：统一输出格式，无法识别的值保持原样。"""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    result = df.copy()

    def _to_text(value: Any) -> Any:
        if pd.isna(value):
            return value
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            try:
                ts = pd.to_datetime(value, errors="coerce")
            except (ValueError, TypeError, OverflowError):
                return value
        if pd.isna(ts):
            return value
        return ts.strftime(date_format)

    result[column] = result[column].map(_to_text)
    return result


def process_strings(df: pd.DataFrame, column: str, mode: str) -> pd.DataFrame:
    """字符串处理：大小写转换、去空格、特殊字符过滤。"""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    funcs = {
        "upper": lambda t: t.upper(),
        "lower": lambda t: t.lower(),
        "title": lambda t: t.title(),
        "strip": lambda t: t.strip(),
        "remove_spaces": lambda t: re.sub(r"\s+", "", t),
        "filter_special": lambda t: re.sub(r"[^\w\s\u4e00-\u9fff]", "", t),
    }
    if mode not in funcs:
        raise ValueError("字符串处理模式无效。")
    func = funcs[mode]
    result = df.copy()
    result[column] = result[column].map(lambda v: func(str(v)) if pd.notna(v) else v)
    return result


def describe_rule(rule: Dict[str, Any]) -> str:
    """返回格式规则的中文描述。"""
    rtype = rule.get("type")
    col = rule.get("column")
    if rtype == "enum":
        return f"枚举替换 [{col}]，映射 {len(rule['mapping'])} 项"
    if rtype == "numeric":
        return f"数值格式化 [{col}]，模式={rule['mode']}，小数位={rule['decimals']}"
    if rtype == "date":
        return f"日期标准化 [{col}]，格式={rule['date_format']}"
    if rtype == "string":
        return f"字符串处理 [{col}]，模式={rule['mode']}"
    return "未知规则"


def apply_format_rules(df: pd.DataFrame, rules: Sequence[Dict[str, Any]]) -> pd.DataFrame:
    """按顺序应用已配置的格式规则。"""
    result = df.copy()
    for rule in rules:
        col = rule.get("column")
        if col not in result.columns:
            continue
        rtype = rule.get("type")
        if rtype == "enum":
            result = replace_enum(result, col, rule["mapping"], rule.get("keep_unmapped", True))
        elif rtype == "numeric":
            result = format_numeric(result, col, rule["decimals"], rule["mode"])
        elif rtype == "date":
            result = standardize_dates(result, col, rule["date_format"])
        elif rtype == "string":
            result = process_strings(result, col, rule["mode"])
    return result


# ---------------------------------------------------------------------------
# 缺失值处理
# ---------------------------------------------------------------------------

def missing_statistics(df: pd.DataFrame) -> Dict[str, pd.DataFrame]:
    """缺失值统计：按字段维度与记录维度分别统计。"""
    total = len(df)
    field_rows = []
    for col in df.columns:
        missing = int(df[col].isna().sum())
        rate = missing / total if total else 0.0
        field_rows.append({"字段名": str(col), "缺失数": missing, "缺失比例": f"{rate:.2%}"})
    field_df = pd.DataFrame(field_rows, columns=["字段名", "缺失数", "缺失比例"])

    per_row = df.isna().sum(axis=1)
    distribution = per_row.value_counts().sort_index()
    record_rows = [
        {
            "缺失字段数": int(k),
            "记录数": int(v),
            "占比": f"{(v / total):.2%}" if total else "0.00%",
        }
        for k, v in distribution.items()
    ]
    record_df = pd.DataFrame(record_rows, columns=["缺失字段数", "记录数", "占比"])
    return {"fields": field_df, "records": record_df}


def drop_missing(df: pd.DataFrame, how: str = "any", subset: Optional[Sequence[str]] = None) -> pd.DataFrame:
    """删除缺失值记录。how='any' 表示任一缺失即删除，'all' 表示全部缺失才删除。"""
    if how not in ("any", "all"):
        raise ValueError("删除规则必须为 any 或 all。")
    subset_list = list(subset) if subset else None
    if subset_list:
        for col in subset_list:
            if col not in df.columns:
                raise KeyError(f"字段不存在：{col}")
    return df.dropna(how=how, subset=subset_list).reset_index(drop=True)


def handle_missing_values_fill(df: pd.DataFrame, column: str, method: str) -> pd.DataFrame:
    """
    缺失值填充。
    method: mean(均值), median(中位数), mode(众数), ffill(前向填充),
            bfill(后向填充), zero(填充0，仅数值型)。
    返回填充后的 DataFrame（原 DataFrame 不被修改）。
    """
    if method not in FILL_METHODS:
        raise ValueError(f"不支持的填充方法：{method}，可选值为 {', '.join(FILL_METHODS)}。")
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    result = df.copy()
    series = result[column]
    numeric = analysis.is_numeric_series(series)

    if method == "ffill":
        result[column] = series.ffill()
        return result
    if method == "bfill":
        result[column] = series.bfill()
        return result

    if method in ("mean", "median", "zero") and not numeric:
        raise ValueError(f"字段 {column} 不是数值型，无法使用该填充方法。")

    if method == "mean":
        fill = series.mean()
    elif method == "median":
        fill = series.median()
    elif method == "mode":
        modes = series.mode()
        fill = modes.iloc[0] if not modes.empty else None
    else:
        fill = 0

    if fill is None or pd.isna(fill):
        raise ValueError(f"字段 {column} 无法计算有效的填充值（可能全部为缺失）。")
    result[column] = series.fillna(fill)
    return result


# ---------------------------------------------------------------------------
# 异常值处理与 Z-score 标准化
# ---------------------------------------------------------------------------

def zscore_normalize(df: pd.DataFrame, column: str, new_column: Optional[str] = None) -> pd.DataFrame:
    """Z-score 标准化，结果写入新列（默认 字段名_zscore）。"""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    values = pd.to_numeric(df[column], errors="coerce")
    if values.notna().sum() == 0:
        raise ValueError(f"字段 {column} 没有有效的数值数据。")
    result = df.copy()
    name = new_column or f"{column}_zscore"
    result[name] = analysis.zscore_series(values)
    return result


def handle_outliers(
    df: pd.DataFrame,
    column: str,
    action: str = "mark",
    method: str = "iqr",
    threshold: Optional[float] = None,
) -> Tuple[pd.DataFrame, int]:
    """
    异常值处理。
    action: mark(新增标记列), clip(截断至边界), remove(删除记录), median(替换为中位数)。
    返回 (处理后的 DataFrame, 检出的异常值数量)。
    """
    if action not in OUTLIER_ACTIONS:
        raise ValueError("异常值处理方式无效。")
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    values = pd.to_numeric(df[column], errors="coerce")
    lower, upper = analysis.outlier_bounds(values, method, threshold)
    mask = ((values < lower) | (values > upper)).fillna(False).astype(bool)
    count = int(mask.sum())
    result = df.copy()

    if action == "mark":
        result[f"{column}_是否异常"] = mask
    elif action == "clip":
        result[column] = values.clip(lower, upper)
    elif action == "remove":
        result = result[~mask].reset_index(drop=True)
    else:
        normal_values = values[~mask]
        median = normal_values.median() if not normal_values.empty else np.nan
        result[column] = values.mask(mask, median)
    return result, count
