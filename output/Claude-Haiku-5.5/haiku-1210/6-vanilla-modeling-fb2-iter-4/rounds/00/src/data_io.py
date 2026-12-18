"""数据导入与元数据解析模块：读取Excel工作簿、解析工作表、解析字段类型与缺失比例、提供数据预览。"""

import datetime as _dt
import os
import warnings

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
TYPE_NUMERICAL = "numerical"
TYPE_CATEGORICAL = "categorical"
TYPE_DATE = "date"
TYPE_LABELS = {
    TYPE_NUMERICAL: "数值型",
    TYPE_CATEGORICAL: "分类型",
    TYPE_DATE: "日期型",
}
_DATE_PARSE_THRESHOLD = 0.9
_NUMERIC_TEXT_PATTERN = r"\s*[+-]?\d+(\.\d+)?\s*"


class DataImportError(ValueError):
    """数据导入相关错误，消息为中文提示。"""


def normalize_path(file_path):
    """去除路径两端的空白与引号。"""
    if file_path is None or not str(file_path).strip():
        raise DataImportError("文件路径不能为空。")
    return str(file_path).strip().strip('"').strip("'")


def validate_excel_path(file_path):
    """校验Excel文件路径是否存在且格式受支持。"""
    path = normalize_path(file_path)
    if not os.path.isfile(path):
        raise DataImportError(f"文件不存在：{path}")
    if os.path.splitext(path)[1].lower() not in SUPPORTED_EXTENSIONS:
        raise DataImportError("仅支持 .xlsx 或 .xls 格式的Excel文件。")
    return path


def list_worksheets(file_path):
    """返回Excel文件中的全部工作表名称列表。"""
    path = validate_excel_path(file_path)
    try:
        with pd.ExcelFile(path) as workbook:
            return list(workbook.sheet_names)
    except Exception as exc:
        raise DataImportError(f"无法读取Excel文件：{exc}") from exc


def parse_sheet_selection(text, sheet_names):
    """解析工作表选择输入。'全部'/'all'/空输入表示全部；支持 '1,3' 与 '2-4' 形式的序号。"""
    if not sheet_names:
        raise DataImportError("工作簿中没有工作表。")
    raw = (text or "").strip().lower()
    if raw in ("", "all", "全部"):
        return list(sheet_names)
    selected = []
    for part in raw.replace("，", ",").split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            bounds = [b.strip() for b in part.split("-", 1)]
            if not all(b.isdigit() for b in bounds):
                raise DataImportError(f"无效的序号范围：{part}")
            start, end = int(bounds[0]), int(bounds[1])
            if start > end:
                raise DataImportError(f"序号范围起始值不能大于结束值：{part}")
            indexes = list(range(start, end + 1))
        elif part.isdigit():
            indexes = [int(part)]
        else:
            raise DataImportError(f"无效的工作表序号：{part}")
        for index in indexes:
            if not 1 <= index <= len(sheet_names):
                raise DataImportError(f"工作表序号超出范围：{index}")
            name = sheet_names[index - 1]
            if name not in selected:
                selected.append(name)
    if not selected:
        raise DataImportError("未选择任何工作表。")
    return selected


def read_worksheets(file_path, sheet_names):
    """读取指定的多个工作表，返回 {工作表名: DataFrame}。"""
    path = validate_excel_path(file_path)
    if not sheet_names:
        raise DataImportError("请至少选择一个工作表。")
    datasets = {}
    try:
        with pd.ExcelFile(path) as workbook:
            for name in sheet_names:
                datasets[name] = workbook.parse(name)
    except DataImportError:
        raise
    except Exception as exc:
        raise DataImportError(f"读取工作表失败：{exc}") from exc
    return datasets


def load_result_file(file_path):
    """加载历史结果文件（CSV或Excel），返回 DataFrame。CSV的分隔符自动识别。"""
    path = normalize_path(file_path)
    if not os.path.isfile(path):
        raise DataImportError(f"文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        for encoding in ("utf-8-sig", "gbk"):
            try:
                return pd.read_csv(path, encoding=encoding, sep=None, engine="python")
            except UnicodeDecodeError:
                continue
            except Exception as exc:
                raise DataImportError(f"读取CSV文件失败：{exc}") from exc
        raise DataImportError("CSV文件编码无法识别，请使用 UTF-8 或 GBK 编码。")
    if ext in SUPPORTED_EXTENSIONS:
        sheets = list_worksheets(path)
        return read_worksheets(path, sheets[:1])[sheets[0]]
    raise DataImportError("仅支持加载 .csv、.xlsx 或 .xls 文件。")


def infer_column_type(series):
    """推断字段类型：numerical（数值型）、categorical（分类型）、date（日期型）。"""
    if pd.api.types.is_bool_dtype(series):
        return TYPE_CATEGORICAL
    if pd.api.types.is_datetime64_any_dtype(series):
        return TYPE_DATE
    if pd.api.types.is_numeric_dtype(series):
        return TYPE_NUMERICAL
    non_null = series.dropna()
    if non_null.empty:
        return TYPE_CATEGORICAL
    if all(isinstance(v, (_dt.date, _dt.datetime)) for v in non_null):
        return TYPE_DATE
    texts = non_null[non_null.map(lambda v: isinstance(v, str))]
    if texts.empty or len(texts) < len(non_null) * _DATE_PARSE_THRESHOLD:
        return TYPE_CATEGORICAL
    sample = texts.head(200)
    numeric_like = sample.str.fullmatch(_NUMERIC_TEXT_PATTERN).fillna(False).astype(bool).mean()
    if numeric_like >= _DATE_PARSE_THRESHOLD:
        return TYPE_CATEGORICAL
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(sample, errors="coerce")
    except (ValueError, TypeError, OverflowError):
        return TYPE_CATEGORICAL
    if parsed.notna().mean() >= _DATE_PARSE_THRESHOLD:
        return TYPE_DATE
    return TYPE_CATEGORICAL


def get_metadata(df):
    """返回每个字段的元数据列表：name、dataType、typeLabel、missingValueProportion。"""
    metadata = []
    total = len(df)
    for column in df.columns:
        series = df[column]
        data_type = infer_column_type(series)
        missing = float(series.isna().mean()) if total else 0.0
        metadata.append({
            "name": str(column),
            "dataType": data_type,
            "typeLabel": TYPE_LABELS[data_type],
            "missingValueProportion": round(missing, 4),
        })
    return metadata


def preview_data(df, rows=10):
    """返回前 rows 行数据用于预览。"""
    if not isinstance(rows, int) or isinstance(rows, bool) or rows <= 0:
        raise DataImportError("预览行数必须为正整数。")
    return df.head(rows)
