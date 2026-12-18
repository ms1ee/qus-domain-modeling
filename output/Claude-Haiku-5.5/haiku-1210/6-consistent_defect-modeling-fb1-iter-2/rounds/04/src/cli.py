"""命令行交互界面：菜单系统、会话状态以及各功能模块的交互流程。"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Callable, Optional

import pandas as pd

import analysis
import data_loader
import data_processor as dp
import exporter
from history import OperationHistory
from utils import (
    JumpRequest,
    UserExit,
    ask,
    ask_column,
    ask_float,
    ask_int,
    ask_multi_option,
    ask_nonempty,
    ask_option,
    ask_text,
    ask_yes_no,
    ensure_output_dir,
    print_dataframe,
    print_error,
    print_info,
    print_success,
    print_title,
)

DELIMITER_OPTIONS = [
    ("逗号 (,)", ","),
    ("分号 (;)", ";"),
    ("竖线 (|)", "|"),
    ("制表符 (\\t)", "\t"),
    ("空格 ( )", " "),
]
TEXT_MARKING_OPTIONS = [("不加引号", "none"), ("单引号 '", "single"), ("双引号 \"", "double")]
NUMBER_FORMAT_OPTIONS = [("普通小数（四舍五入）", "decimal"), ("百分比", "percent"), ("科学计数法", "scientific")]
DATE_FORMAT_OPTIONS = [
    ("ISO 8601 日期 (YYYY-MM-DD)", "date"),
    ("ISO 8601 日期时间 (YYYY-MM-DDTHH:MM:SS)", "datetime"),
]
STRING_MODE_OPTIONS = [
    ("不处理", "none"),
    ("转大写", "upper"),
    ("转小写", "lower"),
    ("首字母大写", "title"),
    ("去除所有空格", "remove_spaces"),
    ("过滤特殊字符", "filter_special"),
]
ENCODING_OPTIONS = [
    ("utf-8", "utf-8"),
    ("utf-8-sig（带BOM，便于Excel识别）", "utf-8-sig"),
    ("gbk", "gbk"),
    ("gb18030", "gb18030"),
    ("自定义编码", "custom"),
]
MISSING_FILL_OPTIONS = [
    ("均值 (mean)", "mean"),
    ("中位数 (median)", "median"),
    ("众数 (mode)", "mode"),
    ("自定义数值", "custom"),
]
IQR_HANDLING_OPTIONS = [
    ("标记异常（新增标记列）", "mark"),
    ("边界值替换（截断到上下界）", "bound"),
    ("中位数替换", "median"),
]
ZSCORE_HANDLING_OPTIONS = [
    ("标记异常（新增标记列）", "mark"),
    ("中位数替换", "median"),
]
BINNING_OPTIONS = [("等宽分箱", "equal_width"), ("等频分箱", "equal_frequency")]
CORRELATION_OPTIONS = [("Pearson 相关系数", "pearson"), ("Spearman 秩相关系数", "spearman")]
TRANSFORM_OPTIONS = [
    ("行转列（按键聚合）", "row_to_column"),
    ("列转行（逐行合并，逗号分隔）", "column_to_row"),
]


def run_safely(action: Callable[[], None]) -> None:
    """执行操作并将业务异常转换为中文错误提示；控制流异常继续向上抛出。"""
    try:
        action()
    except (UserExit, JumpRequest):
        raise
    except Exception as exc:  # noqa: BLE001 - 统一向用户展示中文错误信息
        print_error(f"操作失败：{exc}")


def ask_text_keep(prompt: str, current: str) -> str:
    """回车保持原值；输入 - 表示清空。"""
    text = ask(prompt)
    if text == "":
        return current
    if text == "-":
        return ""
    return text


@dataclass
class MenuItem:
    label: str
    command_key: str
    action: Optional[Callable[[], None]] = None


class CommandMenu:
    """命令菜单：按编号或命令键选择功能，支持全局命令直接切换。"""

    def __init__(self, title: str, items: list[MenuItem]):
        self.title = title
        self.items = items

    def show(self, root: bool) -> None:
        print(f"\n===== {self.title} =====")
        for index, item in enumerate(self.items, start=1):
            print(f"  {index}. {item.label}")
        print(f"  0. {'退出程序' if root else '返回上一级'}")
        print("  提示：/1-/5 切换到对应功能，/h 操作历史，/m 主菜单，/q 退出程序")

    def find(self, text: str) -> Optional[MenuItem]:
        if text.isdigit():
            index = int(text)
            if 1 <= index <= len(self.items):
                return self.items[index - 1]
            return None
        for item in self.items:
            if item.command_key == text:
                return item
        return None

    def run(self, root: bool = False) -> None:
        while True:
            self.show(root)
            text = ask("请输入功能编号或命令键: ").lower()
            if text == "0":
                if root:
                    raise UserExit()
                return
            item = self.find(text)
            if item is None or item.action is None:
                print_error("无效的选择，请输入菜单中的编号或命令键。")
                continue
            run_safely(item.action)


class Application:
    """应用程序：维护会话状态并调度各功能菜单。"""

    def __init__(self) -> None:
        self.data_file: Optional[data_loader.DataFile] = None
        self.sheets: dict[str, pd.DataFrame] = {}
        self.current_sheet: Optional[str] = None
        self.working: Optional[pd.DataFrame] = None
        self.transform_config = dp.TransformationConfig()
        self.formatting_rule = dp.FormattingRule()
        self.history = OperationHistory()
        self.main_menu = CommandMenu("主菜单", [
            MenuItem("数据导入", "import", lambda: self.route("1")),
            MenuItem("数据格式操作", "format", lambda: self.route("2")),
            MenuItem("数据内容清洗", "clean", lambda: self.route("3")),
            MenuItem("统计分析", "stats", lambda: self.route("4")),
            MenuItem("数据拆分与导出", "export", lambda: self.route("5")),
            MenuItem("操作历史", "history", lambda: self.route("h")),
        ])

    # ------------------------------------------------------------------
    # 调度
    # ------------------------------------------------------------------

    def run(self) -> None:
        print("欢迎使用命令行数据预处理与分析工具（随时输入 /q 退出，/1-/5 或 /h 可直接切换功能）")
        target: Optional[str] = None
        while True:
            try:
                if target is None:
                    self.main_menu.run(root=True)
                else:
                    self.route(target)
                target = None
            except JumpRequest as jump:
                target = None if jump.target == "m" else jump.target
            except UserExit:
                print("感谢使用，再见！")
                return

    def route(self, key: str) -> None:
        handlers = {
            "1": self.menu_import,
            "2": self.menu_format,
            "3": self.menu_clean,
            "4": self.menu_stats,
            "5": self.menu_export,
            "h": self.menu_history,
        }
        handler = handlers.get(key)
        if handler is None:
            raise ValueError("未知的功能入口。")
        handler()

    def menu_import(self) -> None:
        CommandMenu("数据导入", [
            MenuItem("打开Excel文件并导入工作表", "open", self.action_open_file),
            MenuItem("选择或批量导入工作表", "sheets", self.action_load_sheets),
            MenuItem("切换当前工作表", "switch", self.action_switch_sheet),
            MenuItem("查看数据元信息", "meta", self.action_show_metadata),
            MenuItem("数据预览", "preview", self.action_preview),
        ]).run()

    def menu_format(self) -> None:
        CommandMenu("数据格式操作", [
            MenuItem("行列转换", "transform", self.action_transform),
            MenuItem("枚举值替换", "enum", self.action_enum_replace),
            MenuItem("数值格式化", "numfmt", self.action_number_format),
            MenuItem("日期标准化", "date", self.action_date_standardize),
            MenuItem("字符串处理", "string", self.action_string_process),
            MenuItem("设置转换与格式化参数", "config", self.action_config),
        ]).run()

    def menu_clean(self) -> None:
        CommandMenu("数据内容清洗", [
            MenuItem("缺失值统计（按记录）", "missstat", self.action_missing_stats),
            MenuItem("删除缺失值记录", "missdel", self.action_missing_delete),
            MenuItem("缺失值填充（数值字段）", "missfill", self.action_missing_fill),
            MenuItem("IQR异常值检测", "iqr", self.action_iqr_detect),
            MenuItem("IQR异常值处理", "iqrhandle", self.action_iqr_handle),
            MenuItem("Z-score标准化与异常处理", "zscore", self.action_zscore),
        ]).run()

    def menu_stats(self) -> None:
        CommandMenu("统计分析", [
            MenuItem("描述性统计", "desc", self.action_descriptive),
            MenuItem("频数分布（分箱）", "freq", self.action_frequency),
            MenuItem("相关系数分析", "corr", self.action_correlation),
        ]).run()

    def menu_export(self) -> None:
        CommandMenu("数据拆分与导出", [
            MenuItem("按字段拆分并导出Excel（每个取值一个文件）", "splitexcel", self.action_split_excel),
            MenuItem("按字段拆分并批量导出CSV", "splitcsv", self.action_split_csv),
            MenuItem("导出当前数据为Excel", "exportall", self.action_export_all),
        ]).run()

    def menu_history(self) -> None:
        CommandMenu("操作历史", [
            MenuItem("查看历史记录列表", "list", self.action_history_list),
            MenuItem("查看某条记录详情", "detail", self.action_history_detail),
            MenuItem("保存历史记录到文件", "save", self.action_history_save),
            MenuItem("从文件加载历史记录", "load", self.action_history_load),
        ]).run()

    # ------------------------------------------------------------------
    # 辅助方法
    # ------------------------------------------------------------------

    def _require_file(self) -> data_loader.DataFile:
        if self.data_file is None:
            raise ValueError("请先在“数据导入”中打开Excel文件。")
        return self.data_file

    def _require_data(self) -> pd.DataFrame:
        if self.working is None:
            raise ValueError("请先在“数据导入”中导入工作表数据。")
        return self.working

    def _columns(self) -> list[str]:
        return [str(column) for column in self._require_data().columns]

    def _fields_of_type(self, data_type: str) -> list[str]:
        df = self._require_data()
        names = [str(column) for column in df.columns if dp.infer_data_type(df[column]) == data_type]
        if not names:
            raise ValueError(f"当前数据中没有{data_type}型字段。")
        return names

    def _pick_columns(self, prompt: str, columns: list[str]) -> list[str]:
        indexes = ask_multi_option(prompt, columns)
        return [columns[index] for index in indexes]

    def _record(self, operation: str, content) -> None:
        self.history.record(operation, content)

    def _apply(self, operation: str, result: pd.DataFrame) -> None:
        self.working = result.reset_index(drop=True)
        self._record(operation, self.working)
        print_success(f"{operation}完成，当前数据共 {len(self.working)} 行、{len(self.working.columns)} 列。")
        print_dataframe(self.working.head(5), max_rows=5)

    def _ask_mapping(self) -> dict[str, str]:
        mapping: dict[str, str] = {}
        print_info("请输入枚举值映射，格式为 源值=目标值，直接回车结束输入。")
        while True:
            text = ask("映射 (源值=目标值): ")
            if not text:
                break
            if "=" not in text:
                print_error("格式错误，请使用 源值=目标值 的格式。")
                continue
            source, target = (part.strip() for part in text.split("=", 1))
            if not source:
                print_error("源值不能为空。")
                continue
            mapping[source] = target
            print_info(f"  已添加：{source} -> {target}")
        return mapping

    # ------------------------------------------------------------------
    # 数据导入
    # ------------------------------------------------------------------

    def action_open_file(self) -> None:
        path = ask_nonempty("请输入Excel文件路径（.xlsx/.xls）: ").strip('"').strip("'")
        self.data_file = data_loader.open_excel_file(path)
        self.sheets = {}
        self.working = None
        self.current_sheet = None
        print_success(
            f"文件读取成功：{self.data_file.file_name}"
            f"（格式：{self.data_file.file_format}，工作表数量：{self.data_file.sheet_count}）"
        )
        for index, name in enumerate(self.data_file.sheet_names, start=1):
            print(f"  {index}. {name}")
        if ask_yes_no("是否现在导入工作表数据？", True):
            self.action_load_sheets()

    def action_load_sheets(self) -> None:
        data_file = self._require_file()
        names = list(data_file.sheet_names)
        indexes = ask_multi_option("请选择要导入的工作表编号（逗号分隔，输入 all 表示全部）: ",
                                   names, allow_all=True)
        selected = [names[index] for index in indexes]
        self.sheets = data_loader.read_worksheets(data_file, selected)
        self.current_sheet = selected[0]
        self.working = self.sheets[self.current_sheet].copy()
        for name in selected:
            info = data_loader.build_worksheet_info(name, self.sheets[name])
            print(f"  工作表 '{name}'：{info.row_count} 行 × {info.column_count} 列")
        print_success(f"已导入 {len(selected)} 个工作表，当前工作表：{self.current_sheet}")

    def action_switch_sheet(self) -> None:
        if not self.sheets:
            raise ValueError("请先导入工作表。")
        names = list(self.sheets)
        choice = ask_option("请选择要切换到的工作表: ", [(name, name) for name in names])
        if self.current_sheet is not None and self.working is not None:
            self.sheets[self.current_sheet] = self.working
        self.current_sheet = choice
        self.working = self.sheets[choice].copy()
        print_success(f"当前工作表已切换为：{choice}")

    def action_show_metadata(self) -> None:
        df = self._require_data()
        info = data_loader.build_worksheet_info(str(self.current_sheet), df)
        print_title(f"数据元信息：{info.name}")
        print(f"行数：{info.row_count}  列数：{info.column_count}")
        type_labels = {dp.NUMERIC_TYPE: "数值", dp.TEXT_TYPE: "文本", dp.DATE_TYPE: "日期"}
        rows = []
        for field_info in data_loader.build_field_info(df):
            rows.append({
                "字段名": field_info.name,
                "数据类型": type_labels.get(field_info.data_type, field_info.data_type),
                "唯一值数量": field_info.distinct_value_count,
                "缺失比例": f"{field_info.missing_value_proportion:.2%}",
                "是否分类字段": "是" if field_info.is_categorical else "否",
            })
        print_dataframe(pd.DataFrame(rows), max_rows=200)
        self._record("查看数据元信息", pd.DataFrame(rows))

    def action_preview(self) -> None:
        df = self._require_data()
        rows = ask_int("请输入预览行数（回车默认 10）: ", default=10, minimum=1, maximum=1000)
        print_title(f"数据预览（前 {rows} 行）")
        print_dataframe(data_loader.preview_rows(df, rows), max_rows=rows)

    # ------------------------------------------------------------------
    # 数据格式操作
    # ------------------------------------------------------------------

    def action_transform(self) -> None:
        df = self._require_data()
        mode = ask_option("请选择转换方式: ", TRANSFORM_OPTIONS)
        if mode == "row_to_column":
            self._row_to_column(df)
        else:
            self._column_to_row(df)

    def _row_to_column(self, df: pd.DataFrame) -> None:
        cfg = self.transform_config
        columns = self._columns()
        key = ask_column(columns, "请选择聚合键字段（编号或名称）: ")
        value_candidates = [column for column in columns if column != key]
        value = ask_column(value_candidates, "请选择值字段（编号或名称）: ")
        result = dp.row_to_column(df, key, value, delimiter=cfg.delimiter,
                                  connector=cfg.connector, prefix=cfg.prefix, suffix=cfg.suffix)
        print_title("行转列结果")
        print_dataframe(result, max_rows=50)
        self._finish_transform("行转列", result)

    def _column_to_row(self, df: pd.DataFrame) -> None:
        cfg = self.transform_config
        column = ask_column(self._columns(), "请选择要转换的字段（编号或名称）: ")
        result = dp.column_to_row(df, column, connector=cfg.connector, prefix=cfg.prefix,
                                  suffix=cfg.suffix, text_marking=cfg.text_marking)
        print_title("列转行结果（逗号分隔）")
        print_dataframe(result, max_rows=5)
        self._finish_transform("列转行", result)

    def _finish_transform(self, operation: str, result: pd.DataFrame) -> None:
        self._record(operation, result)
        if ask_yes_no("是否用转换结果替换当前工作数据？", False):
            self.working = result.reset_index(drop=True)
            print_success(f"已用{operation}结果替换当前工作数据。")

    def action_enum_replace(self) -> None:
        df = self._require_data()
        column = ask_column(self._columns(), "请选择要替换枚举值的字段（编号或名称）: ")
        mapping = self._ask_mapping()
        if not mapping:
            raise ValueError("未输入任何映射关系。")
        result = dp.replace_enum_values(df, column, mapping)
        existing = self.formatting_rule.enum_mappings.get(column, {})
        self.formatting_rule.enum_mappings[column] = {**existing, **mapping}
        self._apply("枚举值替换", result)

    def action_number_format(self) -> None:
        df = self._require_data()
        column = ask_column(self._fields_of_type(dp.NUMERIC_TYPE), "请选择数值字段: ")
        number_format = ask_option("请选择数值格式: ", NUMBER_FORMAT_OPTIONS)
        places = ask_int(f"小数位数 0-10（回车默认 {self.formatting_rule.decimal_places}）: ",
                         default=self.formatting_rule.decimal_places, minimum=0, maximum=10)
        result = dp.format_numeric_column(df, column, places, number_format)
        self._apply("数值格式化", result)

    def action_date_standardize(self) -> None:
        df = self._require_data()
        column = ask_column(self._fields_of_type(dp.DATE_TYPE), "请选择日期字段: ")
        date_format = ask_option("请选择日期输出格式: ", DATE_FORMAT_OPTIONS)
        result = dp.standardize_dates(df, column, date_format)
        self._apply("日期标准化", result)

    def action_string_process(self) -> None:
        df = self._require_data()
        column = ask_column(self._fields_of_type(dp.TEXT_TYPE), "请选择文本字段: ")
        mode = ask_option("请选择字符串处理方式: ", STRING_MODE_OPTIONS)
        result = dp.process_strings(df, column, mode)
        self._apply("字符串处理", result)

    def action_config(self) -> None:
        cfg = self.transform_config
        rule = self.formatting_rule
        print_title("转换与格式化参数设置")
        print(f"当前：分隔符={cfg.delimiter!r} 连接符={cfg.connector!r} 前缀={cfg.prefix!r} "
              f"后缀={cfg.suffix!r} 文本标记={cfg.text_marking} 小数位={rule.decimal_places} "
              f"数值格式={rule.number_format} 日期格式={rule.date_format} "
              f"字符串处理={rule.string_processing_mode}")
        print("（回车保持当前值，输入 - 表示清空文本参数）")
        cfg.delimiter = ask_option("请选择行转列的分隔符: ", DELIMITER_OPTIONS)
        cfg.connector = ask_text_keep(f"请输入连接符（当前 {cfg.connector!r}）: ", cfg.connector)
        cfg.prefix = ask_text_keep(f"请输入前缀文本（当前 {cfg.prefix!r}）: ", cfg.prefix)
        cfg.suffix = ask_text_keep(f"请输入后缀文本（当前 {cfg.suffix!r}）: ", cfg.suffix)
        cfg.text_marking = ask_option("请选择列转行的文本标记方式: ", TEXT_MARKING_OPTIONS)
        rule.decimal_places = ask_int(f"小数位数 0-10（回车保持 {rule.decimal_places}）: ",
                                      default=rule.decimal_places, minimum=0, maximum=10)
        rule.number_format = ask_option("请选择默认数值格式: ", NUMBER_FORMAT_OPTIONS)
        rule.date_format = ask_option("请选择日期格式: ", DATE_FORMAT_OPTIONS)
        rule.string_processing_mode = ask_option("请选择字符串处理模式: ", STRING_MODE_OPTIONS)
        print_success("参数设置已保存。")
        self._record("设置转换与格式化参数", {
            "delimiter": cfg.delimiter, "connector": cfg.connector, "prefix": cfg.prefix,
            "suffix": cfg.suffix, "text_marking": cfg.text_marking,
            "decimal_places": rule.decimal_places, "number_format": rule.number_format,
            "date_format": rule.date_format, "string_processing_mode": rule.string_processing_mode,
        })

    # ------------------------------------------------------------------
    # 数据内容清洗
    # ------------------------------------------------------------------

    def action_missing_stats(self) -> None:
        df = self._require_data()
        stats = dp.missing_value_stats(df)
        print_title("缺失值统计（按记录）")
        print(f"总记录数：{stats['total_records']}")
        print(f"含缺失值的记录数：{stats['records_with_missing']}")
        print(f"含缺失值记录占比：{stats['missing_record_proportion']:.2%}")
        print("各记录缺失字段数分布：")
        for missing_count, records in stats["missing_count_distribution"].items():
            print(f"  缺失 {missing_count} 个字段的记录：{records} 条")
        self._record("缺失值统计", stats)

    def action_missing_delete(self) -> None:
        df = self._require_data()
        columns = None
        if ask_yes_no("是否仅依据指定字段判断缺失？", False):
            columns = self._pick_columns("请选择用于判断缺失的字段（逗号分隔编号）: ", self._columns())
        result = dp.delete_missing_rows(df, columns)
        print_success(f"将删除 {len(df) - len(result)} 条含缺失值的记录。")
        self._apply("删除缺失值记录", result)

    def action_missing_fill(self) -> None:
        df = self._require_data()
        column = ask_column(self._fields_of_type(dp.NUMERIC_TYPE), "请选择数值字段: ")
        method = ask_option("请选择填充方式: ", MISSING_FILL_OPTIONS)
        if method == "custom":
            method = ask_nonempty("请输入自定义填充数值: ")
        result = dp.handle_missing_values_fill(df, column, method)
        print_info(f"字段 '{column}' 缺失值：{int(df[column].isna().sum())} -> "
                   f"{int(result[column].isna().sum())}")
        self._apply("缺失值填充", result)

    def action_iqr_detect(self) -> None:
        df = self._require_data()
        column = ask_column(self._fields_of_type(dp.NUMERIC_TYPE), "请选择数值字段: ")
        q1, q3, lower, upper = analysis.compute_iqr_bounds(df[column])
        outliers = analysis.detect_outliers_iqr(df, column)
        print_title(f"IQR异常检测：{column}")
        print(f"Q1={q1:.4f}  Q3={q3:.4f}  下界={lower:.4f}  上界={upper:.4f}")
        print(f"异常记录数：{len(outliers)}")
        print_dataframe(outliers, max_rows=20)
        self._record(f"IQR异常检测-{column}", {
            "q1": q1, "q3": q3, "lower_bound": lower, "upper_bound": upper,
            "outlier_count": int(len(outliers)),
        })

    def action_iqr_handle(self) -> None:
        df = self._require_data()
        column = ask_column(self._fields_of_type(dp.NUMERIC_TYPE), "请选择数值字段: ")
        mode = ask_option("请选择异常值处理方式: ", IQR_HANDLING_OPTIONS)
        result = analysis.handle_iqr_outliers(df, column, mode)
        self._apply("IQR异常值处理", result)

    def action_zscore(self) -> None:
        df = self._require_data()
        column = ask_column(self._fields_of_type(dp.NUMERIC_TYPE), "请选择数值字段: ")
        threshold = ask_float("请输入Z-score阈值（大于0，回车默认 3）: ", default=3.0,
                              minimum=0, strict=True)
        mode = ask_option("请选择异常值处理方式: ", ZSCORE_HANDLING_OPTIONS)
        result = analysis.apply_zscore(df, column, threshold, mode)
        self._apply("Z-score标准化与异常处理", result)

    # ------------------------------------------------------------------
    # 统计分析
    # ------------------------------------------------------------------

    def action_descriptive(self) -> None:
        df = self._require_data()
        column = ask_column(self._columns(), "请选择要统计的字段（编号或名称）: ")
        stats = analysis.get_descriptive_stats(df, column)
        print_title(f"描述性统计：{column}")
        if "mean" in stats:
            print(f"  均值：{stats['mean']:.4f}")
            print(f"  中位数：{stats['median']:.4f}")
            print(f"  标准差：{stats['std']:.4f}")
            print(f"  极差：{stats['range']:.4f}")
            print(f"  25% 分位数（Q1）：{stats['quartiles']['25%']:.4f}")
            print(f"  75% 分位数（Q3）：{stats['quartiles']['75%']:.4f}")
        else:
            print(f"  唯一值数量：{stats['unique_count']}")
            print(f"  众数：{stats['mode']}")
            rows = [
                {"取值": key, "频数": stats["counts"][key],
                 "频率": f"{stats['frequencies'][key]:.2%}"}
                for key in stats["counts"]
            ]
            print_dataframe(pd.DataFrame(rows, columns=["取值", "频数", "频率"]), max_rows=100)
        self._record(f"描述性统计-{column}", stats)

    def action_frequency(self) -> None:
        df = self._require_data()
        column = ask_column(self._fields_of_type(dp.NUMERIC_TYPE), "请选择数值字段: ")
        method = ask_option("请选择分箱方式: ", BINNING_OPTIONS)
        bins = ask_int("请输入分箱数量 2-100（回车默认 10）: ", default=10, minimum=2, maximum=100)
        table = analysis.frequency_distribution(df, column, method, bins)
        print_title(f"频数分布：{column}")
        print_dataframe(table, max_rows=100)
        self._record(f"频数分布-{column}", table)

    def action_correlation(self) -> None:
        df = self._require_data()
        numeric = self._fields_of_type(dp.NUMERIC_TYPE)
        if len(numeric) < 2:
            raise ValueError("相关分析至少需要两个数值字段。")
        indexes = ask_multi_option("请选择参与分析的数值字段（至少两个，逗号分隔）: ", numeric)
        if len(indexes) < 2:
            raise ValueError("请至少选择两个数值字段。")
        selected = [numeric[index] for index in indexes]
        method = ask_option("请选择相关系数方法: ", CORRELATION_OPTIONS)
        matrix = analysis.correlation_matrix(df, selected, method)
        print_title(f"相关系数矩阵（{method}）")
        print(matrix.round(4).to_string())
        self._record(f"相关系数-{method}", matrix.round(4))

    # ------------------------------------------------------------------
    # 数据拆分与导出
    # ------------------------------------------------------------------

    def _split_data(self) -> tuple[str, dict[str, pd.DataFrame]]:
        df = self._require_data()
        field_name = ask_column(self._columns(), "请选择用于拆分的字段（编号或名称）: ")
        groups, missing = exporter.split_by_field(df, field_name)
        if not groups:
            raise ValueError("拆分字段没有有效取值。")
        print_info(f"拆分字段 '{field_name}' 共 {len(groups)} 个取值，"
                   f"跳过缺失值记录 {missing} 条。")
        for group, subset in list(groups.items())[:20]:
            print(f"  取值 '{group}'：{len(subset)} 条记录")
        if len(groups) > 20:
            print(f"  ...（其余 {len(groups) - 20} 个取值未列出）")
        return field_name, groups

    def action_split_excel(self) -> None:
        field_name, groups = self._split_data()
        prefix = ask_text("请输入输出文件名前缀（回车默认 拆分结果）: ", "拆分结果")
        apply_format = ask_yes_no("是否应用已配置的格式化规则导出？", False)
        output_dir = ensure_output_dir("split_excel")
        results = exporter.export_split_excel(groups, output_dir, prefix,
                                              self.formatting_rule, apply_format)
        print_title("导出结果")
        for group, sheet_name, path in results:
            problems = exporter.check_sheet_name(group)
            if problems:
                print_info(f"  注意：取值 '{group}' 不是合法工作表名（{'、'.join(problems)}），"
                           f"已调整为 '{sheet_name}'")
            print(f"  取值 '{group}' -> 工作表 '{sheet_name}' -> {path}")
        print_success(f"共导出 {len(results)} 个Excel文件，目录：{output_dir}")
        self._record("按字段拆分导出Excel", {
            "field": field_name, "file_count": len(results),
            "output_dir": output_dir, "apply_formatting": apply_format,
        })

    def action_split_csv(self) -> None:
        field_name, groups = self._split_data()
        delimiter = ask_option("请选择CSV分隔符: ", DELIMITER_OPTIONS)
        encoding = ask_option("请选择文件编码: ", ENCODING_OPTIONS)
        if encoding == "custom":
            encoding = ask_nonempty("请输入编码名称（如 utf-8、gbk）: ")
        exporter.validate_encoding(encoding)
        prefix = ask_text("请输入输出文件名前缀（回车默认 拆分结果）: ", "拆分结果")
        apply_format = ask_yes_no("是否应用已配置的格式化规则导出？", False)
        output_dir = ensure_output_dir("split_csv")
        paths = exporter.export_split_csv(groups, output_dir, prefix, delimiter, encoding,
                                          self.formatting_rule, apply_format)
        for path in paths:
            print(f"  已导出：{path}")
        print_success(f"共批量导出 {len(paths)} 个CSV文件，编码：{encoding}")
        self._record("按字段拆分批量导出CSV", {
            "field": field_name, "file_count": len(paths), "encoding": encoding,
            "output_dir": output_dir, "apply_formatting": apply_format,
        })

    def action_export_all(self) -> None:
        df = self._require_data()
        apply_format = ask_yes_no("是否应用已配置的格式化规则导出？", False)
        name = ask_text("请输入导出文件名（不含扩展名，回车默认 当前数据）: ", "当前数据")
        file_name = exporter._safe_filename(name) + ".xlsx"
        path = os.path.join(ensure_output_dir("export"), file_name)
        sheet = exporter.make_sheet_name(self.current_sheet or "Sheet1", set())
        exporter.export_dataframe_excel(df, path, sheet_name=sheet,
                                        rule=self.formatting_rule, apply_formatting=apply_format)
        print_success(f"已导出Excel文件：{path}")
        self._record("导出当前数据为Excel", {"path": path, "apply_formatting": apply_format})

    # ------------------------------------------------------------------
    # 操作历史
    # ------------------------------------------------------------------

    def action_history_list(self) -> None:
        print_title("操作历史记录")
        if len(self.history) == 0:
            print_info("暂无历史记录。")
            return
        for index, entry in enumerate(self.history.entries, start=1):
            print(f"  {index}. [{entry.timestamp}] {entry.operation_type}")

    def action_history_detail(self) -> None:
        total = len(self.history)
        if total == 0:
            raise ValueError("暂无历史记录。")
        index = ask_int(f"请输入记录编号（1-{total}）: ", minimum=1, maximum=total)
        entry = self.history.get(index - 1)
        print_title(f"历史记录 {index}：{entry.operation_type}（{entry.timestamp}）")
        print(entry.result_snapshot)

    def action_history_save(self) -> None:
        default_path = os.path.join(ensure_output_dir("history"), "history.json")
        path = ask_text(f"请输入保存路径（回车默认 {default_path}）: ", default_path)
        count = self.history.save(path)
        print_success(f"已保存 {count} 条历史记录到：{path}")

    def action_history_load(self) -> None:
        path = ask_nonempty("请输入历史记录文件路径: ").strip('"').strip("'")
        count = self.history.load(path)
        print_success(f"已加载 {count} 条历史记录，当前共 {len(self.history)} 条。")
