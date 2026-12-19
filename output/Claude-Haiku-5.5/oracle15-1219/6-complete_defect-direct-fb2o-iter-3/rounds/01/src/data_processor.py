"""Data format operations, content cleaning and format-rule application."""
import os
import re

import pandas as pd

try:
    from .analysis import iqr_bounds, zscore
except ImportError:
    from analysis import iqr_bounds, zscore

QUOTE_MARKS = {"none": "", "single": "'", "double": '"'}
MISSING_METHODS = ("mean", "median", "mode", "zero", "ffill", "bfill")
NUMBER_MODES = ("decimal", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "strip", "remove_spaces", "filter_special")
OUTLIER_ACTIONS = ("mark", "cap", "median")
DROP_HOW = ("any", "all")
RULE_KINDS = ("enum", "number", "date", "string")

NUMBER_MODE_LABELS = {"decimal": "保留小数位", "percent": "百分比", "scientific": "科学计数法"}
STRING_MODE_LABELS = {
    "upper": "转大写", "lower": "转小写", "title": "首字母大写",
    "strip": "去除首尾空格", "remove_spaces": "去除所有空格",
    "filter_special": "过滤特殊字符",
}


def check_column(df, column):
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def _as_numeric(df, column):
    """Return the column converted to numbers; raise if conversion loses content."""
    check_column(df, column)
    original = df[column]
    converted = pd.to_numeric(original, errors="coerce")
    if int(converted.isna().sum()) > int(original.isna().sum()):
        raise TypeError(f"字段“{column}”包含无法转换为数值的内容，无法执行该操作。")
    return converted


def _text(value):
    return "" if pd.isna(value) else str(value)


# ---------------------------------------------------------------- row / column transforms

def row_to_column(df, key_column, value_columns, delimiter=",", connector="",
                  prefix="", suffix=""):
    """Aggregate rows by key.

    Within a row, the selected value fields are joined with `connector`; each row
    item is wrapped with `prefix` and `suffix`; items of the same key are joined
    with `delimiter`. Output columns: key field and the aggregated result.
    """
    check_column(df, key_column)
    if isinstance(value_columns, str):
        value_columns = [value_columns]
    if not value_columns:
        raise ValueError("请至少选择一个值字段。")
    for col in value_columns:
        check_column(df, col)
    if df.empty:
        return pd.DataFrame(columns=[key_column, "合并结果"])

    items = []
    for record in df[list(value_columns)].itertuples(index=False, name=None):
        joined = connector.join(_text(v) for v in record)
        items.append(f"{prefix}{joined}{suffix}")

    work = pd.DataFrame({"__key": df[key_column].values, "__item": items})
    grouped = work.groupby("__key", sort=False, dropna=False)["__item"].agg(
        lambda s: delimiter.join(s))
    result = grouped.reset_index()
    result.columns = [key_column, "合并结果"]
    return result


def column_to_row(df, columns, delimiter=",", connector="=", prefix="", suffix="",
                  quote="none"):
    """Row-by-row mode: each record becomes one text item.

    Each field becomes prefix + field name + connector + [quote]value[quote] + suffix,
    and fields of one record are joined with `delimiter`.
    """
    if isinstance(columns, str):
        columns = [columns]
    if not columns:
        raise ValueError("请至少选择一个字段。")
    for col in columns:
        check_column(df, col)
    if quote not in QUOTE_MARKS:
        raise ValueError("文本标记方式无效。")
    mark = QUOTE_MARKS[quote]
    results = []
    for record in df[list(columns)].itertuples(index=False, name=None):
        items = [f"{prefix}{col}{connector}{mark}{_text(val)}{mark}{suffix}"
                 for col, val in zip(columns, record)]
        results.append(delimiter.join(items))
    return pd.DataFrame({"序号": list(range(1, len(results) + 1)), "转换结果": results})


# ---------------------------------------------------------------- formatting

def load_mapping_table(path):
    """Load a key-value mapping table (first column: original, second: new value)."""
    if not os.path.isfile(path):
        raise FileNotFoundError(f"映射文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        table = pd.read_csv(path, dtype=str)
    elif ext in (".xlsx", ".xls"):
        table = pd.read_excel(path, dtype=str)
    else:
        raise ValueError("映射文件仅支持 .xlsx / .xls / .csv 格式。")
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列：原值、新值。")
    mapping = {}
    for old, new in table.iloc[:, :2].itertuples(index=False, name=None):
        if pd.isna(old):
            continue
        mapping[str(old).strip()] = "" if pd.isna(new) else str(new).strip()
    if not mapping:
        raise ValueError("映射表中没有有效的映射关系。")
    return mapping


def replace_enum_values(df, column, mapping):
    """Replace enumerated values using a mapping dict; unmatched values are kept."""
    check_column(df, column)
    out = df.copy()

    def _lookup(value):
        if pd.isna(value):
            return value
        return mapping.get(str(value).strip(), value)

    out[column] = out[column].map(_lookup)
    return out


def format_numeric(df, column, mode="decimal", decimals=2):
    """Numeric formatting: decimal places, percentage or scientific notation."""
    if mode not in NUMBER_MODES:
        raise ValueError(f"不支持的数值格式化方式：{mode}")
    if not isinstance(decimals, int) or decimals < 0:
        raise ValueError("小数位数必须为非负整数。")
    numeric = _as_numeric(df, column)
    out = df.copy()
    if mode == "decimal":
        out[column] = numeric.round(decimals)
    elif mode == "percent":
        out[column] = numeric.map(
            lambda v: "" if pd.isna(v) else f"{v * 100:.{decimals}f}%")
    else:
        out[column] = numeric.map(
            lambda v: "" if pd.isna(v) else f"{v:.{decimals}e}")
    return out


def standardize_dates(df, column, fmt="%Y-%m-%d"):
    """Standardise date values to the given strftime format.

    Values that cannot be parsed are kept unchanged.
    """
    check_column(df, column)
    parsed = pd.to_datetime(df[column], errors="coerce")
    formatted = parsed.dt.strftime(fmt)
    out = df.copy()
    out[column] = formatted.where(parsed.notna(), df[column])
    return out


def process_strings(df, column, mode="strip"):
    """String processing: case conversion, space removal, special character filtering."""
    if mode not in STRING_MODES:
        raise ValueError(f"不支持的字符串处理方式：{mode}")
    check_column(df, column)

    def _transform(value):
        if not isinstance(value, str):
            return value
        if mode == "upper":
            return value.upper()
        if mode == "lower":
            return value.lower()
        if mode == "title":
            return value.title()
        if mode == "strip":
            return value.strip()
        if mode == "remove_spaces":
            return re.sub(r"\s+", "", value)
        return re.sub(r"[^\w\s]", "", value)

    out = df.copy()
    out[column] = out[column].map(_transform)
    return out


# ---------------------------------------------------------------- cleaning

def missing_statistics(df):
    """Return (field-level table, record-level summary dict)."""
    total_rows = len(df)
    missing_counts = df.isna().sum()
    field_table = pd.DataFrame({
        "字段": [str(c) for c in df.columns],
        "缺失数": [int(v) for v in missing_counts.values],
        "缺失比例": [(int(v) / total_rows if total_rows else 0.0) for v in missing_counts.values],
    })
    rows_with_missing = int(df.isna().any(axis=1).sum())
    records = {
        "总记录数": total_rows,
        "含缺失值记录数": rows_with_missing,
        "含缺失值记录比例": (rows_with_missing / total_rows if total_rows else 0.0),
    }
    return field_table, records


def drop_missing(df, how="any", columns=None):
    """Delete rows containing missing values (any/all) among the given columns."""
    if how not in DROP_HOW:
        raise ValueError("删除条件仅支持 any 或 all。")
    subset = None
    if columns:
        for col in columns:
            check_column(df, col)
        subset = list(columns)
    return df.dropna(axis=0, how=how, subset=subset).copy()


def handle_missing_values_fill(df, column, method):
    """Fill missing values of `column` using the given method; returns a new DataFrame."""
    check_column(df, column)
    if method not in MISSING_METHODS:
        raise ValueError(f"不支持的填充方式：{method}")
    out = df.copy()
    series = df[column]
    if method in ("mean", "median"):
        numeric = _as_numeric(df, column)
        fill_value = numeric.mean() if method == "mean" else numeric.median()
        if pd.isna(fill_value):
            raise ValueError("该字段没有有效数值，无法计算填充值。")
        out[column] = numeric.fillna(fill_value)
    elif method == "mode":
        modes = series.dropna().mode()
        if modes.empty:
            raise ValueError("该字段没有可用于计算众数的数据。")
        out[column] = series.fillna(modes.iloc[0])
    elif method == "zero":
        out[column] = series.fillna(0)
    elif method == "ffill":
        out[column] = series.ffill()
    else:
        out[column] = series.bfill()
    return out


def handle_outliers(df, column, action="mark"):
    """Handle IQR outliers: mark (add flag column), cap (clip to bounds) or replace by median."""
    if action not in OUTLIER_ACTIONS:
        raise ValueError(f"不支持的异常值处理方式：{action}")
    numeric = _as_numeric(df, column)
    lower, upper = iqr_bounds(numeric)
    mask = (numeric < lower) | (numeric > upper)
    out = df.copy()
    if action == "mark":
        out[f"{column}_异常标记"] = mask.astype(bool)
    elif action == "cap":
        out[column] = numeric.clip(lower=lower, upper=upper)
    else:
        out[column] = numeric.mask(mask, numeric.median())
    return out


def zscore_normalize(df, column, new_column=None):
    """Add a Z-score normalised column."""
    numeric = _as_numeric(df, column)
    out = df.copy()
    out[new_column or f"{column}_zscore"] = zscore(numeric)
    return out


# ---------------------------------------------------------------- format rules

def apply_format_rules(df, rules):
    """Apply a list of format-rule dicts in order and return a new DataFrame.

    Rule dict keys:
      enum:   kind, column, mapping
      number: kind, column, mode, decimals
      date:   kind, column, format
      string: kind, column, mode
    """
    out = df.copy()
    for rule in rules:
        kind = rule.get("kind")
        column = rule.get("column")
        if kind == "enum":
            out = replace_enum_values(out, column, rule["mapping"])
        elif kind == "number":
            out = format_numeric(out, column, rule.get("mode", "decimal"),
                                 rule.get("decimals", 2))
        elif kind == "date":
            out = standardize_dates(out, column, rule.get("format", "%Y-%m-%d"))
        elif kind == "string":
            out = process_strings(out, column, rule.get("mode", "strip"))
        else:
            raise ValueError(f"未知的格式规则类型：{kind}")
    return out


def describe_rule(rule):
    """Human-readable (Chinese) description of a format rule."""
    kind = rule.get("kind")
    column = rule.get("column")
    if kind == "enum":
        return f"枚举值替换 [{column}]，映射 {len(rule['mapping'])} 条"
    if kind == "number":
        mode = NUMBER_MODE_LABELS.get(rule.get("mode"), rule.get("mode"))
        return f"数值格式化 [{column}]，方式={mode}，小数位={rule.get('decimals', 2)}"
    if kind == "date":
        return f"日期标准化 [{column}]，格式={rule.get('format')}"
    if kind == "string":
        mode = STRING_MODE_LABELS.get(rule.get("mode"), rule.get("mode"))
        return f"字符串处理 [{column}]，方式={mode}"
    return f"未知规则 [{column}]"
