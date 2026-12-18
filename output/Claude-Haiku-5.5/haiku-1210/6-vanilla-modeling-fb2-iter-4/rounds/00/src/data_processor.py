"""数据格式操作与内容处理模块：行列转换、枚举值替换、数值/日期/字符串格式化、缺失值处理。"""

import os
import re
import warnings

import pandas as pd

DELIMITER_MAP = {"comma": ",", "semicolon": ";", "space": " ", "tab": "\t"}
CANDIDATE_DELIMITERS = [",", ";", " ", "\t"]
TEXT_MARKINGS = {"none": "", "single": "'", "double": '"'}
NUMERIC_FORMATS = ("fixed", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "strip", "remove_spaces", "filter_special")
ISO_DATE_FORMAT = "%Y-%m-%d"


def _ensure_columns(df, *columns):
    for column in columns:
        if column not in df.columns:
            raise ValueError(f"字段不存在：{column}")


def _clean_text(value):
    if pd.isna(value):
        return ""
    return str(value).strip()


# ---------------------------------------------------------------- 缺失值处理

def handle_missing_values_fill(df, column, method):
    """处理指定字段的缺失值。

    method 取值：
      - "drop"：删除该字段为缺失的记录
      - "mean" / "median"：均值 / 中位数填充（仅数值型）
      - "mode"：众数填充
      - "custom:<值>"：自定义值填充
    返回处理后的 DataFrame（原数据不被修改）。
    """
    _ensure_columns(df, column)
    result = df.copy()
    series = result[column]
    text = str(method).strip()
    key = text.lower()
    if key == "drop":
        return result.dropna(subset=[column]).reset_index(drop=True)
    if key in ("mean", "median"):
        if not pd.api.types.is_numeric_dtype(series):
            raise ValueError("均值与中位数填充仅适用于数值型字段。")
        fill_value = series.mean() if key == "mean" else series.median()
        if pd.isna(fill_value):
            raise ValueError("该字段没有有效数值，无法计算填充值。")
    elif key == "mode":
        modes = series.dropna().mode()
        if modes.empty:
            raise ValueError("该字段没有有效值，无法计算众数。")
        fill_value = modes.iloc[0]
    elif key.startswith("custom:"):
        raw = text[len("custom:"):]
        if raw == "":
            raise ValueError("自定义填充值不能为空。")
        if pd.api.types.is_numeric_dtype(series):
            try:
                fill_value = float(raw)
            except ValueError as exc:
                raise ValueError("数值型字段的自定义填充值必须是数字。") from exc
        else:
            fill_value = raw
    else:
        raise ValueError("不支持的填充方式，可选：drop、mean、median、mode、custom:<值>。")
    result[column] = series.fillna(fill_value)
    return result


def missing_value_report(df):
    """返回缺失值统计：(字段级统计表, 记录级统计字典)。"""
    total = len(df)
    field_table = pd.DataFrame({
        "缺失数量": df.isna().sum(),
        "缺失比例": df.isna().mean().round(4),
    })
    rows_with_missing = int(df.isna().any(axis=1).sum()) if total else 0
    record_stats = {
        "总记录数": total,
        "含缺失值记录数": rows_with_missing,
        "完整记录数": total - rows_with_missing,
        "含缺失值记录比例": round(rows_with_missing / total, 4) if total else 0.0,
    }
    return field_table, record_stats


# ---------------------------------------------------------------- 行列转换

def resolve_delimiter(delimiter):
    """将分隔符名称或字符转换为实际分隔符；返回 None 表示自动识别。"""
    if delimiter is None:
        return None
    text = str(delimiter)
    if text == "\t":
        return "\t"
    if text == " ":
        return " "
    lowered = text.strip().lower()
    if lowered in ("", "auto"):
        return None
    if lowered in DELIMITER_MAP:
        return DELIMITER_MAP[lowered]
    if len(text) == 1:
        return text
    raise ValueError("分隔符无效，请选择自动识别、逗号、分号、空格或 Tab。")


def detect_delimiter(series):
    """自动识别字段中最常见的分隔符（逗号/分号/空格/Tab），无法识别时默认逗号。"""
    counts = {d: 0 for d in CANDIDATE_DELIMITERS}
    for value in series.dropna().head(500):
        text = str(value)
        for d in CANDIDATE_DELIMITERS:
            counts[d] += text.count(d)
    best = max(CANDIDATE_DELIMITERS, key=lambda d: counts[d])
    return best if counts[best] > 0 else ","


def resolve_text_marking(mode):
    """将文本标记方式（none/single/double）转换为标记字符。"""
    key = str(mode).strip().lower()
    if key not in TEXT_MARKINGS:
        raise ValueError("文本标记方式无效，可选：none、single、double。")
    return TEXT_MARKINGS[key]


def row_to_column(df, key_column, value_column, connector=",", prefix="", suffix=""):
    """行转列：按聚合键分组，将值字段合并为一行（连接符、前缀、后缀可配置）。

    返回包含 key_column 与 value_column 两列的 DataFrame。
    """
    _ensure_columns(df, key_column, value_column)
    if key_column == value_column:
        raise ValueError("聚合键字段与值字段不能相同。")
    subset = df[[key_column, value_column]].dropna(subset=[value_column])
    texts = [f"{prefix}{v}{suffix}" for v in subset[value_column]]
    temp = pd.DataFrame({"_key": subset[key_column].values, "_value": texts})
    joiner = str(connector)
    grouped = temp.groupby("_key", sort=False, dropna=False)["_value"].agg(
        lambda s: joiner.join(s)
    )
    result = grouped.reset_index()
    result.columns = [key_column, value_column]
    return result


def column_to_row(df, column, delimiter=None, prefix="", suffix="", text_marking="none"):
    """列转行（逐行拆分）：按分隔符拆分字段内容，每个元素生成一行，其他字段保持不变。

    delimiter 为 None / 'auto' 时自动识别分隔符；text_marking 可为 none/single/double。
    """
    _ensure_columns(df, column)
    resolved = resolve_delimiter(delimiter)
    if resolved is None:
        resolved = detect_delimiter(df[column])
    mark = resolve_text_marking(text_marking)

    def explode_cell(value):
        if pd.isna(value):
            return [value]
        parts = [p.strip() for p in str(value).split(resolved)]
        parts = [p for p in parts if p != ""]
        if not parts:
            return [value]
        return [f"{mark}{prefix}{p}{suffix}{mark}" for p in parts]

    result = df.copy()
    result[column] = result[column].map(explode_cell)
    return result.explode(column).reset_index(drop=True)


# ---------------------------------------------------------------- 格式化

def _read_csv_any_encoding(path):
    for encoding in ("utf-8-sig", "gbk"):
        try:
            return pd.read_csv(path, dtype=str, encoding=encoding, keep_default_na=False)
        except UnicodeDecodeError:
            continue
    raise ValueError("文件编码无法识别，请使用 UTF-8 或 GBK 编码。")


def load_mapping_table(file_path):
    """读取映射表：第一列为原始值，第二列为替换值，首行为表头。返回 {原始值: 替换值}。"""
    path = str(file_path).strip().strip('"').strip("'")
    if not os.path.isfile(path):
        raise ValueError(f"映射表文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext == ".csv":
            table = _read_csv_any_encoding(path)
        elif ext in (".xlsx", ".xls"):
            table = pd.read_excel(path, dtype=str)
        else:
            raise ValueError("映射表仅支持 .csv、.xlsx 或 .xls 格式。")
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"读取映射表失败：{exc}") from exc
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列：原始值、替换值（首行为表头）。")
    mapping = {}
    for raw_key, raw_value in zip(table.iloc[:, 0], table.iloc[:, 1]):
        key = _clean_text(raw_key)
        if key == "":
            continue
        mapping[key] = _clean_text(raw_value)
    if not mapping:
        raise ValueError("映射表中没有有效的映射条目。")
    return mapping


def replace_enumerated_values(df, column, mapping):
    """枚举值替换：依据映射表替换字段中的值，未在映射表中的值保持不变。"""
    _ensure_columns(df, column)
    result = df.copy()

    def replace(value):
        if pd.isna(value):
            return value
        return mapping.get(str(value).strip(), value)

    result[column] = result[column].map(replace)
    return result


def format_numeric(df, column, decimal_places=2, numeric_format="fixed"):
    """数值格式化：fixed（保留小数位）、percent（百分比）、scientific（科学计数法）。"""
    _ensure_columns(df, column)
    if not isinstance(decimal_places, int) or isinstance(decimal_places, bool) \
            or not 0 <= decimal_places <= 10:
        raise ValueError("小数位数必须是 0 到 10 之间的整数。")
    fmt = str(numeric_format).strip().lower()
    if fmt not in NUMERIC_FORMATS:
        raise ValueError("数值格式无效，可选：fixed、percent、scientific。")
    series = df[column]
    if not pd.api.types.is_numeric_dtype(series):
        raise ValueError(f"字段“{column}”不是数值型字段，无法进行数值格式化。")
    result = df.copy()
    if fmt == "fixed":
        result[column] = series.round(decimal_places)
    elif fmt == "percent":
        result[column] = series.map(
            lambda v: v if pd.isna(v) else f"{v * 100:.{decimal_places}f}%"
        )
    else:
        result[column] = series.map(
            lambda v: v if pd.isna(v) else f"{v:.{decimal_places}e}"
        )
    return result


def standardize_dates(df, column, date_format="iso"):
    """日期标准化：date_format 为 'iso'（ISO 8601，YYYY-MM-DD）或自定义 strftime 格式。

    无法解析的原始值保持不变。
    """
    _ensure_columns(df, column)
    text = str(date_format).strip()
    if text == "":
        raise ValueError("日期格式不能为空。")
    fmt = ISO_DATE_FORMAT if text.lower() in ("iso", "iso8601") else text
    source = df[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(source, errors="coerce")
    values = []
    for original, timestamp in zip(source, parsed):
        if pd.isna(timestamp):
            values.append(original)
        else:
            values.append(timestamp.strftime(fmt))
    result = df.copy()
    result[column] = values
    return result


def process_strings(df, column, mode):
    """字符串处理：upper、lower、title、strip、remove_spaces、filter_special。"""
    _ensure_columns(df, column)
    key = str(mode).strip().lower()
    transforms = {
        "upper": lambda s: s.upper(),
        "lower": lambda s: s.lower(),
        "title": lambda s: s.title(),
        "strip": lambda s: s.strip(),
        "remove_spaces": lambda s: re.sub(r"\s+", "", s),
        "filter_special": lambda s: re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]", "", s),
    }
    if key not in transforms:
        raise ValueError("字符串处理方式无效，可选：upper、lower、title、strip、remove_spaces、filter_special。")
    func = transforms[key]
    result = df.copy()
    result[column] = result[column].map(lambda v: v if pd.isna(v) else func(str(v)))
    return result


def apply_formatting_rules(df, rules):
    """依次应用已配置的格式化规则。规则字典包含 type 与 column 等键；字段不存在时跳过。"""
    result = df.copy()
    for rule in rules or []:
        column = rule.get("column")
        if column not in result.columns:
            continue
        rule_type = rule.get("type")
        if rule_type == "mapping":
            result = replace_enumerated_values(result, column, rule["mapping"])
        elif rule_type == "numeric":
            if not pd.api.types.is_numeric_dtype(result[column]):
                continue
            result = format_numeric(
                result, column,
                rule.get("decimal_places", 2),
                rule.get("numeric_format", "fixed"),
            )
        elif rule_type == "date":
            result = standardize_dates(result, column, rule.get("date_format", "iso"))
        elif rule_type == "string":
            result = process_strings(result, column, rule.get("mode", "strip"))
        else:
            raise ValueError("未知的格式化规则类型。")
    return result
