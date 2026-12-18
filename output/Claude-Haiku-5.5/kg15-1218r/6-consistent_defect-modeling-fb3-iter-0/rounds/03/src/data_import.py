"""数据导入：Excel 文件识别、工作表选择、字段元数据解析与预览。"""

import os
import warnings
from dataclasses import dataclass, field

import pandas as pd

from .utils import CATEGORICAL_DISTINCT_LIMIT, InputError, coerce_numeric, parse_index_list

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
TYPE_LABELS = {"numerical": "数值", "text": "文本", "date": "日期"}


@dataclass
class DataSourceFile:
    filePath: str
    fileFormat: str
    worksheetCount: int
    sheetNames: list = field(default_factory=list)


@dataclass
class Worksheet:
    name: str
    index: int
    isSelected: bool = False


@dataclass
class FieldInfo:
    name: str
    dataType: str
    isCategorical: bool
    distinctValueCount: int
    missingProportion: float


def open_data_source(file_path):
    """识别 Excel 文件的格式、工作表数量与名称。"""
    path = file_path.strip().strip('"').strip("'")
    if not path:
        raise InputError("文件路径不能为空")
    if not os.path.isfile(path):
        raise InputError(f"文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise InputError("仅支持 .xlsx 或 .xls 格式的文件")
    try:
        with pd.ExcelFile(path) as workbook:
            names = [str(name) for name in workbook.sheet_names]
    except ImportError as exc:
        raise InputError("读取 .xls 文件需要安装 xlrd 库，当前环境未安装") from exc
    except Exception as exc:
        raise InputError(f"无法读取 Excel 文件：{exc}") from exc
    if not names:
        raise InputError("该文件不包含任何工作表")
    return DataSourceFile(
        filePath=os.path.abspath(path),
        fileFormat=ext[1:],
        worksheetCount=len(names),
        sheetNames=names,
    )


def list_worksheets(source):
    return [Worksheet(name=name, index=i) for i, name in enumerate(source.sheetNames)]


def parse_sheet_selection(text, source):
    """解析工作表选择输入：编号列表（如 1,3）或 all 表示批量导入全部工作表。"""
    text = text.strip()
    if text.lower() in ("all", "全部"):
        return list(source.sheetNames)
    indices = parse_index_list(text, source.worksheetCount)
    return [source.sheetNames[i] for i in indices]


def load_worksheets(source, names):
    datasets = {}
    for name in names:
        try:
            datasets[name] = pd.read_excel(source.filePath, sheet_name=name)
        except Exception as exc:
            raise InputError(f"读取工作表「{name}」失败：{exc}") from exc
    return datasets


def infer_data_type(series):
    """判定字段数据类型：numerical（数值）、date（日期）、text（文本）。"""
    if pd.api.types.is_bool_dtype(series):
        return "text"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    if coerce_numeric(series) is not None:
        return "numerical"
    non_null = series.dropna()
    if non_null.empty:
        return "text"
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            pd.to_datetime(non_null.astype(str), errors="raise")
        return "date"
    except (ValueError, TypeError, OverflowError):
        return "text"


def build_field_info(df):
    infos = []
    total = len(df)
    for column in df.columns:
        series = df[column]
        data_type = infer_data_type(series)
        distinct = int(series.dropna().nunique())
        missing = float(series.isna().sum()) / total if total else 0.0
        is_categorical = data_type == "numerical" and distinct <= CATEGORICAL_DISTINCT_LIMIT
        infos.append(FieldInfo(
            name=str(column),
            dataType=data_type,
            isCategorical=is_categorical,
            distinctValueCount=distinct,
            missingProportion=missing,
        ))
    return infos


def field_info_table(infos):
    rows = [{
        "字段名": info.name,
        "数据类型": TYPE_LABELS.get(info.dataType, info.dataType),
        "是否分类": "是" if info.isCategorical else "否",
        "唯一值数": info.distinctValueCount,
        "缺失比例": f"{info.missingProportion:.2%}",
    } for info in infos]
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "是否分类", "唯一值数", "缺失比例"])
