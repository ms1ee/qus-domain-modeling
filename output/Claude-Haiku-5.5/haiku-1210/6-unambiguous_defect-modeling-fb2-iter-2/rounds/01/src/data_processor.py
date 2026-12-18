"""Data formatting, row-column transformation, missing value processing."""
import os
import re
from datetime import datetime

import pandas as pd

DELIMITER_SYMBOLS = {"comma": ",", "semicolon": ";", "space": " ", "tab": "\t"}
DELIMITER_LABELS = {
    "comma": "逗号(,)",
    "semicolon": "分号(;)",
    "space": "空格( )",
    "tab": "制表符(Tab)",
}
DELIMITER_ORDER = ["comma", "semicolon", "tab", "space"]
QUOTE_MODES = ("none", "singleQuote", "doubleQuote", "minimal", "all")
QUOTE_LABELS = {
    "none": "不加引用",
    "singleQuote": "单引号包裹",
    "doubleQuote": "双引号包裹",
    "minimal": "最小化引用（仅含特殊字符时加双引号）",
    "all": "全部加双引号",
}
ISO_DATE_PATTERN = "%Y-%m-%d"
ISO_DATETIME_PATTERN = "%Y-%m-%dT%H:%M:%S"
NUMERIC_STYLES = ("decimal", "percentage", "scientific")
CASE_MODES = ("upper", "lower", "title", "none")
SPECIAL_CHAR_PATTERN = re.compile(r"[^\w\s\u4e00-\u9fff]")
DATE_LIKE_PATTERN = re.compile(
    r"^\s*(\d{4}[-/.]\d{1,2}[-/.]\d{1,2}|\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4})(\s.*)?$"
)


def _check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def detect_field_type(series):
    """Return 'numerical', 'categorical' or 'date' for a pandas Series."""
    non_null = series.dropna()
    if non_null.empty:
        return "categorical"
    if pd.api.types.is_bool_dtype(series):
        return "categorical"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    if pd.api.types.is_numeric_dtype(series):
        return "numerical"
    sample = non_null.astype(str).head(200)
    if sample.map(lambda v: bool(DATE_LIKE_PATTERN.match(v))).mean() >= 0.9:
        return "date"
    numeric = pd.to_numeric(sample, errors="coerce")
    if numeric.notna().mean() >= 0.95:
        return "numerical"
    return "categorical"


def compute_missing_statistics(df):
    """Return (by_field, by_record) missing ratios."""
    by_field = {}
    for col in df.columns:
        by_field[str(col)] = float(df[col].isna().mean()) if len(df) else 0.0
    by_record = {}
    if len(df):
        ratios = df.isna().mean(axis=1)
        for pos, value in enumerate(ratios):
            by_record[int(pos)] = float(value)
    return by_field, by_record


def delete_missing_rows(df, columns=None):
    """Delete rows containing missing values (optionally only in given columns)."""
    if columns:
        for c in columns:
            _check_column(df, c)
    return df.dropna(subset=columns).reset_index(drop=True)


def handle_missing_values_fill(df, column, method):
    """Fill missing values of a column.

    method: 'mean', 'median', 'mode', 'ffill', 'bfill', 'zero';
    any other string is used as a constant fill value.
    Returns the filled DataFrame (a copy).
    """
    _check_column(df, column)
    result = df.copy()
    series = result[column]
    text = str(method).strip()
    key = text.lower()
    if key == "":
        raise ValueError("填充方法不能为空。")
    if key in ("mean", "median"):
        numeric = pd.to_numeric(series, errors="coerce")
        if numeric.dropna().empty:
            raise ValueError(f"字段 {column} 不是可计算的数值字段，无法使用 {text} 填充。")
        fill_value = numeric.mean() if key == "mean" else numeric.median()
        result[column] = numeric.fillna(fill_value)
    elif key == "mode":
        modes = series.dropna().mode()
        if modes.empty:
            raise ValueError("该字段没有有效值，无法计算众数。")
        result[column] = series.fillna(modes.iloc[0])
    elif key == "ffill":
        result[column] = series.ffill()
    elif key == "bfill":
        result[column] = series.bfill()
    elif key == "zero":
        result[column] = series.fillna(0)
    else:
        result[column] = series.fillna(text)
    return result


def detect_delimiter(series):
    """Automatically recognise the most frequent delimiter in a text column."""
    sample = series.dropna().astype(str).head(500)
    scores = {
        name: sum(v.count(symbol) for v in sample)
        for name, symbol in DELIMITER_SYMBOLS.items()
    }
    best = max(DELIMITER_ORDER, key=lambda n: scores[n])
    return best if scores[best] > 0 else "comma"


def apply_text_marking(value, quote_mode="none", delimiter=","):
    """Apply a text-marking (quoting) mode to a value and return text."""
    if quote_mode not in QUOTE_MODES:
        raise ValueError(f"未知的文本标记方式：{quote_mode}")
    text = str(value)
    if quote_mode == "none":
        return text
    if quote_mode == "singleQuote":
        return "'" + text.replace("'", "''") + "'"
    if quote_mode in ("doubleQuote", "all"):
        return '"' + text.replace('"', '""') + '"'
    needs_quote = any(ch in text for ch in ('"', delimiter, "\n", "\r"))
    if needs_quote:
        return '"' + text.replace('"', '""') + '"'
    return text


def row_to_column(df, key, value_columns, connector="_", prefix="", suffix=""):
    """Row-to-column conversion.

    Rows sharing the same aggregation key are spread into wide columns named
    '<value column><connector><sequence>'. prefix/suffix wrap every value.
    """
    _check_column(df, key)
    if not value_columns:
        raise ValueError("请至少选择一个值字段。")
    for c in value_columns:
        _check_column(df, c)
    if key in value_columns:
        raise ValueError("聚合键不能同时作为值字段。")
    work = df[[key] + list(value_columns)].dropna(subset=[key]).copy()
    if work.empty:
        raise ValueError("没有可用于聚合的数据。")
    work["_seq"] = work.groupby(key).cumcount() + 1
    parts = []
    for col in value_columns:
        wide = work.pivot(index=key, columns="_seq", values=col)
        wide.columns = [f"{col}{connector}{int(seq)}" for seq in wide.columns]
        for c in list(wide.columns):
            wide[c] = wide[c].map(
                lambda v, p=prefix, s=suffix: f"{p}{v}{s}" if pd.notna(v) else v
            )
        parts.append(wide)
    result = pd.concat(parts, axis=1).reset_index()
    return result


def column_to_row(df, column, delimiter=None, prefix="", suffix="", quote_mode="none"):
    """Column-to-row conversion: split text in a column by a delimiter into rows.

    delimiter: name in DELIMITER_SYMBOLS, or None for automatic recognition.
    """
    _check_column(df, column)
    delimiter_name = delimiter or detect_delimiter(df[column])
    if delimiter_name not in DELIMITER_SYMBOLS:
        raise ValueError(f"未知的分隔符：{delimiter_name}")
    symbol = DELIMITER_SYMBOLS[delimiter_name]

    def split_value(v):
        if pd.isna(v):
            return []
        return [p.strip() for p in str(v).split(symbol) if p.strip()]

    split_lists = df[column].map(split_value)
    exploded = df.assign(**{column: split_lists}).explode(column)
    exploded = exploded[exploded[column].notna()].reset_index(drop=True)
    exploded[column] = exploded[column].map(
        lambda v: apply_text_marking(f"{prefix}{v}{suffix}", quote_mode, symbol)
    )
    return exploded


def join_columns_row_by_row(df, columns, delimiter=None, connector="", prefix="",
                            suffix="", quote_mode="none", target_column="合并结果"):
    """Row-by-row mode: merge several columns of each row into one text column."""
    for c in columns:
        _check_column(df, c)
    delimiter_name = delimiter or "comma"
    if delimiter_name not in DELIMITER_SYMBOLS:
        raise ValueError(f"未知的分隔符：{delimiter_name}")
    symbol = DELIMITER_SYMBOLS[delimiter_name]
    sep = f"{connector}{symbol}{connector}"

    def join_row(row):
        parts = []
        for c in columns:
            v = row[c]
            if pd.isna(v):
                continue
            parts.append(apply_text_marking(f"{prefix}{v}{suffix}", quote_mode, symbol))
        return sep.join(parts)

    result = df.copy()
    result[target_column] = [join_row(r) for r in df[columns].to_dict("records")]
    return result


def replace_enum_values(df, column, mapping):
    """Replace enumerated values using a key-value mapping. Unmatched values are kept."""
    _check_column(df, column)
    if not mapping:
        raise ValueError("映射关系不能为空。")
    result = df.copy()
    result[column] = result[column].map(
        lambda v: mapping.get(str(v).strip(), v) if pd.notna(v) else v
    )
    return result


def load_mapping_table(path):
    """Load a mapping table (csv/xlsx). First column = old value, second = new value."""
    if not os.path.isfile(path):
        raise ValueError(f"映射文件不存在：{path}")
    lower = path.lower()
    if lower.endswith(".csv"):
        try:
            table = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
        except UnicodeDecodeError:
            table = pd.read_csv(path, dtype=str, encoding="gbk")
    elif lower.endswith((".xlsx", ".xls")):
        table = pd.read_excel(path, dtype=str)
    else:
        raise ValueError("映射文件仅支持 csv 或 xlsx 格式。")
    if table.shape[1] < 2:
        raise ValueError("映射文件至少需要两列（原值、新值）。")
    mapping = {}
    for old, new in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(old):
            continue
        mapping[str(old).strip()] = "" if pd.isna(new) else str(new).strip()
    if not mapping:
        raise ValueError("映射文件中没有有效的映射关系。")
    return mapping


def parse_mapping_text(text):
    """Parse manual mapping text like 'a=b;c=d'."""
    mapping = {}
    for item in re.split(r"[;；\n]", text):
        if not item.strip():
            continue
        if "=" not in item:
            raise ValueError(f"映射格式错误：“{item.strip()}”（应为 旧值=新值）。")
        old, new = item.split("=", 1)
        if not old.strip():
            raise ValueError("映射的原值不能为空。")
        mapping[old.strip()] = new.strip()
    if not mapping:
        raise ValueError("映射关系不能为空。")
    return mapping


def format_numbers(df, column, decimal_places=2, style="decimal"):
    """Numerical formatting: decimal places, percentage or scientific notation."""
    _check_column(df, column)
    if style not in NUMERIC_STYLES:
        raise ValueError(f"未知的数值格式：{style}")
    if not isinstance(decimal_places, int) or not 0 <= decimal_places <= 10:
        raise ValueError("小数位数必须是 0-10 之间的整数。")
    result = df.copy()
    numeric = pd.to_numeric(result[column], errors="coerce")
    if numeric.notna().sum() == 0 and result[column].notna().sum() > 0:
        raise ValueError("该字段不是数值字段，无法进行数值格式化。")
    if style == "decimal":
        result[column] = numeric.round(decimal_places)
    elif style == "percentage":
        result[column] = numeric.map(
            lambda v: f"{v * 100:.{decimal_places}f}%" if pd.notna(v) else None
        )
    else:
        result[column] = numeric.map(
            lambda v: f"{v:.{decimal_places}e}" if pd.notna(v) else None
        )
    return result


def format_dates(df, column, pattern=ISO_DATE_PATTERN):
    """Standardise date values with a strftime pattern (ISO 8601 by default)."""
    _check_column(df, column)
    try:
        datetime(2000, 1, 1).strftime(pattern)
    except ValueError as exc:
        raise ValueError(f"日期格式不合法：{pattern}") from exc
    result = df.copy()
    parsed = pd.to_datetime(result[column], errors="coerce")
    if parsed.notna().sum() == 0 and result[column].notna().sum() > 0:
        raise ValueError("该字段无法被识别为日期。")
    result[column] = parsed.dt.strftime(pattern)
    return result


def process_strings(df, column, case="none", remove_spaces=False, filter_special=False):
    """String processing: case conversion, space removal, special character filtering."""
    _check_column(df, column)
    if case not in CASE_MODES:
        raise ValueError(f"未知的大小写转换方式：{case}")

    def transform(v):
        if pd.isna(v):
            return v
        text = str(v)
        if filter_special:
            text = SPECIAL_CHAR_PATTERN.sub("", text)
        if remove_spaces:
            text = re.sub(r"\s+", "", text)
        if case == "upper":
            text = text.upper()
        elif case == "lower":
            text = text.lower()
        elif case == "title":
            text = text.title()
        return text

    result = df.copy()
    result[column] = result[column].map(transform)
    return result


def describe_rule(rule):
    """Return a Chinese description of a formatting rule."""
    rtype = rule.get("type")
    field = rule.get("field")
    if rtype == "enumMapping":
        return f"枚举替换 [{field}]，共 {len(rule.get('mapping', {}))} 条映射"
    if rtype == "numberFormat":
        return f"数值格式 [{field}]，小数位 {rule.get('decimal_places', 2)}，样式 {rule.get('style', 'decimal')}"
    if rtype == "dateFormat":
        return f"日期格式 [{field}]，格式 {rule.get('pattern', ISO_DATE_PATTERN)}"
    if rtype == "stringProcessing":
        return (f"字符串处理 [{field}]，大小写 {rule.get('case', 'none')}，"
                f"去空格 {rule.get('remove_spaces', False)}，过滤特殊字符 {rule.get('filter_special', False)}")
    return f"未知规则 [{field}]"


def apply_formatting_rules(df, rules):
    """Apply a list of formatting rule dictionaries to a DataFrame."""
    result = df
    for rule in rules or []:
        rtype = rule.get("type")
        field = rule.get("field")
        if rtype == "enumMapping":
            result = replace_enum_values(result, field, rule["mapping"])
        elif rtype == "numberFormat":
            result = format_numbers(result, field, rule.get("decimal_places", 2),
                                    rule.get("style", "decimal"))
        elif rtype == "dateFormat":
            result = format_dates(result, field, rule.get("pattern", ISO_DATE_PATTERN))
        elif rtype == "stringProcessing":
            result = process_strings(result, field, rule.get("case", "none"),
                                     rule.get("remove_spaces", False),
                                     rule.get("filter_special", False))
        else:
            raise ValueError(f"未知的格式规则类型：{rtype}")
    return result
