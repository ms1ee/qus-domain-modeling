"""Data transformation, formatting and cleaning operations.

All functions return a new DataFrame and never modify the input in place.
"""

import re
import warnings

import numpy as np
import pandas as pd

try:
    from . import analysis
except ImportError:  # loaded as a top-level module (src/ on sys.path)
    import analysis

FILL_METHODS = {
    "mean": "均值填充",
    "median": "中位数填充",
    "mode": "众数填充",
    "ffill": "前向填充",
    "bfill": "后向填充",
    "zero": "零值填充",
}

NUMERIC_MODES = {
    "decimal": "保留小数位数",
    "percent": "百分比格式",
    "scientific": "科学计数法",
}

STRING_MODES = {
    "upper": "转换为大写",
    "lower": "转换为小写",
    "title": "首字母大写",
    "strip": "去除首尾空格",
    "remove_spaces": "去除所有空格",
    "filter_special": "过滤特殊字符",
}

_STRING_FUNCS = {
    "upper": lambda s: s.upper(),
    "lower": lambda s: s.lower(),
    "title": lambda s: s.title(),
    "strip": lambda s: s.strip(),
    "remove_spaces": lambda s: re.sub(r"\s+", "", s),
    "filter_special": lambda s: re.sub(r"[^\w\s]", "", s),
}

MARK_CHARS = {"none": "", "single": "'", "double": '"'}


def _check_column(df, column):
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


# ---------------------------------------------------------------- cleaning

def handle_missing_values_fill(df, column, method):
    """Fill missing values of one column.

    method: 'mean', 'median', 'mode', 'ffill', 'bfill' or 'zero'.
    Returns the filled DataFrame.
    """
    _check_column(df, column)
    if method not in FILL_METHODS:
        raise ValueError(f"不支持的填充方式：{method}")

    result = df.copy()
    series = result[column]

    if method in ("mean", "median"):
        numeric = analysis.to_numeric_series(series)
        if numeric.dropna().empty:
            raise ValueError("该字段没有有效数值，无法使用均值或中位数填充。")
        fill_value = numeric.mean() if method == "mean" else numeric.median()
        result[column] = numeric.fillna(fill_value)
    elif method == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError("该字段没有有效取值，无法计算众数。")
        result[column] = series.fillna(modes.iloc[0])
    elif method == "ffill":
        result[column] = series.ffill()
    elif method == "bfill":
        result[column] = series.bfill()
    elif method == "zero":
        result[column] = series.fillna(0)

    return result


def delete_missing(df, columns=None, how="any"):
    """Delete records with missing values in the given columns (default: all columns)."""
    if how not in ("any", "all"):
        raise ValueError("删除方式必须为 'any' 或 'all'。")
    if columns:
        for c in columns:
            _check_column(df, c)
    return df.dropna(subset=columns or None, how=how).reset_index(drop=True)


def missing_statistics(df):
    """Return (field_table, record_table) describing missing values."""
    total_rows = len(df)
    field = pd.DataFrame({
        "字段名": [str(c) for c in df.columns],
        "缺失数量": df.isna().sum().values.astype(int),
    })
    field["缺失比例"] = (field["缺失数量"] / total_rows) if total_rows else 0.0

    per_row = df.isna().sum(axis=1)
    total_cols = df.shape[1]
    counts = per_row.value_counts().reindex(range(total_cols + 1), fill_value=0)
    record = pd.DataFrame({
        "缺失字段数": list(range(total_cols + 1)),
        "记录数": counts.values.astype(int),
    })
    record["占比"] = (record["记录数"] / total_rows) if total_rows else 0.0
    return field, record


def handle_outliers(df, column, action="mark"):
    """Handle IQR outliers in a numerical column.

    action:
        'mark'    - add boolean column "<column>_异常标记"
        'clip'    - replace outliers with the nearest IQR fence
        'missing' - replace outliers with NaN
    """
    _check_column(df, column)
    if action not in ("mark", "clip", "missing"):
        raise ValueError(f"不支持的异常值处理方式：{action}")

    lower, upper = analysis.iqr_bounds(df, column)
    values = analysis.to_numeric_series(df[column])
    mask = ((values < lower) | (values > upper)).fillna(False).astype(bool)

    result = df.copy()
    if action == "mark":
        result[f"{column}_异常标记"] = mask
    elif action == "clip":
        result[column] = values.clip(lower, upper)
    else:
        result[column] = values.mask(mask)
    return result


def zscore_normalize(df, column, new_column=None):
    """Add a Z-score normalized column (default name: "<column>_标准化")."""
    _check_column(df, column)
    values = analysis.to_numeric_series(df[column])
    mean = values.mean()
    std = values.std()
    name = new_column or f"{column}_标准化"

    result = df.copy()
    if pd.isna(std) or std == 0:
        z = pd.Series(0.0, index=values.index).where(values.notna())
    else:
        z = (values - mean) / std
    result[name] = z
    return result


# ------------------------------------------------------- row/column transform

def row_to_column(df, key_column, value_column, delimiter=",",
                  connector="", prefix="", suffix=""):
    """Aggregate value_column per key_column into one text cell per key.

    Each value is wrapped as prefix+value+suffix and items are joined by delimiter.
    If connector is non-empty, an extra column "连接文本" is added containing
    key + connector + merged text.
    """
    _check_column(df, key_column)
    _check_column(df, value_column)
    if key_column == value_column:
        raise ValueError("聚合键字段与值字段不能相同。")

    subset = df[[key_column, value_column]].dropna(subset=[key_column])
    rows = []
    for key, group in subset.groupby(key_column, sort=False):
        items = [f"{prefix}{v}{suffix}" for v in group[value_column].dropna()]
        rows.append((key, delimiter.join(items)))

    merged_col = f"{value_column}_合并"
    result = pd.DataFrame(rows, columns=[key_column, merged_col])
    if connector:
        result["连接文本"] = (result[key_column].astype(str) + connector
                              + result[merged_col].astype(str))
    return result


def column_to_row(df, value_columns, id_column=None, mark="none",
                  prefix="", suffix="", connector=""):
    """Row-by-row conversion: each (record, field) pair becomes one output row.

    Output columns: 原始行号, [id_column], 字段, 值 (and 连接文本 if connector).
    mark: 'none', 'single' (single quote) or 'double' (double quote).
    """
    if not value_columns:
        raise ValueError("请至少选择一个需要转换的字段。")
    for c in value_columns:
        _check_column(df, c)
    if id_column:
        _check_column(df, id_column)
        if id_column in value_columns:
            raise ValueError("标识字段不能同时作为转换字段。")
    if mark not in MARK_CHARS:
        raise ValueError(f"不支持的文本标记方式：{mark}")

    id_vars = [id_column] if id_column else None
    base = df.reset_index(drop=True)
    melted = base.melt(id_vars=id_vars, value_vars=list(value_columns),
                       var_name="字段", value_name="值", ignore_index=False)
    melted = melted.sort_index(kind="stable")
    melted.insert(0, "原始行号", melted.index + 1)
    melted = melted.reset_index(drop=True)

    quote = MARK_CHARS[mark]

    def _format_value(v):
        if pd.isna(v):
            return ""
        return f"{quote}{prefix}{v}{suffix}{quote}"

    melted["值"] = melted["值"].map(_format_value)
    if connector:
        melted["连接文本"] = melted["字段"].astype(str) + connector + melted["值"].astype(str)
    return melted


# ----------------------------------------------------------------- formatting

def _key_text(value):
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip()


def replace_enum_values(df, column, mapping):
    """Replace enumerated values using a {original: new} mapping. Unmapped values are kept."""
    _check_column(df, column)
    normalized = {str(k).strip(): v for k, v in mapping.items()}
    result = df.copy()

    def _replace(v):
        if pd.isna(v):
            return v
        return normalized.get(_key_text(v), v)

    result[column] = result[column].map(_replace)
    return result


def load_mapping_file(path):
    """Load a mapping table (.csv/.xlsx/.xls): column 1 = original, column 2 = new value."""
    lower = path.lower()
    if lower.endswith(".csv"):
        table = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    elif lower.endswith((".xlsx", ".xls")):
        table = pd.read_excel(path, dtype=str, keep_default_na=False)
    else:
        raise ValueError("映射表仅支持 .csv、.xlsx 或 .xls 格式。")

    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列：第1列为原值，第2列为新值。")

    mapping = {}
    for orig, new in zip(table.iloc[:, 0], table.iloc[:, 1]):
        key = str(orig).strip()
        if key == "":
            continue
        mapping[key] = str(new)
    if not mapping:
        raise ValueError("映射表中没有有效的映射关系。")
    return mapping


def format_numeric(df, column, decimals=2, mode="decimal"):
    """Numerical formatting: decimal places, percentage or scientific notation."""
    _check_column(df, column)
    if mode not in NUMERIC_MODES:
        raise ValueError(f"不支持的数值格式类型：{mode}")
    if not 0 <= decimals <= 10:
        raise ValueError("小数位数应在 0 到 10 之间。")

    values = analysis.to_numeric_series(df[column])
    result = df.copy()
    if mode == "decimal":
        result[column] = values.round(decimals)
    elif mode == "percent":
        result[column] = values.map(
            lambda v: np.nan if pd.isna(v) else f"{v * 100:.{decimals}f}%")
    else:
        result[column] = values.map(
            lambda v: np.nan if pd.isna(v) else f"{v:.{decimals}e}")
    return result


def standardize_dates(df, column, fmt="%Y-%m-%d"):
    """Convert date values to a uniform format. Unparseable values are kept as-is."""
    _check_column(df, column)
    original = df[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(original, errors="coerce")
    formatted = parsed.dt.strftime(fmt)
    result = df.copy()
    result[column] = formatted.where(parsed.notna(), original)
    return result


def string_process(df, column, mode):
    """String processing: case conversion, space removal, special character filtering."""
    _check_column(df, column)
    func = _STRING_FUNCS.get(mode)
    if func is None:
        raise ValueError(f"不支持的字符串处理方式：{mode}")
    result = df.copy()
    series = result[column].astype(object)
    result[column] = series.map(lambda v: v if pd.isna(v) else func(str(v)))
    return result


def apply_format_rules(df, rules):
    """Apply a list of stored formatting rule dicts to df, in order."""
    result = df
    for rule in rules:
        kind = rule.get("type")
        column = rule.get("column")
        if kind == "numeric":
            result = format_numeric(result, column,
                                    rule.get("decimals", 2), rule.get("mode", "decimal"))
        elif kind == "date":
            result = standardize_dates(result, column, rule.get("fmt", "%Y-%m-%d"))
        elif kind == "string":
            result = string_process(result, column, rule["mode"])
        elif kind == "mapping":
            result = replace_enum_values(result, column, rule["mapping"])
        else:
            raise ValueError(f"未知的格式规则类型：{kind}")
    return result


def describe_rule(rule):
    """Human-readable (Chinese) description of a formatting rule."""
    kind = rule.get("type")
    column = rule.get("column")
    if kind == "numeric":
        return (f"数值格式化：字段“{column}”，{NUMERIC_MODES.get(rule.get('mode'), '')}，"
                f"{rule.get('decimals', 2)} 位")
    if kind == "date":
        return f"日期标准化：字段“{column}”，格式 {rule.get('fmt')}"
    if kind == "string":
        return f"字符串处理：字段“{column}”，{STRING_MODES.get(rule.get('mode'), '')}"
    if kind == "mapping":
        return f"枚举值替换：字段“{column}”，共 {len(rule.get('mapping', {}))} 条映射"
    return f"未知规则：{kind}"
