"""Data format operations (row/column transformation, formatting) and data cleaning operations."""
import os
import re
import warnings
from dataclasses import dataclass
from typing import Optional

import pandas as pd

from analysis import check_column, compute_iqr_bounds, compute_zscores, to_numeric_series
from excel_io import as_numeric, classify_field, _parse_dates

DELIMITERS = {"comma": ",", "semicolon": ";", "space": " ", "tab": "\t"}
AUTO_CANDIDATES = [",", ";", "\t", " "]
QUALIFIER_MODES = ("none", "single", "double", "all")
NUMERIC_FORMATS = ("decimal", "percentage", "scientific")
STRING_MODES = ("caseConversion", "spaceRemoval", "specialCharFilter")
CASE_STYLES = ("upper", "lower", "title")
RULE_TYPES = ("enumReplacement", "numericFormat", "dateFormat", "stringProcessing")


@dataclass
class FormattingRule:
    ruleType: str
    column: str
    decimalPlaces: int = 2
    numericFormat: str = "decimal"
    dateFormat: str = "iso"
    stringMode: str = "caseConversion"
    caseStyle: str = "upper"
    mapping: Optional[dict] = None
    mappingPath: str = ""

    def describe(self) -> str:
        if self.ruleType == "enumReplacement":
            detail = f"映射表 {self.mappingPath or '自定义'}（{len(self.mapping or {})} 条）"
        elif self.ruleType == "numericFormat":
            detail = f"{self.numericFormat}，小数位 {self.decimalPlaces}"
        elif self.ruleType == "dateFormat":
            detail = f"格式 {self.dateFormat}"
        else:
            detail = self.stringMode
            if self.stringMode == "caseConversion":
                detail += f"/{self.caseStyle}"
        return f"[{self.ruleType}] 字段 {self.column}: {detail}"


def handle_missing_values_fill(df: pd.DataFrame, column, method) -> pd.DataFrame:
    """Fill missing values of a column.

    method: "mean" / "median" (numerical only), "mode", "ffill", "bfill",
            or "constant:<value>" for a fixed fill value.
    Returns a new DataFrame; the input is not modified.
    """
    check_column(df, column)
    result = df.copy()
    series = result[column]
    method_text = str(method).strip()
    lowered = method_text.lower()

    if lowered in ("mean", "median"):
        if classify_field(series) != "numerical":
            raise ValueError("均值/中位数填充仅适用于数值字段。")
        values = as_numeric(series)
        fill = values.mean() if lowered == "mean" else values.median()
        if pd.isna(fill):
            raise ValueError("该字段没有有效数值，无法计算填充值。")
        result[column] = values.fillna(float(fill))
    elif lowered == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError("该字段没有可用于众数填充的值。")
        result[column] = series.fillna(modes.iloc[0])
    elif lowered in ("ffill", "bfill"):
        result[column] = series.ffill() if lowered == "ffill" else series.bfill()
    elif lowered.startswith("constant:"):
        raw = method_text[len("constant:"):]
        if classify_field(series) == "numerical":
            try:
                value = float(raw)
            except ValueError as exc:
                raise ValueError("数值字段的固定填充值必须是数字。") from exc
            result[column] = as_numeric(series).fillna(value)
        else:
            result[column] = series.fillna(raw)
    else:
        raise ValueError(
            "不支持的填充方法，可选：mean、median、mode、ffill、bfill、constant:<值>。"
        )
    return result


def row_to_column(df: pd.DataFrame, key_column, value_columns, connector: str = "_",
                  prefix: str = "", suffix: str = "") -> pd.DataFrame:
    """Row-to-column conversion.

    Rows sharing the same aggregation key are merged into one row. The values of each
    selected value column are spread into new columns named
    f"{prefix}{column}{connector}{sequence}{suffix}".
    """
    check_column(df, key_column)
    value_columns = list(value_columns)
    if not value_columns:
        raise ValueError("请至少选择一个值字段。")
    for col in value_columns:
        check_column(df, col)
        if col == key_column:
            raise ValueError("值字段不能与聚合键字段相同。")

    work = df[df[key_column].notna()].copy()
    seq_col = "__seq__"
    work[seq_col] = work.groupby(key_column).cumcount() + 1
    other_cols = [c for c in df.columns if c != key_column and c not in value_columns]
    base = work.drop_duplicates(subset=key_column, keep="first").set_index(key_column)[other_cols]

    pieces = [base]
    for col in value_columns:
        wide = work.pivot(index=key_column, columns=seq_col, values=col)
        wide.columns = [f"{prefix}{col}{connector}{int(c)}{suffix}" for c in wide.columns]
        pieces.append(wide)
    return pd.concat(pieces, axis=1).reset_index()


OUTPUT_DELIMITER_HINT = ","


def split_items(text: str, delimiter: str) -> list:
    if delimiter == " ":
        parts = text.split()
    else:
        parts = [p.strip() for p in text.split(delimiter)]
    return [p for p in parts if p != ""]


def detect_delimiter(series: pd.Series) -> str:
    """Automatically recognise the most frequent delimiter (comma, semicolon, Tab or space)."""
    counts = {d: 0 for d in AUTO_CANDIDATES}
    for value in series.dropna().astype(str).head(1000):
        for d in AUTO_CANDIDATES:
            counts[d] += value.count(d)
    best = max(counts, key=counts.get)
    if counts[best] == 0:
        raise ValueError("无法自动识别分隔符，请手动指定（逗号/分号/空格/Tab）。")
    return best


def apply_text_qualifier(text: str, mode: str, delimiter: str = ",") -> str:
    """Apply a text marking mode.

    none:   no marking.
    single: always wrap with single quotes.
    double: wrap with double quotes only when needed (delimiter, quote or newline present).
    all:    always wrap with double quotes.
    """
    if mode == "none":
        return text
    if mode == "single":
        return "'" + text.replace("'", "''") + "'"
    if mode == "double":
        needs = (delimiter in text) or ('"' in text) or ("\n" in text)
        if not needs:
            return text
        return '"' + text.replace('"', '""') + '"'
    if mode == "all":
        return '"' + text.replace('"', '""') + '"'
    raise ValueError("文本标识模式无效。")


def column_to_row(df: pd.DataFrame, column, delimiter: str = "auto", text_qualifier: str = "none",
                  connector: str = "_", prefix: str = "", suffix: str = "") -> pd.DataFrame:
    """Column-to-row (row-by-row) conversion.

    Each delimited value in `column` is expanded into its own row. A position column named
    f"{column}{connector}index" records the item's order within the original cell.
    prefix/suffix wrap every item and the text qualifier is applied afterwards.
    """
    check_column(df, column)
    qualifier = text_qualifier.lower()
    if qualifier not in QUALIFIER_MODES:
        raise ValueError("文本标识模式无效，可选：none、single、double、all。")
    key = delimiter.lower()
    if key == "auto":
        delim = detect_delimiter(df[column])
    elif key in DELIMITERS:
        delim = DELIMITERS[key]
    else:
        raise ValueError("分隔符无效，可选：auto、comma、semicolon、space、tab。")

    seq_col = f"{column}{connector}index"
    columns = []
    for c in df.columns:
        columns.append(c)
        if c == column:
            columns.append(seq_col)

    records = []
    for row in df.to_dict("records"):
        raw = row[column]
        items = [None] if pd.isna(raw) else (split_items(str(raw), delim) or [None])
        for pos, item in enumerate(items, 1):
            new_row = dict(row)
            if item is None:
                new_row[column] = None
            else:
                new_row[column] = apply_text_qualifier(f"{prefix}{item}{suffix}", qualifier, delim)
            new_row[seq_col] = pos
            records.append(new_row)
    return pd.DataFrame(records, columns=columns)


def load_mapping_table(file_path: str) -> dict:
    """Load an enumeration mapping table. First row is a header; column 1 = original, column 2 = new."""
    ext = os.path.splitext(file_path)[1].lower()
    try:
        if ext == ".csv":
            table = pd.read_csv(file_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
        elif ext in (".xlsx", ".xls"):
            table = pd.read_excel(file_path, dtype=str)
        else:
            raise ValueError("映射表仅支持 .csv、.xlsx 或 .xls 格式。")
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"读取映射表失败：{exc}") from exc
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列（原值、新值）。")
    table = table.fillna("")
    mapping = {}
    for old, new in zip(table.iloc[:, 0], table.iloc[:, 1]):
        old_text = str(old).strip()
        if old_text:
            mapping[old_text] = str(new).strip()
    if not mapping:
        raise ValueError("映射表中没有有效的映射条目。")
    return mapping


def replace_enum_values(df: pd.DataFrame, column, mapping: dict) -> pd.DataFrame:
    check_column(df, column)
    result = df.copy()
    result[column] = result[column].map(
        lambda v: mapping.get(str(v).strip(), v) if pd.notna(v) else v
    )
    return result


def format_numeric(df: pd.DataFrame, column, numeric_format: str = "decimal",
                   decimal_places: int = 2) -> pd.DataFrame:
    if numeric_format not in NUMERIC_FORMATS:
        raise ValueError("数值格式无效，可选：decimal、percentage、scientific。")
    if not 0 <= int(decimal_places) <= 10:
        raise ValueError("小数位数应在 0 到 10 之间。")
    d = int(decimal_places)
    values = to_numeric_series(df, column)
    result = df.copy()
    if numeric_format == "decimal":
        result[column] = values.round(d)
    elif numeric_format == "percentage":
        result[column] = values.map(lambda x: f"{x * 100:.{d}f}%" if pd.notna(x) else None)
    else:
        result[column] = values.map(lambda x: f"{x:.{d}e}" if pd.notna(x) else None)
    return result


def standardize_dates(df: pd.DataFrame, column, date_format: str = "iso") -> pd.DataFrame:
    """Standardise dates. "iso" gives YYYY-MM-DD (ISO 8601); otherwise a strftime format is used.
    Values that cannot be parsed are kept unchanged."""
    check_column(df, column)
    series = df[column]
    parsed = _parse_dates(series)
    fmt = "%Y-%m-%d" if str(date_format).lower() == "iso" else str(date_format)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        formatted = parsed.dt.strftime(fmt)
    result = df.copy()
    result[column] = formatted.where(parsed.notna(), series)
    return result


def process_strings(df: pd.DataFrame, column, mode: str, case_style: str = "upper") -> pd.DataFrame:
    """String processing: case conversion, space removal, special character filtering."""
    check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError("字符串处理模式无效。")
    if mode == "caseConversion" and case_style not in CASE_STYLES:
        raise ValueError("大小写转换方式无效，可选：upper、lower、title。")

    def transform(value):
        if pd.isna(value):
            return value
        text = str(value)
        if mode == "caseConversion":
            if case_style == "upper":
                return text.upper()
            if case_style == "lower":
                return text.lower()
            return text.title()
        if mode == "spaceRemoval":
            return re.sub(r"\s+", "", text)
        return re.sub(r"[^\w\s]", "", text)

    result = df.copy()
    result[column] = result[column].map(transform)
    return result


def apply_formatting_rules(df: pd.DataFrame, rules) -> pd.DataFrame:
    """Apply a list of FormattingRule objects in order."""
    result = df
    for rule in rules:
        if rule.ruleType == "enumReplacement":
            if not rule.mapping:
                raise ValueError("枚举替换规则缺少映射表。")
            result = replace_enum_values(result, rule.column, rule.mapping)
        elif rule.ruleType == "numericFormat":
            result = format_numeric(result, rule.column, rule.numericFormat, rule.decimalPlaces)
        elif rule.ruleType == "dateFormat":
            result = standardize_dates(result, rule.column, rule.dateFormat)
        elif rule.ruleType == "stringProcessing":
            result = process_strings(result, rule.column, rule.stringMode, rule.caseStyle)
        else:
            raise ValueError(f"不支持的格式化规则类型：{rule.ruleType}")
    return result


def delete_missing_values(df: pd.DataFrame, columns=None, how: str = "any") -> pd.DataFrame:
    """Delete records with missing values in the given columns (all columns when None)."""
    if how not in ("any", "all"):
        raise ValueError("删除规则无效，应为 any 或 all。")
    if columns:
        for col in columns:
            check_column(df, col)
    return df.dropna(subset=list(columns) if columns else None, how=how).reset_index(drop=True)


def mark_outliers_iqr(df: pd.DataFrame, column, multiplier: float = 1.5) -> pd.DataFrame:
    """Add a boolean column f"{column}_outlier" marking IQR outliers."""
    values = to_numeric_series(df, column)
    lower, upper = compute_iqr_bounds(values, multiplier)
    flag = ((values < lower) | (values > upper)).fillna(False).astype(bool)
    result = df.copy()
    result[f"{column}_outlier"] = flag
    return result


def replace_outliers_iqr(df: pd.DataFrame, column, strategy: str = "clip",
                         multiplier: float = 1.5) -> pd.DataFrame:
    """Replace IQR outliers.

    strategy: "clip" (move to the nearest IQR bound), "median" (replace with the median of
    non-outlier values) or "missing" (set to missing).
    """
    values = to_numeric_series(df, column)
    lower, upper = compute_iqr_bounds(values, multiplier)
    flag = ((values < lower) | (values > upper)).fillna(False).astype(bool)
    if strategy == "clip":
        new_values = values.clip(lower, upper)
    elif strategy == "median":
        normal = values[~flag].dropna()
        if normal.empty:
            raise ValueError("没有非异常值可用于计算中位数。")
        new_values = values.mask(flag, float(normal.median()))
    elif strategy == "missing":
        new_values = values.mask(flag)
    else:
        raise ValueError("替换策略无效，可选：clip、median、missing。")
    result = df.copy()
    result[column] = new_values
    return result


def zscore_normalize(df: pd.DataFrame, column, threshold: float = 3.0) -> pd.DataFrame:
    """Add f"{column}_zscore" (standardised values) and f"{column}_zscore_outlier"
    (True where |z| > threshold)."""
    if threshold <= 0:
        raise ValueError("Z-score阈值必须大于0。")
    z, _, _ = compute_zscores(df, column)
    result = df.copy()
    result[f"{column}_zscore"] = z
    result[f"{column}_zscore_outlier"] = (z.abs() > threshold).fillna(False).astype(bool)
    return result
