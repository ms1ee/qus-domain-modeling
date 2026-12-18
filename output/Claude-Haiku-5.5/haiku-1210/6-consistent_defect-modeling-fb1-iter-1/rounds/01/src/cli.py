"""命令行交互界面模块：菜单、输入校验与各功能流程。"""

from __future__ import annotations

import codecs
import datetime as dt
import math
import os
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import pandas as pd

from . import analysis as an
from . import data_io
from . import data_processor as dp
from .session import Session

MAIN_MENU: List[Tuple[str, str]] = [
    ("1", "数据导入"),
    ("2", "数据格式操作"),
    ("3", "数据内容清洗"),
    ("4", "统计分析"),
    ("5", "数据拆分与导出"),
    ("6", "操作历史"),
]
MAIN_KEYS = {key for key, _ in MAIN_MENU}
PREVIEW_ROWS = 10
COMMAND_HINT = "提示：输入 /m 返回主菜单，/q 退出程序，>编号 直接跳转到其他功能（如 >3）。"
CSV_DELIMITERS: List[Tuple[str, str]] = [(",", "逗号 ,"), (";", "分号 ;"), ("\t", "制表符"), ("|", "竖线 |")]
MARK_CHOICES: List[Tuple[str, str]] = [("single", "单引号 '"), ("double", '双引号 "'), ("none", "不加标记")]
NUMBER_CHOICES: List[Tuple[str, str]] = [
    ("decimal", "普通小数（四舍五入）"),
    ("percent", "百分比"),
    ("scientific", "科学计数法"),
]
DATE_CHOICES: List[Tuple[str, str]] = [
    ("date", "日期 YYYY-MM-DD"),
    ("datetime", "日期时间 YYYY-MM-DDTHH:MM:SS"),
]
STRING_CHOICES: List[Tuple[str, str]] = [
    ("upper", "转大写"),
    ("lower", "转小写"),
    ("title", "首字母大写"),
    ("trim", "去除首尾空格"),
    ("remove_spaces", "去除所有空格"),
    ("filter_special", "过滤特殊字符"),
]


class NavigateTo(Exception):
    """用户请求跳转到指定菜单。"""

    def __init__(self, target: str) -> None:
        super().__init__(target)
        self.target = target


class ExitApp(Exception):
    """用户请求退出程序。"""


def _timestamp() -> str:
    return dt.datetime.now().strftime("%Y%m%d_%H%M%S")


def parse_index_selection(raw: str, total: int, multi: bool = False, allow_all: bool = False) -> List[int]:
    """解析编号输入（如 2、1,3、1-3、all），返回从0开始的索引列表。"""
    text = raw.strip().lower().replace("，", ",")
    if not text:
        raise ValueError("输入不能为空。")
    if text == "all":
        if not allow_all:
            raise ValueError("该选项不支持 all，请输入编号。")
        return list(range(total))
    chosen: List[int] = []
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            start_text, _, end_text = part.partition("-")
            if not (start_text.strip().isdigit() and end_text.strip().isdigit()):
                raise ValueError("范围格式应为 起始-结束，例如 1-3。")
            start, end = int(start_text), int(end_text)
            if start > end:
                raise ValueError("范围的起始值不能大于结束值。")
            numbers = list(range(start, end + 1))
        elif part.isdigit():
            numbers = [int(part)]
        else:
            raise ValueError(f"'{part}' 不是有效的编号。")
        for number in numbers:
            if not 1 <= number <= total:
                raise ValueError(f"编号 {number} 超出范围（1-{total}）。")
            if number - 1 not in chosen:
                chosen.append(number - 1)
    if not chosen:
        raise ValueError("请至少选择一个编号。")
    if not multi and len(chosen) > 1:
        raise ValueError("该操作只能选择一个编号。")
    return chosen


def format_value(value: Any) -> str:
    if isinstance(value, float):
        return "N/A" if math.isnan(value) else f"{value:.4f}"
    return str(value)


class CommandLineApp:
    """命令行应用主体。"""

    def __init__(self) -> None:
        self.session = Session()
        self.handlers: Dict[str, Callable[[], None]] = {
            "1": self.menu_import,
            "2": self.menu_format,
            "3": self.menu_cleaning,
            "4": self.menu_statistics,
            "5": self.menu_split_export,
            "6": self.menu_history,
        }

    # ------------------------------------------------------------------
    # 输入工具
    # ------------------------------------------------------------------
    def prompt(self, message: str) -> str:
        raw = input(message).strip()
        lowered = raw.lower()
        if lowered == "/q":
            raise ExitApp()
        if lowered == "/m":
            raise NavigateTo("main")
        if raw.startswith(">") and raw[1:].strip() in MAIN_KEYS:
            raise NavigateTo(raw[1:].strip())
        return raw

    def ask_required(self, message: str) -> str:
        while True:
            raw = self.prompt(message)
            if raw:
                return raw
            print("输入不能为空，请重新输入。")

    def ask_text(self, message: str, default: str = "") -> str:
        raw = self.prompt(message)
        return raw if raw else default

    def ask_int(
        self,
        message: str,
        default: Optional[int] = None,
        minimum: Optional[int] = None,
        maximum: Optional[int] = None,
    ) -> int:
        while True:
            raw = self.prompt(message)
            if not raw and default is not None:
                return default
            try:
                value = int(raw)
            except ValueError:
                print("输入无效：请输入整数。")
                continue
            if minimum is not None and value < minimum:
                print(f"输入无效：数值不能小于 {minimum}。")
                continue
            if maximum is not None and value > maximum:
                print(f"输入无效：数值不能大于 {maximum}。")
                continue
            return value

    def ask_float(self, message: str, positive: bool = False) -> float:
        while True:
            raw = self.prompt(message)
            try:
                value = float(raw)
            except ValueError:
                print("输入无效：请输入数值。")
                continue
            if not math.isfinite(value):
                print("输入无效：数值必须为有限数。")
                continue
            if positive and value <= 0:
                print("输入无效：数值必须大于0。")
                continue
            return value

    def ask_yes_no(self, message: str, default: bool = False) -> bool:
        while True:
            raw = self.prompt(message).lower()
            if raw == "":
                return default
            if raw in ("y", "yes", "是"):
                return True
            if raw in ("n", "no", "否"):
                return False
            print("输入无效：请输入 y 或 n。")

    def ask_choice(self, message: str, choices: Sequence[Tuple[Any, str]]) -> Any:
        for number, (_, label) in enumerate(choices, 1):
            print(f"  {number}. {label}")
        while True:
            raw = self.prompt(message)
            if raw.isdigit() and 1 <= int(raw) <= len(choices):
                return choices[int(raw) - 1][0]
            print("输入无效：请输入列表中的编号。")

    def ask_index(
        self, message: str, items: Sequence[str], multi: bool = False, allow_all: bool = False
    ) -> List[int]:
        for number, item in enumerate(items, 1):
            print(f"  {number}. {item}")
        hint = "可输入多个编号（逗号分隔）或范围（如1-3）" if multi else "请输入单个编号"
        print(f"  （{hint}）")
        while True:
            raw = self.prompt(message)
            try:
                return parse_index_selection(raw, len(items), multi, allow_all)
            except ValueError as exc:
                print(f"输入无效：{exc}")

    def ask_column(self, message: str, df: pd.DataFrame, numeric_only: bool = False) -> Any:
        candidates = [c for c in df.columns if not numeric_only or an.is_numeric_series(df[c])]
        if not candidates:
            raise ValueError("当前数据中没有符合条件的字段。")
        choices = [(c, f"{c}（{an.classify_data_type(df[c])}）") for c in candidates]
        return self.ask_choice(message, choices)

    def ask_columns(self, message: str, df: pd.DataFrame, numeric_only: bool = False) -> List[Any]:
        candidates = [c for c in df.columns if not numeric_only or an.is_numeric_series(df[c])]
        if not candidates:
            raise ValueError("当前数据中没有符合条件的字段。")
        indices = self.ask_index(message, [str(c) for c in candidates], multi=True)
        return [candidates[i] for i in indices]

    def ask_encoding(self) -> str:
        while True:
            raw = self.ask_text("请输入文件编码（默认 utf-8-sig）: ", "utf-8-sig")
            try:
                codecs.lookup(raw)
                return raw
            except LookupError:
                print("输入无效：不支持的编码名称。")

    def ask_csv_options(self) -> Tuple[str, str]:
        delimiter = self.ask_choice("请选择CSV分隔符: ", CSV_DELIMITERS)
        encoding = self.ask_encoding()
        return delimiter, encoding

    def ask_output_path(self, default_name: str) -> str:
        raw = self.prompt(f"请输入保存文件名（直接回车使用默认名 {default_name}）: ")
        name = data_io.normalize_path(raw) if raw else default_name
        if not os.path.splitext(name)[1]:
            name += os.path.splitext(default_name)[1]
        if not os.path.isabs(name):
            name = self.session.output_path(name)
        if os.path.exists(name) and not self.ask_yes_no(f"文件 {name} 已存在，是否覆盖？(y/n，默认n): "):
            raise ValueError("已取消保存。")
        return name

    def current_df(self) -> pd.DataFrame:
        return self.session.working_df

    def print_preview(self, df: pd.DataFrame, rows: int = PREVIEW_ROWS) -> None:
        print(df.head(rows).to_string())

    def print_nested(self, data: Any, indent: int = 0) -> None:
        pad = "  " * indent
        if isinstance(data, dict):
            for key, value in data.items():
                if isinstance(value, dict):
                    print(f"{pad}{key}:")
                    self.print_nested(value, indent + 1)
                else:
                    print(f"{pad}{key}: {format_value(value)}")
        else:
            print(f"{pad}{format_value(data)}")

    def commit(self, new_df: pd.DataFrame, op_type: str, description: str) -> None:
        self.session.set_working_df(new_df)
        self.session.history.add(op_type, description)
        print(f"操作完成，当前工作表共 {len(new_df)} 行、{len(new_df.columns)} 列。")
        self.print_preview(new_df)

    def offer_save(self, payload: Any, result_type: str, description: str) -> None:
        if not self.ask_yes_no("是否将该结果保存到文件？(y/n，默认n): ", False):
            return
        ts = _timestamp()
        if isinstance(payload, pd.DataFrame):
            fmt = self.ask_choice("请选择保存格式: ", [("xlsx", "Excel（.xlsx）"), ("csv", "CSV（.csv）")])
            path = self.ask_output_path(f"{result_type}_{ts}.{fmt}")
            delimiter, encoding = ",", "utf-8-sig"
            if path.lower().endswith(".csv"):
                delimiter, encoding = self.ask_csv_options()
            data_io.save_table(payload, path, delimiter, encoding)
        else:
            path = self.ask_output_path(f"{result_type}_{ts}.json")
            data_io.save_json(payload, path)
        self.session.record_result(result_type, path, description)
        print(f"结果已保存：{path}")

    def run_submenu(self, title: str, items: List[Tuple[str, str, Callable[[], None]]]) -> None:
        while True:
            print(f"\n========== {title} ==========")
            for key, label, _ in items:
                print(f"  {key}. {label}")
            print("  0. 返回主菜单")
            raw = self.prompt("请选择操作编号: ")
            if raw == "0":
                return
            handler = next((func for key, _, func in items if key == raw), None)
            if handler is None:
                print("输入无效：请输入菜单中的编号。")
                continue
            self.session.current_menu = title
            try:
                handler()
            except (NavigateTo, ExitApp, EOFError):
                raise
            except Exception as exc:
                print(f"操作失败：{exc}")

    def choose_main_menu(self) -> str:
        print("\n========== 主菜单 ==========")
        for key, label in MAIN_MENU:
            print(f"  {key}. {label}")
        print("  0. 退出程序")
        while True:
            raw = self.prompt("请输入功能编号: ")
            if raw == "0" or raw in MAIN_KEYS:
                return raw
            print("输入无效：请输入主菜单中的编号。")

    def run(self) -> None:
        print("=" * 50)
        print("数据预处理与分析工具")
        print(COMMAND_HINT)
        target: Optional[str] = None
        try:
            while True:
                try:
                    if target is None:
                        target = self.choose_main_menu()
                        if target == "0":
                            break
                    self.handlers[target]()
                    target = None
                except NavigateTo as nav:
                    target = None if nav.target == "main" else nav.target
        except ExitApp:
            pass
        except (EOFError, KeyboardInterrupt):
            print()
        print("感谢使用，再见！")

    # ------------------------------------------------------------------
    # 1. 数据导入
    # ------------------------------------------------------------------
    def menu_import(self) -> None:
        self.run_submenu(
            "数据导入",
            [
                ("1", "导入Excel文件（选择工作表，支持批量）", self.action_import_workbook),
                ("2", "切换当前工作表", self.action_switch_sheet),
                ("3", "查看数据元数据", self.action_show_metadata),
                ("4", "数据预览", self.action_preview),
            ],
        )

    def action_import_workbook(self) -> None:
        path = data_io.validate_input_file(self.ask_required("请输入Excel文件路径（.xlsx/.xls）: "))
        names = data_io.list_sheet_names(path)
        print(f"该文件共包含 {len(names)} 个工作表：")
        indices = self.ask_index(
            "请选择要导入的工作表（如 1、1,3、1-3 或 all）: ", names, multi=True, allow_all=True
        )
        selected = [names[i] for i in indices]
        sheets = data_io.read_worksheets(path, selected)
        session = self.session
        session.workbook_path = path
        session.file_format = os.path.splitext(path)[1].lower()
        session.sheet_names = names
        session.datasets = sheets
        session.active_sheet = selected[0]
        session.history.add("数据导入", f"导入文件 {os.path.basename(path)}，工作表：{', '.join(selected)}")
        print("导入完成：")
        for name in selected:
            df = sheets[name]
            print(f"  - {name}: {len(df)} 行 × {len(df.columns)} 列")
        print(f"当前工作表已切换为：{selected[0]}")

    def action_switch_sheet(self) -> None:
        if not self.session.datasets:
            raise ValueError("请先导入数据。")
        names = list(self.session.datasets.keys())
        index = self.ask_index("请选择要切换到的工作表编号: ", names)[0]
        self.session.active_sheet = names[index]
        print(f"当前工作表已切换为：{names[index]}")

    def action_show_metadata(self) -> None:
        df = self.current_df()
        metadata = data_io.build_metadata(df)
        table = pd.DataFrame(
            [
                {
                    "字段名": m["name"],
                    "数据类型": m["dataType"],
                    "唯一值数量": m["distinctValueCount"],
                    "缺失比例": f"{m['missingProportion']:.2%}",
                    "是否分类字段": "是" if m["isCategorical"] else "否",
                }
                for m in metadata
            ]
        )
        print(f"工作表：{self.session.active_sheet}  记录数：{len(df)}  字段数：{len(df.columns)}")
        print(table.to_string(index=False))

    def action_preview(self) -> None:
        df = self.current_df()
        rows = self.ask_int("请输入预览行数（默认10）: ", default=10, minimum=1, maximum=100000)
        print(df.head(rows).to_string())

    # ------------------------------------------------------------------
    # 2. 数据格式操作
    # ------------------------------------------------------------------
    def menu_format(self) -> None:
        self.run_submenu(
            "数据格式操作",
            [
                ("1", "行转列（按键字段汇总）", self.action_row_to_column),
                ("2", "列转行（逐行合并，逗号分隔）", self.action_column_to_row),
                ("3", "枚举值替换", self.action_enum_replace),
                ("4", "数值格式化", self.action_number_format),
                ("5", "日期标准化（ISO 8601）", self.action_date_format),
                ("6", "字符串处理", self.action_string_process),
                ("7", "设置格式化规则（用于导出）", self.action_configure_rule),
            ],
        )

    def action_row_to_column(self) -> None:
        df = self.current_df()
        key = self.ask_column("请选择聚合关键字段（键）: ", df)
        value = self.ask_column("请选择要汇总的值字段: ", df)
        if key == value:
            raise ValueError("键字段与值字段不能相同。")
        delimiter = self.ask_choice("请选择值之间的分隔符: ", dp.DELIMITER_CHOICES)
        connector = self.ask_text("请输入中间连接符（可留空）: ")
        prefix = self.ask_text("请输入前缀文本（可留空）: ")
        suffix = self.ask_text("请输入后缀文本（可留空）: ")
        result = dp.row_to_column(df, key, value, delimiter, connector, prefix, suffix)
        print("行转列结果预览：")
        self.print_preview(result)
        self.session.history.add("行转列", f"键字段={key}，值字段={value}")
        self.offer_save(result, "行转列结果", f"行转列 键={key} 值={value}")

    def action_column_to_row(self) -> None:
        df = self.current_df()
        columns = self.ask_columns("请选择要合并的字段（可多选）: ", df)
        connector = self.ask_text("请输入中间连接符（可留空）: ")
        prefix = self.ask_text("请输入前缀文本（可留空）: ")
        suffix = self.ask_text("请输入后缀文本（可留空）: ")
        mark = self.ask_choice("请选择文本标记方式: ", MARK_CHOICES)
        result = dp.column_to_row(df, columns, connector, prefix, suffix, mark)
        print("列转行结果预览：")
        self.print_preview(result)
        self.session.history.add("列转行", f"字段={', '.join(str(c) for c in columns)}")
        self.offer_save(result, "列转行结果", f"列转行 字段={columns}")

    def action_enum_replace(self) -> None:
        df = self.current_df()
        column = self.ask_column("请选择要替换的字段: ", df)
        samples = df[column].dropna().unique()[:20]
        print("部分取值示例：" + ", ".join(str(v) for v in samples))
        raw = self.ask_required("请输入映射规则（格式 原值=新值，多组之间用 ; 或 , 分隔）: ")
        mapping = dp.parse_mapping_text(raw)
        new_df = dp.replace_enum_values(df, column, mapping)
        self.commit(new_df, "枚举值替换", f"字段={column}，映射{len(mapping)}项")

    def action_number_format(self) -> None:
        df = self.current_df()
        numeric = [c for c in df.columns if an.is_numeric_series(df[c])]
        if not numeric:
            raise ValueError("当前数据中没有数值字段。")
        decimals = self.ask_int("请输入保留小数位数（默认2）: ", default=2, minimum=0, maximum=15)
        mode = self.ask_choice("请选择数值格式: ", NUMBER_CHOICES)
        new_df = dp.format_numbers(df, numeric, decimals, mode)
        rule = self.session.formatting_rule
        rule.decimal_places = decimals
        rule.number_format = mode
        self.commit(new_df, "数值格式化", f"数值字段={len(numeric)}个，小数位={decimals}，格式={mode}")

    def action_date_format(self) -> None:
        df = self.current_df()
        column = self.ask_column("请选择日期字段: ", df)
        fmt = self.ask_choice("请选择目标日期格式: ", DATE_CHOICES)
        new_df = dp.standardize_dates(df, column, fmt)
        self.session.formatting_rule.date_format = fmt
        self.commit(new_df, "日期标准化", f"字段={column}，格式={fmt}")

    def action_string_process(self) -> None:
        df = self.current_df()
        column = self.ask_column("请选择要处理的字段: ", df)
        mode = self.ask_choice("请选择字符串处理方式: ", STRING_CHOICES)
        new_df = dp.process_strings(df, column, mode)
        self.session.formatting_rule.string_mode = mode
        self.commit(new_df, "字符串处理", f"字段={column}，方式={mode}")

    def action_configure_rule(self) -> None:
        rule = self.session.formatting_rule
        print(f"当前规则：{rule.describe()}")
        rule.decimal_places = self.ask_int(
            f"请输入小数位数（回车保持 {rule.decimal_places}）: ",
            default=rule.decimal_places,
            minimum=0,
            maximum=15,
        )
        rule.number_format = self.ask_choice(
            "请选择导出时的数值格式: ", NUMBER_CHOICES + [("none", "不处理")]
        )
        rule.date_format = self.ask_choice(
            "请选择导出时的日期格式: ", DATE_CHOICES + [("none", "不处理")]
        )
        rule.string_mode = self.ask_choice(
            "请选择导出时的字符串处理方式: ", STRING_CHOICES + [("none", "不处理")]
        )
        print(f"格式化规则已保存：{rule.describe()}")

    # ------------------------------------------------------------------
    # 3. 数据内容清洗
    # ------------------------------------------------------------------
    def menu_cleaning(self) -> None:
        self.run_submenu(
            "数据内容清洗",
            [
                ("1", "缺失值统计（按记录维度）", self.action_missing_stats),
                ("2", "删除含缺失值的记录", self.action_delete_missing),
                ("3", "填充缺失值（仅数值字段）", self.action_fill_missing),
                ("4", "IQR异常值检测", self.action_iqr),
                ("5", "Z-score标准化", self.action_zscore),
                ("6", "异常值标记或替换", self.action_outlier_handle),
            ],
        )

    def action_missing_stats(self) -> None:
        df = self.current_df()
        stats = dp.missing_record_statistics(df)
        print(f"总记录数：{stats['total_records']}")
        print(f"含缺失值的记录数：{stats['records_with_missing']}")
        print(f"完整记录数：{stats['complete_records']}")
        print(f"缺失记录占比：{stats['missing_record_proportion']:.2%}")

    def action_delete_missing(self) -> None:
        df = self.current_df()
        columns: Optional[List[Any]] = None
        if self.ask_yes_no("是否仅考虑指定字段的缺失？(y/n，默认n): ", False):
            columns = self.ask_columns("请选择字段（可多选）: ", df)
        new_df = dp.delete_missing_records(df, columns)
        removed = len(df) - len(new_df)
        self.commit(new_df, "删除缺失记录", f"删除 {removed} 条记录")

    def action_fill_missing(self) -> None:
        df = self.current_df()
        column = self.ask_column("请选择要填充的数值字段: ", df, numeric_only=True)
        print(f"该字段缺失值数量：{int(df[column].isna().sum())}")
        method = self.ask_choice(
            "请选择填充方式: ",
            [("mean", "均值"), ("median", "中位数"), ("mode", "众数"), ("custom", "自定义数值")],
        )
        if method == "custom":
            method = repr(self.ask_float("请输入自定义填充值: "))
        new_df = dp.handle_missing_values_fill(df, column, method)
        self.commit(new_df, "填充缺失值", f"字段={column}，方式={method}")

    def action_iqr(self) -> None:
        df = self.current_df()
        column = self.ask_column("请选择要检测的数值字段: ", df, numeric_only=True)
        lower, upper = an.iqr_bounds(df[column])
        outliers = an.detect_outliers_iqr(df, column)
        ratio = len(outliers) / len(df) if len(df) else 0.0
        print(f"IQR 边界：下界 {lower:.4f}，上界 {upper:.4f}")
        print(f"检测到异常值记录 {len(outliers)} 条（占比 {ratio:.2%}）")
        if len(outliers):
            self.print_preview(outliers)
            self.offer_save(outliers, "IQR异常值", f"字段={column}，异常记录{len(outliers)}条")
        self.session.history.add("IQR异常检测", f"字段={column}，异常记录{len(outliers)}条")

    def action_zscore(self) -> None:
        df = self.current_df()
        column = self.ask_column("请选择要标准化的数值字段: ", df, numeric_only=True)
        threshold = self.ask_float("请输入Z-score阈值（大于0，如 3）: ", positive=True)
        new_df = dp.zscore_normalize(df, column, threshold)
        flagged = int(new_df[f"{column}_z_flag"].sum())
        self.commit(new_df, "Z-score标准化", f"字段={column}，阈值={threshold}，超阈值{flagged}条")

    def action_outlier_handle(self) -> None:
        df = self.current_df()
        column = self.ask_column("请选择要处理的数值字段: ", df, numeric_only=True)
        mode = self.ask_choice(
            "请选择异常值处理方式: ",
            [("mark", "标记异常值（新增标记列）"), ("replace", "替换为IQR边界值")],
        )
        new_df = dp.handle_outliers(df, column, mode)
        self.commit(new_df, "异常值处理", f"字段={column}，方式={mode}")

    # ------------------------------------------------------------------
    # 4. 统计分析
    # ------------------------------------------------------------------
    def menu_statistics(self) -> None:
        self.run_submenu(
            "统计分析",
            [
                ("1", "描述性统计", self.action_descriptive),
                ("2", "数值字段频数分布", self.action_distribution),
                ("3", "相关系数计算", self.action_correlation),
            ],
        )

    def action_descriptive(self) -> None:
        df = self.current_df()
        column = self.ask_column("请选择要统计的字段: ", df)
        stats = an.get_descriptive_stats(df, column)
        print(f"字段 {column} 的描述性统计：")
        self.print_nested(stats)
        self.offer_save(stats, "描述性统计", f"字段={column}")

    def action_distribution(self) -> None:
        df = self.current_df()
        column = self.ask_column("请选择数值字段: ", df, numeric_only=True)
        method = self.ask_choice(
            "请选择分箱方法: ", [("equal_width", "等宽分箱"), ("equal_frequency", "等频分箱")]
        )
        bins = self.ask_int("请输入分箱数（2-100，默认10）: ", default=10, minimum=2, maximum=100)
        table = an.frequency_distribution(df, column, method, bins)
        print(table.to_string(index=False))
        self.session.history.add("频数分布", f"字段={column}，方法={method}，分箱数={bins}")
        self.offer_save(table, "频数分布", f"字段={column}，方法={method}，分箱数={bins}")

    def action_correlation(self) -> None:
        df = self.current_df()
        numeric = [c for c in df.columns if an.is_numeric_series(df[c])]
        if len(numeric) < 2:
            raise ValueError("至少需要两个数值字段才能计算相关系数。")
        method = self.ask_choice("请选择相关系数方法: ", [("pearson", "Pearson"), ("spearman", "Spearman")])
        scope = self.ask_choice(
            "请选择计算范围: ",
            [("pair", "两个字段之间的相关系数"), ("matrix", "所有数值字段的相关矩阵")],
        )
        if scope == "pair":
            first = self.ask_column("请选择第一个数值字段: ", df, numeric_only=True)
            second = self.ask_column("请选择第二个数值字段: ", df, numeric_only=True)
            value = an.correlation_coefficient(df, first, second, method)
            print(f"{first} 与 {second} 的 {method} 相关系数：{value:.4f}")
            payload = {"method": method, "fields": [str(first), str(second)], "value": value}
            self.offer_save(payload, "相关系数", f"{first}与{second} {method}={value:.4f}")
        else:
            matrix = an.correlation_matrix(df, numeric, method)
            print(matrix.round(4).to_string())
            table = matrix.reset_index().rename(columns={"index": "字段"})
            self.offer_save(table, "相关矩阵", f"方法={method}，字段数={len(numeric)}")

    # ------------------------------------------------------------------
    # 5. 数据拆分与导出
    # ------------------------------------------------------------------
    def menu_split_export(self) -> None:
        self.run_submenu(
            "数据拆分与导出",
            [
                ("1", "按字段拆分并导出为Excel（每个取值一个工作表）", self.action_split_excel),
                ("2", "批量导出为CSV", self.action_batch_csv),
                ("3", "导出所有已导入工作表为Excel", self.action_export_all),
            ],
        )

    def _maybe_apply_rule(self, sheets: Dict[str, pd.DataFrame]) -> Dict[str, pd.DataFrame]:
        if self.ask_yes_no("是否应用已配置的格式化规则？(y/n，默认n): ", False):
            rule = self.session.formatting_rule
            print(f"应用规则：{rule.describe()}")
            return {name: dp.apply_formatting_rule(df, rule) for name, df in sheets.items()}
        return sheets

    def action_split_excel(self) -> None:
        df = self.current_df()
        column = self.ask_column("请选择拆分字段: ", df)
        splits = dp.split_by_field(df, column)
        names = list(splits.keys())
        preview = ", ".join(names[:20]) + (" ..." if len(names) > 20 else "")
        print(f"按字段 {column} 共拆分为 {len(names)} 个分组：{preview}")
        if len(names) > 100 and not self.ask_yes_no("分组数量较多，是否继续导出？(y/n): ", False):
            return
        splits = self._maybe_apply_rule(splits)
        path = self.ask_output_path(f"拆分_{column}_{_timestamp()}.xlsx")
        mapping = data_io.export_excel(splits, path)
        renamed = [f"{origin} -> {sheet}" for origin, sheet in mapping.items() if origin != sheet]
        if renamed:
            print("以下分组名称不符合Excel工作表命名规则，已自动调整：")
            for item in renamed:
                print(f"  {item}")
        print(f"已导出 {len(splits)} 个工作表到：{path}")
        self.session.record_result("拆分导出", path, f"字段={column}，分组{len(splits)}个")

    def action_batch_csv(self) -> None:
        df = self.current_df()
        mode = self.ask_choice(
            "请选择导出方式: ",
            [("single", "整个工作表导出为一个CSV文件"), ("split", "按字段拆分后批量导出为多个CSV文件")],
        )
        delimiter, encoding = self.ask_csv_options()
        if mode == "single":
            data = self._maybe_apply_rule({self.session.active_sheet: df})[self.session.active_sheet]
            path = self.ask_output_path(f"{self.session.active_sheet}_{_timestamp()}.csv")
            data_io.export_csv(data, path, delimiter, encoding)
            self.session.record_result("CSV导出", path, f"工作表={self.session.active_sheet}")
            print(f"已导出CSV文件：{path}")
        else:
            column = self.ask_column("请选择拆分字段: ", df)
            splits = self._maybe_apply_rule(dp.split_by_field(df, column))
            folder_name = self.ask_text(f"请输入输出文件夹名（默认 csv_{_timestamp()}）: ", f"csv_{_timestamp()}")
            folder = self.session.output_path(folder_name)
            paths = data_io.export_csv_batch(splits, folder, delimiter, encoding)
            self.session.record_result("CSV批量导出", folder, f"字段={column}，文件{len(paths)}个")
            print(f"已导出 {len(paths)} 个CSV文件到文件夹：{folder}")

    def action_export_all(self) -> None:
        if not self.session.has_data:
            raise ValueError("请先导入数据。")
        sheets = self._maybe_apply_rule(dict(self.session.datasets))
        path = self.ask_output_path(f"导出_{_timestamp()}.xlsx")
        mapping = data_io.export_excel(sheets, path)
        renamed = [origin for origin, sheet in mapping.items() if origin != sheet]
        if renamed:
            print(f"以下工作表名称已调整为合法名称：{', '.join(renamed)}")
        print(f"已导出 {len(sheets)} 个工作表到：{path}")
        self.session.record_result("Excel导出", path, f"工作表数={len(sheets)}")

    # ------------------------------------------------------------------
    # 6. 操作历史
    # ------------------------------------------------------------------
    def menu_history(self) -> None:
        self.run_submenu(
            "操作历史",
            [
                ("1", "查看操作历史", self.action_show_history),
                ("2", "保存操作历史到文件", self.action_save_history),
                ("3", "加载历史记录文件", self.action_load_history),
                ("4", "查看已保存的结果文件", self.action_show_saved_result),
            ],
        )

    def action_show_history(self) -> None:
        print(f"会话开始时间：{self.session.start_time.strftime('%Y-%m-%d %H:%M:%S')}")
        entries = self.session.history.entries()
        if not entries:
            print("暂无操作记录。")
            return
        for number, entry in enumerate(entries, 1):
            line = f"{number}. [{entry.timestamp}] {entry.operation_type}：{entry.description}"
            if entry.result_path:
                line += f"（结果文件：{entry.result_path}）"
            print(line)

    def action_save_history(self) -> None:
        path = self.ask_output_path(f"history_{_timestamp()}.json")
        self.session.history.save(path)
        print(f"操作历史已保存：{path}")

    def action_load_history(self) -> None:
        path = data_io.normalize_path(self.ask_required("请输入历史记录文件路径（.json）: "))
        if not os.path.isfile(path):
            raise ValueError("文件不存在，请检查路径。")
        count = self.session.history.load(path)
        print(f"已加载 {count} 条历史记录。")
        self.action_show_history()

    def action_show_saved_result(self) -> None:
        path = data_io.normalize_path(self.ask_required("请输入结果文件路径（.json/.csv/.xlsx）: "))
        if not os.path.isfile(path):
            raise ValueError("文件不存在，请检查路径。")
        extension = os.path.splitext(path)[1].lower()
        if extension == ".json":
            data = data_io.load_json(path)
            if isinstance(data, dict):
                self.print_nested(data)
            else:
                print(data)
        elif extension in (".csv", ".xlsx", ".xls"):
            table = data_io.load_table(path)
            print(f"共 {len(table)} 行 × {len(table.columns)} 列，前 {PREVIEW_ROWS} 行如下：")
            self.print_preview(table)
        else:
            raise ValueError("仅支持查看 .json、.csv、.xlsx 格式的结果文件。")


def main() -> None:
    """命令行程序入口。"""
    CommandLineApp().run()
