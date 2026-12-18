"""Data format operations, missing value handling and outlier processing."""

import os
import re
import warnings
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

import analysis

MARK_MODES = ("none", "single", "double")
STRING_MODES = ("upper", "lower", "title", "strip", "remove_spaces", "remove_special")
NUMBER_MODES = ("decimal", "percent", "scientific")
FILL_METHODS = ("mean", "median", "mode", "zero", "ffill", "bfill")
OUTLIER_ACTIONS = ("mark", "clip", "nan", "median")
RESULT_COLUMN = "结果文本"


def _check_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")


def _is_numeric(series: pd.Series) -> bool:
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def _require_numeric(df: pd.DataFrame, column: str) -> None:
    _check_column(df, column)
    if not _is_numeric(df[column]):
        raise ValueError(f"字段 '{column}' 不是数值型字段。")


def _mark(value: Any, mode: str) -> str:
    text = str(value)
    if mode == "single":
        return f"'{text}'"
    if mode == "double":
        return f'"{text}"'
    return text


# ---------------------------------------------------------------- row/column transform

def row_to_column(df: pd.DataFrame, key_column: str, value_column: str,
                  delimiter: str = ", ", connector: str = ": ",
                  prefix: str = "", suffix: str = "") -> pd.DataFrame:
    """Aggregate rows sharing the same key into one row.

    Values of value_column are wrapped with prefix/suffix and joined by delimiter.
    The extra column '结果文本' contains key + connector + joined values.
    """
    _check_column(df, key_column)
    _check_column(df, value_column)
    if key_column == value_column:
        raise ValueError("聚合关键字段与值字段不能相同。")
    valid = df[[key_column, value_column]].dropna(subset=[key_column])
    records = []
    for key, group in valid.groupby(key_column, sort=False):
        items = [f"{prefix}{value}{suffix}" for value in group[value_column].dropna()]
        joined = delimiter.join(items)
        records.append({
            key_column: key,
            value_column: joined,
            RESULT_COLUMN: f"{key}{connector}{joined}",
        })
    return pd.DataFrame(records, columns=[key_column, value_column, RESULT_COLUMN])


def column_to_row(df: pd.DataFrame, columns: List[str], delimiter: str = ", ",
                  connector: str = ": ", prefix: str = "", suffix: str = "",
                  mark_mode: str = "none", id_column: Optional[str] = None) -> pd.DataFrame:
    """Row-by-row mode: each data row becomes one text line built from the selected columns.

    Each non-missing value is wrapped as prefix + marked value + suffix and joined by delimiter.
    If id_column is given, the line is id + connector + joined text.
    """
    if not columns:
        raise ValueError("请至少选择一个转换字段。")
    for col in columns:
        _check_column(df, col)
    if mark_mode not in MARK_MODES:
        raise ValueError("文本标记方式仅支持 none、single、double。")
    if id_column is not None:
        _check_column(df, id_column)
    values = {col: df[col].tolist() for col in columns}
    ids = df[id_column].tolist() if id_column is not None else None
    texts = []
    for i in range(len(df)):
        items = []
        for col in columns:
            value = values[col][i]
            if pd.isna(value):
                continue
            items.append(f"{prefix}{_mark(value, mark_mode)}{suffix}")
        text = delimiter.join(items)
        if ids is not None:
            text = f"{ids[i]}{connector}{text}"
        texts.append(text)
    if ids is not None:
        return pd.DataFrame({id_column: ids, RESULT_COLUMN: texts})
    return pd.DataFrame({RESULT_COLUMN: texts})


# ---------------------------------------------------------------- formatting

def replace_enum_values(df: pd.DataFrame, column: str, mapping: Dict) -> pd.DataFrame:
    """Replace enumerated values according to a key-value mapping."""
    _check_column(df, column)
    if not isinstance(mapping, dict) or not mapping:
        raise ValueError("映射表为空，无法进行替换。")
    result = df.copy()
    result[column] = result[column].replace(mapping)
    return result


def load_mapping_file(path: str) -> Dict:
    """Load a mapping table: first column = original value, second column = new value."""
    if not path or not os.path.isfile(path):
        raise ValueError("映射表文件不存在，请检查路径。")
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext == ".csv":
            try:
                table = pd.read_csv(path, encoding="utf-8-sig")
            except UnicodeDecodeError:
                table = pd.read_csv(path, encoding="gbk")
        elif ext in (".xlsx", ".xls"):
            table = pd.read_excel(path)
        else:
            raise ValueError("映射表仅支持 .xlsx、.xls 或 .csv 格式。")
    except ImportError as exc:
        raise ValueError("读取 .xls 文件需要安装 xlrd 库。") from exc
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列（第一列原值，第二列新值）。")
    mapping: Dict = {}
    for old, new in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(old) or pd.isna(new):
            continue
        mapping[old] = new
    if not mapping:
        raise ValueError("映射表中没有有效的映射关系。")
    return mapping


def format_numeric(df: pd.DataFrame, column: str, decimals: int = 2,
                   mode: str = "decimal") -> pd.DataFrame:
    """Numerical formatting: decimal places, percentage or scientific notation."""
    _require_numeric(df, column)
    if mode not in NUMBER_MODES:
        raise ValueError("数值格式仅支持 decimal、percent、scientific。")
    if decimals is None:
        decimals = 2
    if not isinstance(decimals, int) or decimals < 0 or decimals > 10:
        raise ValueError("小数位数应为 0-10 之间的整数。")
    result = df.copy()
    s = result[column]
    if mode == "decimal":
        result[column] = s.round(decimals)
    elif mode == "percent":
        result[column] = s.map(
            lambda v: np.nan if pd.isna(v) else f"{v * 100:.{decimals}f}%")
    else:
        result[column] = s.map(
            lambda v: np.nan if pd.isna(v) else f"{v:.{decimals}e}")
    return result


def standardize_dates(df: pd.DataFrame, column: str, fmt: str = "%Y-%m-%d") -> pd.DataFrame:
    """Parse the column as dates and output them with a uniform format.

    Numeric columns are interpreted as YYYYMMDD integers.
    Unparseable values become empty.
    """
    _check_column(df, column)
    if not fmt:
        raise ValueError("请指定目标日期格式。")
    result = df.copy()
    source = result[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        if _is_numeric(source):
            text = source.map(
                lambda v: np.nan if pd.isna(v)
                else (str(int(v)) if float(v).is_integer() else str(v)))
            parsed = pd.to_datetime(text, format="%Y%m%d", errors="coerce")
        else:
            parsed = pd.to_datetime(source, errors="coerce")
    result[column] = parsed.dt.strftime(fmt)
    return result


def process_strings(df: pd.DataFrame, column: str, mode: str) -> pd.DataFrame:
    """String processing: case conversion, space removal and special character filtering."""
    _check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError("字符串处理方式不支持，可选：" + "、".join(STRING_MODES))

    def _convert(value):
        if pd.isna(value):
            return np.nan
        text = str(value)
        if mode == "upper":
            return text.upper()
        if mode == "lower":
            return text.lower()
        if mode == "title":
            return text.title()
        if mode == "strip":
            return text.strip()
        if mode == "remove_spaces":
            return re.sub(r"\s+", "", text)
        return re.sub(r"[^\w\s]", "", text)

    result = df.copy()
    result[column] = result[column].map(_convert)
    return result


def delete_missing_values(df: pd.DataFrame, how: str = "any",
                          subset: Optional[List[str]] = None) -> pd.DataFrame:
    """Delete records with missing values (how='any' or 'all')."""
    if how not in ("any", "all"):
        raise ValueError("删除规则仅支持 any 或 all。")
    if subset:
        for col in subset:
            _check_column(df, col)
    return df.dropna(how=how, subset=subset).reset_index(drop=True)


def apply_format_rules(df: pd.DataFrame, rules: Dict[str, Dict]) -> pd.DataFrame:
    """Apply configured export formatting rules.

    rules keys: 'enum' {col: mapping}, 'string' {col: mode},
    'date' {col: format}, 'number' {col: {'decimals': int, 'mode': str}}.
    """
    result = df.copy()
    for column, mapping in (rules.get("enum") or {}).items():
        if column in result.columns and mapping:
            result = replace_enum_values(result, column, mapping)
    for column, mode in (rules.get("string") or {}).items():
        if column in result.columns:
            result = process_strings(result, column, mode)
    for column, fmt in (rules.get("date") or {}).items():
        if column in result.columns:
            result = standardize_dates(result, column, fmt)
    for column, cfg in (rules.get("number") or {}).items():
        if column in result.columns and _is_numeric(result[column]):
            result = format_numeric(result, column, cfg.get("decimals", 2),
                                    cfg.get("mode", "decimal"))
    return result


# ---------------------------------------------------------------- missing values

def missing_value_statistics(df: pd.DataFrame) -> Dict[str, Any]:
    """Missing value statistics by field and by record."""
    total = len(df)
    null_mask = df.isna()
    counts = null_mask.sum()
    by_field = pd.DataFrame({
        "字段名": [str(c) for c in df.columns],
        "缺失数量": [int(counts[c]) for c in df.columns],
        "缺失比例(%)": [round(int(counts[c]) / total * 100, 2) if total else 0.0
                        for c in df.columns],
    })
    row_missing = null_mask.sum(axis=1)
    dist = row_missing.value_counts().sort_index()
    by_record = pd.DataFrame({
        "缺失字段数": [int(v) for v in dist.index],
        "记录数": [int(v) for v in dist.values],
    })
    return {
        "total_records": total,
        "records_with_missing": int((row_missing > 0).sum()),
        "by_field": by_field,
        "by_record": by_record,
    }


def handle_missing_values_fill(df, column, method):
    """Fill missing values of a column.

    method: 'mean', 'median', 'mode', 'zero', 'ffill', 'bfill'.
    Returns the filled DataFrame (a copy).
    """
    _check_column(df, column)
    method = str(method).strip().lower()
    if method not in FILL_METHODS:
        raise ValueError("不支持的填充方式，可选：" + "、".join(FILL_METHODS))
    result = df.copy()
    s = result[column]
    if method in ("mean", "median", "zero") and not _is_numeric(s):
        raise ValueError("均值、中位数和零值填充仅适用于数值型字段。")
    if method == "mean":
        result[column] = s.fillna(s.mean())
    elif method == "median":
        result[column] = s.fillna(s.median())
    elif method == "mode":
        modes = s.mode(dropna=True)
        if not modes.empty:
            result[column] = s.fillna(modes.iloc[0])
    elif method == "zero":
        result[column] = s.fillna(0)
    elif method == "ffill":
        result[column] = s.ffill()
    else:
        result[column] = s.bfill()
    return result


# ---------------------------------------------------------------- outliers and scaling

def add_zscore_column(df: pd.DataFrame, column: str, new_column: Optional[str] = None) -> pd.DataFrame:
    """Add a Z-score normalized column: (x - mean) / std (population std)."""
    _require_numeric(df, column)
    name = new_column or f"{column}_zscore"
    s = df[column].astype(float)
    std = s.std(ddof=0)
    mean = s.mean()
    result = df.copy()
    if pd.isna(std) or std == 0:
        z = pd.Series(0.0, index=df.index)
    else:
        z = (s - mean) / std
    result[name] = z.where(s.notna())
    return result


def handle_outliers(df: pd.DataFrame, column: str, action: str = "mark") -> pd.DataFrame:
    """Handle IQR outliers: mark (add flag column), clip, nan (set empty) or median."""
    _require_numeric(df, column)
    if action not in OUTLIER_ACTIONS:
        raise ValueError("异常值处理方式仅支持 mark、clip、nan、median。")
    _, _, lower, upper = analysis.compute_iqr_bounds(df, column)
    s = df[column].astype(float)
    mask = s.notna() & ((s < lower) | (s > upper))
    result = df.copy()
    if action == "mark":
        result[f"{column}_是否异常"] = mask
    elif action == "clip":
        result[column] = s.clip(lower, upper)
    elif action == "nan":
        result.loc[mask, column] = np.nan
    else:
        result.loc[mask, column] = float(s.median())
    return result
