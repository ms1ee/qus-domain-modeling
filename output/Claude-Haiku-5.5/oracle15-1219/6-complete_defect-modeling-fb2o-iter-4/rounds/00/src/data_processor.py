"""Data format operations (row/column transformation, formatting, mapping,
string processing) and missing value handling."""

import os
import re
import warnings
from dataclasses import dataclass, field
from datetime import datetime

import pandas as pd

TEXT_MARK_MAP = {"single": "'", "double": '"', "none": ""}
FILL_METHODS = ("mean", "median", "mode", "ffill", "bfill")
NUMERIC_FORMAT_MODES = ("decimal", "percent", "scientific")
STRING_PROCESSING_MODES = ("upper", "lower", "title", "trim", "remove_spaces", "remove_special")
RULE_TYPES = ("mapping", "numeric", "date", "string")
SPECIAL_CHAR_PATTERN = re.compile(r"[^0-9A-Za-z\u4e00-\u9fff\s]")
WHITESPACE_PATTERN = re.compile(r"\s+")
MAX_DECIMAL_PLACES = 10


def value_to_text(value):
    """Convert a cell value to text; missing values become an empty string."""
    if value is None:
        return ""
    if not isinstance(value, str):
        try:
            if pd.isna(value):
                return ""
        except (TypeError, ValueError):
            pass
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _check_columns(df, *columns):
    if df is None:
        raise ValueError("没有可处理的数据。")
    for column in columns:
        if column not in df.columns:
            raise ValueError(f"字段不存在：{column}")


def _as_numeric(series, column):
    if pd.api.types.is_numeric_dtype(series):
        return series.astype(float)
    numeric = pd.to_numeric(series, errors="coerce")
    if int(numeric.isna().sum()) > int(series.isna().sum()):
        raise ValueError(f"字段“{column}”包含非数值内容，无法使用该方法。")
    return numeric


# ---------------------------------------------------------------------------
# Missing value handling
# ---------------------------------------------------------------------------

def handle_missing_values_fill(df, column, method):
    """Fill missing values of `column` using `method`.

    method: "mean", "median", "mode", "ffill" or "bfill".
    Returns a new DataFrame with the filled column.
    """
    _check_columns(df, column)
    if method not in FILL_METHODS:
        raise ValueError(f"不支持的填充方法：{method}")

    result = df.copy()
    series = result[column]

    if method in ("mean", "median"):
        numeric = _as_numeric(series, column)
        fill_value = numeric.mean() if method == "mean" else numeric.median()
        if pd.isna(fill_value):
            raise ValueError("该字段没有可用于计算的数值，无法填充。")
        result[column] = numeric.fillna(fill_value)
    elif method == "mode":
        modes = series.dropna().mode()
        if modes.empty:
            raise ValueError("该字段没有有效值，无法计算众数。")
        result[column] = series.fillna(modes.iloc[0])
    elif method == "ffill":
        result[column] = series.ffill()
    else:
        result[column] = series.bfill()
    return result


def drop_missing_rows(df, columns=None):
    """Delete records containing missing values (in `columns` or in any column)."""
    if columns:
        _check_columns(df, *columns)
        result = df.dropna(subset=list(columns))
    else:
        result = df.dropna()
    return result.reset_index(drop=True)


# ---------------------------------------------------------------------------
# Row / column transformation
# ---------------------------------------------------------------------------

def row_to_column(df, key_column, value_column, delimiter=",", prefix="", suffix="", connector=""):
    """Aggregate rows by key: values sharing a key are merged into one text cell.

    Result columns: [key_column, "合并结果"], where 合并结果 is
    key + connector + delimiter-joined (prefix + value + suffix) items.
    """
    _check_columns(df, key_column, value_column)
    if key_column == value_column:
        raise ValueError("聚合字段与值字段不能相同。")

    valid = df[[key_column, value_column]].dropna(subset=[key_column])
    records = []
    for key, group in valid.groupby(key_column, sort=False):
        items = [f"{prefix}{value_to_text(v)}{suffix}"
                 for v in group[value_column] if not pd.isna(v)]
        merged = delimiter.join(items)
        records.append({key_column: key, "合并结果": f"{key}{connector}{merged}"})
    return pd.DataFrame(records, columns=[key_column, "合并结果"])


def column_to_row(df, columns, delimiter=",", connector="", prefix="", suffix="", text_mark="none"):
    """Row-by-row mode: each row's selected fields are merged into one text line.

    Each item is "<field><connector><mark><value><mark>" (the field label is
    omitted when connector is empty). Items are joined by `delimiter` and
    wrapped with `prefix` / `suffix`. text_mark: "single", "double" or "none".
    Result columns: ["行号", "合并结果"].
    """
    if not columns:
        raise ValueError("请至少选择一个字段。")
    _check_columns(df, *columns)
    if text_mark not in TEXT_MARK_MAP:
        raise ValueError(f"不支持的文本标记方式：{text_mark}")
    mark = TEXT_MARK_MAP[text_mark]

    records = []
    for row_no, (_, row) in enumerate(df[list(columns)].iterrows(), start=1):
        items = []
        for column in columns:
            text = value_to_text(row[column])
            label = f"{column}{connector}" if connector else ""
            items.append(f"{label}{mark}{text}{mark}")
        records.append({"行号": row_no, "合并结果": f"{prefix}{delimiter.join(items)}{suffix}"})
    return pd.DataFrame(records, columns=["行号", "合并结果"])


# ---------------------------------------------------------------------------
# Formatting
# ---------------------------------------------------------------------------

def load_mapping_table(file_path):
    """Load a key-value mapping table (first column: original, second: replacement)."""
    if not file_path or not os.path.isfile(file_path):
        raise ValueError("映射文件不存在。")
    extension = os.path.splitext(file_path)[1].lower()
    if extension == ".csv":
        table = pd.read_csv(file_path, dtype=str)
    elif extension in (".xlsx", ".xls"):
        table = pd.read_excel(file_path, dtype=str)
    else:
        raise ValueError("映射文件仅支持 .csv、.xlsx 或 .xls 格式。")
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列（原值、替换值）。")
    mapping = {}
    for key, value in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(key):
            continue
        mapping[str(key).strip()] = "" if pd.isna(value) else str(value).strip()
    if not mapping:
        raise ValueError("映射表中没有有效的键值记录。")
    return mapping


def apply_value_mapping(df, column, mapping):
    """Replace enumerated values of `column` according to `mapping`."""
    _check_columns(df, column)
    result = df.copy()
    result[column] = result[column].map(
        lambda x: mapping.get(value_to_text(x).strip(), x) if not pd.isna(x) else x
    )
    return result


def format_numeric(df, column, decimal_places=2, mode="decimal"):
    """Format numeric values: decimal places, percentage or scientific notation."""
    _check_columns(df, column)
    if mode not in NUMERIC_FORMAT_MODES:
        raise ValueError(f"不支持的数值格式：{mode}")
    if not isinstance(decimal_places, int) or not 0 <= decimal_places <= MAX_DECIMAL_PLACES:
        raise ValueError(f"小数位数必须在 0 到 {MAX_DECIMAL_PLACES} 之间。")

    result = df.copy()
    numeric = pd.to_numeric(result[column], errors="coerce")
    if mode == "decimal":
        result[column] = numeric.round(decimal_places)
    elif mode == "percent":
        result[column] = numeric.map(
            lambda x: f"{x * 100:.{decimal_places}f}%" if pd.notna(x) else None)
    else:
        result[column] = numeric.map(
            lambda x: f"{x:.{decimal_places}e}" if pd.notna(x) else None)
    return result


def _is_valid_date_format(date_format):
    if not date_format:
        return False
    try:
        datetime(2024, 1, 31).strftime(date_format)
        return True
    except ValueError:
        return False


def standardize_dates(df, column, date_format="%Y-%m-%d"):
    """Parse dates and output them in a unified format. Unparseable values are kept."""
    _check_columns(df, column)
    if not _is_valid_date_format(date_format):
        raise ValueError(f"无效的日期格式：{date_format}")

    result = df.copy()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(result[column], errors="coerce")
    formatted = parsed.dt.strftime(date_format)
    result[column] = result[column].where(parsed.isna(), formatted)
    return result


def process_strings(df, column, mode="trim"):
    """String processing: case conversion, space removal, special character filtering."""
    _check_columns(df, column)
    if mode not in STRING_PROCESSING_MODES:
        raise ValueError(f"不支持的字符串处理方式：{mode}")

    functions = {
        "upper": lambda s: s.upper(),
        "lower": lambda s: s.lower(),
        "title": lambda s: s.title(),
        "trim": lambda s: s.strip(),
        "remove_spaces": lambda s: WHITESPACE_PATTERN.sub("", s),
        "remove_special": lambda s: SPECIAL_CHAR_PATTERN.sub("", s),
    }
    function = functions[mode]
    result = df.copy()
    result[column] = result[column].map(
        lambda x: function(value_to_text(x)) if not pd.isna(x) else x)
    return result


@dataclass
class FormattingRule:
    """A reusable formatting rule that can be applied to a field."""

    field_name: str
    rule_type: str
    decimal_places: int = 2
    numeric_mode: str = "decimal"
    date_format: str = "%Y-%m-%d"
    string_mode: str = "trim"
    mapping: dict = field(default_factory=dict)

    def describe(self):
        if self.rule_type == "mapping":
            detail = f"映射 {len(self.mapping)} 条"
        elif self.rule_type == "numeric":
            detail = f"数值格式={self.numeric_mode}, 小数位={self.decimal_places}"
        elif self.rule_type == "date":
            detail = f"日期格式={self.date_format}"
        else:
            detail = f"字符串处理={self.string_mode}"
        return f"字段[{self.field_name}] 类型[{self.rule_type}] {detail}"


def apply_formatting_rule(df, rule):
    """Apply a single FormattingRule and return a new DataFrame."""
    if rule.rule_type not in RULE_TYPES:
        raise ValueError(f"不支持的规则类型：{rule.rule_type}")
    if rule.rule_type == "mapping":
        return apply_value_mapping(df, rule.field_name, rule.mapping)
    if rule.rule_type == "numeric":
        return format_numeric(df, rule.field_name, rule.decimal_places, rule.numeric_mode)
    if rule.rule_type == "date":
        return standardize_dates(df, rule.field_name, rule.date_format)
    return process_strings(df, rule.field_name, rule.string_mode)


def apply_formatting_rules(df, rules):
    """Apply all rules whose field exists in df. Returns a new DataFrame."""
    result = df.copy()
    for rule in rules or []:
        if rule.field_name in result.columns:
            result = apply_formatting_rule(result, rule)
    return result
