"""命令行交互界面：主菜单、各功能子菜单、输入校验与状态管理。"""
from __future__ import annotations

import os
from typing import Callable, Dict, List, Optional, Tuple

import pandas as pd

import analysis
import data_processor as dp
import io_handler
from data_processor import FormattingRule, Transformation
from operation_history import OperationHistory

DELIMITER_CHOICES = [("逗号 ,", ","), ("分号 ;", ";"), ("竖线 |", "|"),
                     ("空格", " "), ("换行", "\n")]
CSV_DELIMITER_CHOICES = [("逗号 ,", ","), ("分号 ;", ";"), ("竖线 |", "|")]
ENCODING_CHOICES = ["utf-8-sig", "utf-8", "gbk"]
STRING_MODE_LABELS = {
    "upper": "转大写",
    "lower": "转小写",
    "title": "首字母大写",
    "trim": "去除首尾空格",
    "remove_spaces": "去除所有空格",
    "remove_special": "过滤特殊字符",
}
OUTLIER_METHODS = ("iqr", "zscore")
DISPLAY_ROWS = 20


class ExitRequested(Exception):
    """用户请求退出程序。"""


# ---------------------------------------------------------------------------
# 输入辅助函数
# ---------------------------------------------------------------------------

def ask(prompt: str) -> str:
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitRequested()


def ask_text(prompt: str, allow_empty: bool = False) -> str:
    while True:
        raw = ask(prompt)
        if raw or allow_empty:
            return raw
        print("输入不能为空，请重新输入。")


def ask_index(prompt: str, items: List[str]) -> int:
    """展示编号列表并返回所选项的 0 基索引。"""
    for i, item in enumerate(items, 1):
        print(f"  {i}. {item}")
    while True:
        raw = ask(prompt)
        if raw.isdigit() and 1 <= int(raw) <= len(items):
            return int(raw) - 1
        print(f"输入无效，请输入 1 到 {len(items)} 之间的编号。")


def ask_int(prompt: str, min_value: Optional[int] = None,
            max_value: Optional[int] = None, default: Optional[int] = None) -> int:
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入无效，请输入整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入无效，数值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入无效，数值不能大于 {max_value}。")
            continue
        return value


def ask_float(prompt: str, min_exclusive: Optional[float] = None) -> float:
    while True:
        raw = ask(prompt)
        try:
            value = float(raw)
        except ValueError:
            print("输入无效，请输入数值。")
            continue
        if value != value or value in (float("inf"), float("-inf")):
            print("输入无效，请输入有限数值。")
            continue
        if min_exclusive is not None and value <= min_exclusive:
            print(f"输入无效，数值必须大于 {min_exclusive}。")
            continue
        return value


def ask_option(prompt: str, options: List[str]) -> str:
    print("可选值：" + " / ".join(options))
    while True:
        raw = ask(prompt).lower()
        if raw in options:
            return raw
        print("输入无效，请从可选值中输入。")


def ask_yes_no(prompt: str) -> bool:
    while True:
        raw = ask(prompt + " (y/n，默认 n)：").lower()
        if raw in ("", "n", "no", "否"):
            return False
        if raw in ("y", "yes", "是"):
            return True
        print("输入无效，请输入 y 或 n。")


def ask_field(df: pd.DataFrame, prompt: str, numeric_only: bool = False) -> str:
    candidates = [c for c in df.columns
                  if not numeric_only or dp.is_numeric_series(df[c])]
    if not candidates:
        raise ValueError("没有可选择的字段。")
    index = ask_index(prompt, [str(c) for c in candidates])
    return candidates[index]


# ---------------------------------------------------------------------------
# 会话状态
# ---------------------------------------------------------------------------

class Session:
    """保存当前工作簿、已导入数据、格式化规则和操作历史。"""

    def __init__(self) -> None:
        self.workbook: Optional[io_handler.Workbook] = None
        self.sheets: Dict[str, pd.DataFrame] = {}
        self.current_name: str = ""
        self.current_df: Optional[pd.DataFrame] = None
        self.formatting_rule = FormattingRule()
        self.history = OperationHistory(os.path.join(os.getcwd(), "history_store"))

    def require_data(self) -> bool:
        if self.current_df is None:
            print("尚未导入数据，请先在“数据导入”中导入工作表。")
            return False
        return True

    def require_workbook(self) -> bool:
        if self.workbook is None:
            print("尚未选择Excel文件，请先执行“选择Excel文件”。")
            return False
        return True

    def set_current(self, name: str, df: pd.DataFrame) -> None:
        self.current_name = name
        self.current_df = df

    def record(self, operation: str, result: Optional[pd.DataFrame] = None,
               dataset_name: Optional[str] = None) -> None:
        name = dataset_name if dataset_name is not None else self.current_name
        self.history.add(operation, result, name or "")


def print_frame(df: pd.DataFrame, rows: int = DISPLAY_ROWS) -> None:
    if df.empty:
        print("（无数据）")
        return
    print(df.head(rows).to_string())
    if len(df) > rows:
        print(f"...（仅显示前 {rows} 行，共 {len(df)} 行）")


# ---------------------------------------------------------------------------
# 菜单框架
# ---------------------------------------------------------------------------

MODULE_NAMES = {
    "1": "数据导入",
    "2": "数据格式操作",
    "3": "数据内容清洗",
    "4": "统计分析",
    "5": "数据拆分与导出",
    "6": "操作历史",
}


def pick_module() -> Optional[str]:
    """直接切换到其他功能模块，返回模块编号；取消返回 None。"""
    keys = list(MODULE_NAMES.keys())
    print("请选择要切换的功能：")
    for key in keys:
        print(f"  {key}. {MODULE_NAMES[key]}")
    while True:
        raw = ask("请输入功能编号（0 取消）：")
        if raw == "0":
            return None
        if raw in MODULE_NAMES:
            return raw
        print("输入无效，请输入功能菜单中的编号。")


def run_menu(session: Session, title: str,
             actions: List[Tuple[str, Callable[[Session], None]]]) -> Optional[str]:
    """通用子菜单循环。返回 None 表示返回主菜单，返回模块编号表示直接切换。"""
    while True:
        print(f"\n===== {title} =====")
        for i, (label, _) in enumerate(actions, 1):
            print(f"{i}. {label}")
        print("9. 切换功能（直接跳转到其他模块）")
        print("0. 返回主菜单")
        choice = ask("请选择操作：")
        if choice == "0":
            return None
        if choice == "9":
            target = pick_module()
            if target is not None:
                return target
            continue
        if choice.isdigit() and 1 <= int(choice) <= len(actions):
            try:
                actions[int(choice) - 1][1](session)
            except ExitRequested:
                raise
            except Exception as exc:
                print(f"操作失败：{exc}")
        else:
            print("输入无效，请输入菜单中的编号。")


# ---------------------------------------------------------------------------
# 数据导入
# ---------------------------------------------------------------------------

def action_select_file(session: Session) -> None:
    path = ask_text("请输入Excel文件路径（.xlsx/.xls）：")
    workbook = io_handler.open_workbook(path)
    session.workbook = workbook
    session.sheets = {}
    session.current_df = None
    session.current_name = ""
    print(f"文件格式：{workbook.file_format}，工作表数量：{workbook.worksheet_count}")
    for i, name in enumerate(workbook.worksheet_names, 1):
        print(f"  {i}. {name}")
    print("请使用“选择工作表导入”或“批量导入全部工作表”继续。")


def action_import_single(session: Session) -> None:
    if not session.require_workbook():
        return
    index = ask_index("请选择要导入的工作表：", session.workbook.worksheet_names)
    name = session.workbook.worksheet_names[index]
    df = io_handler.read_worksheet(session.workbook.file_path, name)
    session.sheets = {name: df}
    session.set_current(name, df)
    print(f"导入成功：工作表 '{name}'，记录数 {len(df)}，字段数 {len(df.columns)}")
    session.record("数据导入", None, name)


def action_import_batch(session: Session) -> None:
    if not session.require_workbook():
        return
    names = session.workbook.worksheet_names
    frames = io_handler.read_worksheets(session.workbook.file_path, names)
    session.sheets = frames
    session.set_current(names[0], frames[names[0]])
    print("批量导入完成：")
    for name, df in frames.items():
        print(f"  - {name}：记录数 {len(df)}，字段数 {len(df.columns)}")
    print(f"当前数据已设置为工作表 '{names[0]}'。")
    session.record("批量数据导入", None, "批量导入")


def action_switch_sheet(session: Session) -> None:
    if not session.sheets:
        print("尚未导入任何工作表。")
        return
    names = list(session.sheets.keys())
    index = ask_index("请选择当前工作表：", names)
    session.set_current(names[index], session.sheets[names[index]])
    print(f"当前工作表已切换为 '{names[index]}'。")


def action_show_metadata(session: Session) -> None:
    if not session.require_data():
        return
    df = session.current_df
    print(f"数据集：{session.current_name}，记录数：{len(df)}，字段数：{len(df.columns)}")
    metadata = pd.DataFrame(analysis.get_field_metadata(df)).rename(columns={
        "name": "字段名", "dataType": "数据类型", "distinctCount": "去重值个数",
        "missingProportion": "缺失比例", "isCategorical": "是否分类字段",
    })
    print(metadata.to_string(index=False))
    stats = analysis.get_missing_record_stats(df)
    print(f"缺失统计（按记录）：含缺失值记录 {stats['records_with_missing']} 条，"
          f"完整记录 {stats['complete_records']} 条，缺失记录比例 {stats['missing_proportion']:.2%}")


def action_preview(session: Session) -> None:
    if not session.require_data():
        return
    rows = ask_int("请输入预览行数（默认10）：", 1, None, default=10)
    print(session.current_df.head(rows).to_string())


def import_menu(session: Session) -> Optional[str]:
    return run_menu(session, "数据导入", [
        ("选择Excel文件", action_select_file),
        ("选择工作表导入", action_import_single),
        ("批量导入全部工作表", action_import_batch),
        ("切换当前工作表", action_switch_sheet),
        ("显示数据元数据", action_show_metadata),
        ("数据预览", action_preview),
    ])


# ---------------------------------------------------------------------------
# 数据格式操作
# ---------------------------------------------------------------------------

def action_set_rule(session: Session) -> None:
    decimals = ask_int("请输入小数位数（0-10，默认2）：", 0, 10, default=2)
    number_format = ask_option("请选择数值格式（fixed=固定小数, percent=百分比, scientific=科学计数法）：",
                               list(dp.NUMBER_FORMATS))
    date_format = ask_option("请选择日期格式（date=YYYY-MM-DD, datetime=YYYY-MM-DDTHH:MM:SS）：",
                             list(dp.DATE_FORMATS.keys()))
    labels = list(dp.STRING_MODES)
    print("字符串处理模式（可多选，用逗号分隔编号；直接回车表示不处理）：")
    for i, mode in enumerate(labels, 1):
        print(f"  {i}. {STRING_MODE_LABELS[mode]}")
    selected: List[str] = []
    while True:
        raw = ask("请输入编号：")
        if raw == "":
            break
        parts = [p.strip() for p in raw.split(",")]
        if all(p.isdigit() and 1 <= int(p) <= len(labels) for p in parts):
            selected = [labels[int(p) - 1] for p in parts]
            break
        print("输入无效，请输入有效编号。")
    mode_text = "+".join(dict.fromkeys(selected)) or "none"
    session.formatting_rule = FormattingRule(decimals, number_format, date_format, mode_text)
    print(f"格式化规则已更新：小数位 {decimals}，数值格式 {number_format}，"
          f"日期格式 {date_format}，字符串处理 {mode_text}")


def action_enum_replace(session: Session) -> None:
    if not session.require_data():
        return
    df = session.current_df
    field = ask_field(df, "请选择要替换枚举值的字段：")
    print("请输入映射，格式：源值=目标值，多个映射用分号分隔，例如：男=1;女=2")
    mapping = dp.parse_enum_mapping(ask_text("请输入映射："))
    result = dp.replace_enum_values(df, field, mapping)
    session.set_current(session.current_name, result)
    print_frame(result[[field]])
    session.record("枚举值替换")


def action_apply_formatting(session: Session) -> None:
    if not session.require_data():
        return
    formatted = dp.apply_formatting_rule(session.current_df, session.formatting_rule)
    print("格式化结果预览：")
    print_frame(formatted)
    if ask_yes_no("是否将格式化结果设为当前数据？"):
        session.set_current(session.current_name, formatted)
        session.record("数据格式化")
        print("已更新当前数据。")


def action_row_column(session: Session) -> None:
    if not session.require_data():
        return
    df = session.current_df
    mode = ask_index("请选择转换方式：", ["行转列（按聚合字段合并值）",
                                       "列转行（逐行展开，逗号分隔）"])
    if mode == 0:
        key = ask_field(df, "请选择聚合字段：")
        value = ask_field(df, "请选择值字段：")
        delimiter = DELIMITER_CHOICES[ask_index("请选择分隔符：",
                                               [label for label, _ in DELIMITER_CHOICES])][1]
        connector = ask_text("请输入中间连接词（可留空，如 and）：", allow_empty=True)
        prefix = ask_text("请输入前缀文本（可留空）：", allow_empty=True)
        suffix = ask_text("请输入后缀文本（可留空）：", allow_empty=True)
        transformation = Transformation(dp.ROW_TO_COLUMN, key, value, delimiter,
                                        connector, prefix, suffix, "none")
        operation = "行转列"
    else:
        value = ask_field(df, "请选择需要展开的值字段（使用逗号分隔的内容）：")
        key = ""
        if ask_yes_no("是否保留一个字段作为关联键"):
            key = ask_field(df, "请选择关联字段：")
        marking = ["none", "single", "double"][ask_index("请选择文本标记方式：",
                                                         ["不标记", "单引号", "双引号"])]
        prefix = ask_text("请输入前缀文本（可留空）：", allow_empty=True)
        suffix = ask_text("请输入后缀文本（可留空）：", allow_empty=True)
        transformation = Transformation(dp.COLUMN_TO_ROW, key, value, ",",
                                        "", prefix, suffix, marking)
        operation = "列转行"

    result = dp.apply_transformation(df, transformation)
    print(f"转换完成，结果共 {len(result)} 行：")
    print_frame(result)
    session.record(operation, result)
    if ask_yes_no("是否将转换结果设为当前数据？"):
        session.set_current(session.current_name, result)


def format_menu(session: Session) -> Optional[str]:
    return run_menu(session, "数据格式操作", [
        ("设置格式化规则", action_set_rule),
        ("枚举值替换（键值映射）", action_enum_replace),
        ("应用格式化规则（数值/日期/字符串）", action_apply_formatting),
        ("行列转换", action_row_column),
    ])


# ---------------------------------------------------------------------------
# 数据内容清洗
# ---------------------------------------------------------------------------

def action_missing_stats(session: Session) -> None:
    if not session.require_data():
        return
    stats = analysis.get_missing_record_stats(session.current_df)
    print(f"总记录数：{stats['total_records']}")
    print(f"含缺失值记录数：{stats['records_with_missing']}")
    print(f"完整记录数：{stats['complete_records']}")
    print(f"缺失记录比例：{stats['missing_proportion']:.2%}")


def action_drop_missing(session: Session) -> None:
    if not session.require_data():
        return
    df = session.current_df
    result = dp.drop_missing_records(df)
    print(f"已删除 {len(df) - len(result)} 条含缺失值的记录，剩余 {len(result)} 条。")
    session.set_current(session.current_name, result)
    session.record("删除缺失记录")


def action_fill_missing(session: Session) -> None:
    if not session.require_data():
        return
    df = session.current_df
    field = ask_field(df, "请选择要填充的数值字段：", numeric_only=True)
    choice = ask_index("请选择填充方式：", ["均值", "中位数", "众数", "自定义数值"])
    if choice == 3:
        value = ask_float("请输入自定义填充值：")
        method = f"custom:{value}"
    else:
        method = ["mean", "median", "mode"][choice]
    result = dp.handle_missing_values_fill(df, field, method)
    filled = int(df[field].isna().sum())
    print(f"已填充字段 '{field}' 的 {filled} 个缺失值。")
    session.set_current(session.current_name, result)
    session.record("缺失值填充")


def action_iqr_detect(session: Session) -> None:
    if not session.require_data():
        return
    field = ask_field(session.current_df, "请选择要检测异常值的数值字段：", numeric_only=True)
    outliers = analysis.detect_outliers_iqr(session.current_df, field)
    print(f"IQR 方法检测到 {len(outliers)} 条异常记录：")
    print_frame(outliers)
    session.record("IQR异常值检测", outliers)


def action_zscore_detect(session: Session) -> None:
    if not session.require_data():
        return
    df = session.current_df
    field = ask_field(df, "请选择要检测异常值的数值字段：", numeric_only=True)
    threshold = ask_float("请输入 Z-score 阈值（如 3）：", min_exclusive=0)
    outliers = analysis.detect_outliers_zscore(df, field, threshold)
    print(f"Z-score 方法（阈值 {threshold}）检测到 {len(outliers)} 条异常记录：")
    print_frame(outliers)
    session.record("Z-score异常值检测", outliers)


def action_outlier_handle(session: Session) -> None:
    if not session.require_data():
        return
    df = session.current_df
    field = ask_field(df, "请选择要处理异常值的数值字段：", numeric_only=True)
    method = OUTLIER_METHODS[ask_index("请选择检测方法：", ["IQR（四分位距）", "Z-score"])]
    if method == "iqr":
        mask = analysis.outlier_mask_iqr(df, field)
    else:
        threshold = ask_float("请输入 Z-score 阈值（如 3）：", min_exclusive=0)
        mask = analysis.outlier_mask_zscore(df, field, threshold)
    action = ["mark", "replace"][ask_index("请选择处理方式：",
                                          ["标记异常值", "替换为中位数"])]
    result = dp.apply_outlier_action(df, field, mask, action)
    print(f"共识别 {int(mask.sum())} 个异常值，处理方式：{action}。")
    session.set_current(session.current_name, result)
    session.record("异常值处理")


def action_zscore_normalize(session: Session) -> None:
    if not session.require_data():
        return
    field = ask_field(session.current_df, "请选择要进行 Z-score 标准化的数值字段：", numeric_only=True)
    result = dp.zscore_normalize(session.current_df, field)
    session.set_current(session.current_name, result)
    print_frame(result[[field, f"{field}{dp.ZSCORE_SUFFIX}"]])
    session.record("Z-score标准化")


def cleaning_menu(session: Session) -> Optional[str]:
    return run_menu(session, "数据内容清洗", [
        ("缺失值统计（按记录）", action_missing_stats),
        ("删除缺失记录", action_drop_missing),
        ("缺失值填充（数值字段）", action_fill_missing),
        ("IQR异常值检测", action_iqr_detect),
        ("Z-score异常值检测", action_zscore_detect),
        ("异常值处理（标记/替换）", action_outlier_handle),
        ("Z-score标准化", action_zscore_normalize),
    ])


# ---------------------------------------------------------------------------
# 统计分析
# ---------------------------------------------------------------------------

def action_descriptive(session: Session) -> None:
    if not session.require_data():
        return
    df = session.current_df
    field = ask_field(df, "请选择要统计的字段：")
    stats = analysis.get_descriptive_stats(df, field)
    print(f"字段 '{field}' 的描述性统计：")
    if "mean" in stats:
        print(f"  均值：{stats['mean']:.6g}")
        print(f"  中位数：{stats['median']:.6g}")
        print(f"  标准差：{stats['std']:.6g}")
        print(f"  极差：{stats['range']:.6g}")
        print(f"  Q1（25%）：{stats['quartiles']['25%']:.6g}")
        print(f"  Q3（75%）：{stats['quartiles']['75%']:.6g}")
    else:
        table = pd.DataFrame({
            "频数": pd.Series(stats["counts"]),
            "频率": pd.Series(stats["frequencies"]),
        })
        table.index.name = "取值"
        print(table.to_string())
        print(f"  众数：{stats['mode']}")
        print(f"  唯一值个数：{stats['unique_count']}")


def action_distribution(session: Session) -> None:
    if not session.require_data():
        return
    df = session.current_df
    field = ask_field(df, "请选择数值字段：", numeric_only=True)
    method = dp_method = ["equal_width", "equal_frequency"][
        ask_index("请选择分箱方式：", ["等宽分箱", "等频分箱"])]
    bins = ask_int("请输入分箱数（1-100，默认10）：", 1, 100, default=10)
    table = analysis.get_frequency_distribution(df, field, method, bins)
    print(table.to_string(index=False))
    session.record("频数分布", table)


def action_correlation(session: Session) -> None:
    if not session.require_data():
        return
    df = session.current_df
    method = ["pearson", "spearman"][ask_index("请选择相关系数方法：", ["Pearson", "Spearman"])]
    scope = ask_index("请选择计算范围：", ["所有数值字段的相关矩阵", "两个指定字段"])
    if scope == 0:
        matrix = analysis.get_correlation_matrix(df, method)
        print(matrix.round(4).to_string())
        session.record("相关系数矩阵", matrix.reset_index().rename(columns={"index": "字段"}))
    else:
        field_a = ask_field(df, "请选择第一个数值字段：", numeric_only=True)
        field_b = ask_field(df, "请选择第二个数值字段：", numeric_only=True)
        coefficient = analysis.get_correlation(df, field_a, field_b, method)
        print(f"{field_a} 与 {field_b} 的 {method} 相关系数：{coefficient:.6f}")
        session.record("相关系数",
                       pd.DataFrame([{"method": method, "field_a": field_a,
                                      "field_b": field_b, "coefficient": coefficient}]))


def analysis_menu(session: Session) -> Optional[str]:
    return run_menu(session, "统计分析", [
        ("描述性统计", action_descriptive),
        ("数值字段频数分布", action_distribution),
        ("字段相关系数", action_correlation),
    ])


# ---------------------------------------------------------------------------
# 数据拆分与导出
# ---------------------------------------------------------------------------

def action_split_export(session: Session) -> None:
    if not session.require_data():
        return
    df = session.current_df
    field = ask_field(df, "请选择拆分字段（分类字段）：")
    groups = io_handler.split_by_field(df, field)
    if not groups:
        raise ValueError("拆分字段没有有效取值，无法拆分。")
    missing = int(df[field].isna().sum())
    if missing:
        print(f"提示：字段 '{field}' 中有 {missing} 条记录为空，已跳过。")
    out_dir = ask_text("请输入输出目录（默认 output_split）：", allow_empty=True) or "output_split"
    if ask_yes_no("是否应用已配置的格式化规则？"):
        groups = {k: dp.apply_formatting_rule(v, session.formatting_rule)
                  for k, v in groups.items()}
    paths = io_handler.export_split_excel(groups, out_dir, session.current_name or "data")
    print(f"已拆分为 {len(paths)} 个 Excel 文件：")
    for path in paths:
        print(f"  - {path}")
    session.record("拆分导出Excel")


def action_csv_export(session: Session) -> None:
    scope = ask_index("请选择导出范围：", ["当前数据", "全部已导入工作表（批量）"])
    delimiter = CSV_DELIMITER_CHOICES[ask_index("请选择分隔符：",
                                               [l for l, _ in CSV_DELIMITER_CHOICES])][1]
    encoding = ENCODING_CHOICES[ask_index("请选择编码：", ENCODING_CHOICES)]
    apply_format = ask_yes_no("是否应用已配置的格式化规则？")
    if scope == 0:
        if not session.require_data():
            return
        df = session.current_df
        if apply_format:
            df = dp.apply_formatting_rule(df, session.formatting_rule)
        path = ask_text("请输入输出文件路径（.csv）：")
        saved = io_handler.export_csv(df, path, delimiter, encoding)
        print(f"已导出：{saved}")
        session.record("导出CSV", None)
    else:
        if not session.sheets:
            print("尚未导入任何工作表。")
            return
        frames = dict(session.sheets)
        if apply_format:
            frames = {k: dp.apply_formatting_rule(v, session.formatting_rule)
                      for k, v in frames.items()}
        out_dir = ask_text("请输入输出目录：")
        paths = io_handler.export_csv_batch(frames, out_dir, delimiter, encoding)
        print("批量导出完成：")
        for path in paths:
            print(f"  - {path}")
        session.record("批量导出CSV", None, "批量导出")


def action_excel_export(session: Session) -> None:
    if not session.require_data():
        return
    df = session.current_df
    if ask_yes_no("是否应用已配置的格式化规则？"):
        df = dp.apply_formatting_rule(df, session.formatting_rule)
    path = ask_text("请输入输出文件路径（.xlsx）：")
    saved = io_handler.export_excel_file(df, path, session.current_name or "Sheet1")
    print(f"已导出：{saved}")
    session.record("导出Excel")


def export_menu(session: Session) -> Optional[str]:
    return run_menu(session, "数据拆分与导出", [
        ("按字段拆分并导出独立Excel文件", action_split_export),
        ("导出CSV（单个或批量）", action_csv_export),
        ("导出当前数据为Excel文件", action_excel_export),
    ])


# ---------------------------------------------------------------------------
# 操作历史
# ---------------------------------------------------------------------------

def action_list_history(session: Session) -> None:
    entries = session.history.list_entries()
    if not entries:
        print("暂无操作历史。")
        return
    for i, entry in enumerate(entries, 1):
        print(f"{i}. [{entry.timestamp}] {entry.operation_type} | 数据集：{entry.dataset_name or '-'} "
              f"| 行数：{entry.row_count} | 结果文件：{entry.result_reference or '-'}")


def _pick_entry(session: Session):
    entries = session.history.list_entries()
    if not entries:
        print("暂无操作历史。")
        return None
    labels = [f"[{e.timestamp}] {e.operation_type}（行数 {e.row_count}）" for e in entries]
    return entries[ask_index("请选择历史记录：", labels)]


def action_view_result(session: Session) -> None:
    entry = _pick_entry(session)
    if entry is None:
        return
    result = session.history.load_result(entry)
    print(f"历史结果（{entry.operation_type}，共 {len(result)} 行）：")
    print_frame(result, rows=DISPLAY_ROWS)


def action_load_result(session: Session) -> None:
    entry = _pick_entry(session)
    if entry is None:
        return
    result = session.history.load_result(entry)
    session.set_current(f"历史结果-{entry.operation_type}", result)
    print(f"已加载历史结果为当前数据（共 {len(result)} 行）。")


def action_save_current(session: Session) -> None:
    if not session.require_data():
        return
    session.record("保存当前数据", session.current_df)
    print("当前数据已保存到操作历史。")


def history_menu(session: Session) -> Optional[str]:
    return run_menu(session, "操作历史", [
        ("查看操作历史列表", action_list_history),
        ("查看历史结果", action_view_result),
        ("加载历史结果为当前数据", action_load_result),
        ("保存当前数据到历史", action_save_current),
    ])


# ---------------------------------------------------------------------------
# 主菜单与程序循环
# ---------------------------------------------------------------------------

MODULE_HANDLERS: Dict[str, Callable[[Session], Optional[str]]] = {
    "1": import_menu,
    "2": format_menu,
    "3": cleaning_menu,
    "4": analysis_menu,
    "5": export_menu,
    "6": history_menu,
}


def show_main_menu() -> str:
    print("\n==============================")
    print("  数据预处理与分析工具 - 主菜单")
    print("==============================")
    for key, name in MODULE_NAMES.items():
        print(f"{key}. {name}")
    print("0. 退出程序")
    while True:
        choice = ask("请选择功能：")
        if choice == "0" or choice in MODULE_NAMES:
            return choice
        print("输入无效，请输入主菜单中的编号。")


def main() -> None:
    pd.set_option("display.max_columns", None)
    pd.set_option("display.width", 200)
    session = Session()
    print("欢迎使用命令行数据预处理与分析工具。")
    target: Optional[str] = None
    try:
        while True:
            if target is None:
                target = show_main_menu()
                if target == "0":
                    break
            target = MODULE_HANDLERS[target](session)
    except ExitRequested:
        pass
    print("感谢使用，再见！")
