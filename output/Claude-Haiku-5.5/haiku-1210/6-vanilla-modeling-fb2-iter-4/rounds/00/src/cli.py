"""命令行交互界面：主菜单、功能子菜单、输入校验、会话状态管理。"""

import datetime as dt
import os
import re
import uuid
from dataclasses import dataclass

import pandas as pd

from analysis import (
    calculate_iqr_bounds,
    correlation,
    correlation_matrix,
    detect_outliers_iqr,
    detect_outliers_zscore,
    frequency_distribution,
    get_descriptive_stats,
    handle_outliers,
    zscore_normalize,
)
from data_io import (
    get_metadata,
    list_worksheets,
    load_result_file,
    normalize_path,
    parse_sheet_selection,
    preview_data,
    read_worksheets,
)
from data_processor import (
    apply_formatting_rules,
    column_to_row,
    format_numeric,
    handle_missing_values_fill,
    load_mapping_table,
    missing_value_report,
    process_strings,
    replace_enumerated_values,
    row_to_column,
    standardize_dates,
)
from exporter import export_split_to_csv, export_split_to_excel, save_dataframe, split_by_field
from history import OperationHistory

APP_TITLE = "命令行数据预处理与分析工具"
DEFAULT_PREVIEW_ROWS = 10
MAX_PREVIEW_ROWS = 1000


@dataclass
class MenuItem:
    """菜单项：显示标签与对应命令。"""
    label: str
    command: str


MAIN_MENU_ITEMS = [
    MenuItem("数据导入与预览", "data_import"),
    MenuItem("数据格式操作", "data_format"),
    MenuItem("数据内容清洗", "data_cleaning"),
    MenuItem("统计分析", "statistics"),
    MenuItem("数据拆分与导出", "data_export"),
    MenuItem("操作历史", "history"),
]


class MainMenu:
    """主菜单。"""

    def __init__(self, title, items):
        self.title = title
        self.items = items

    def render(self):
        lines = [f"\n===== {self.title} ====="]
        for index, item in enumerate(self.items, 1):
            lines.append(f"  {index}. {item.label}")
        lines.append("  0. 退出程序")
        lines.append("提示：在子菜单中输入 j1~j6 可直接切换到对应的主功能。")
        return "\n".join(lines)


class _Jump(Exception):
    """直接切换到其他功能的控制信号。"""

    def __init__(self, target):
        super().__init__(target)
        self.target = target


class _Cancelled(Exception):
    """用户取消当前操作。"""


class CommandLineInterface:
    """命令行交互界面，维护会话状态（数据集、预览设置、格式化规则、操作历史）。"""

    def __init__(self):
        self.session_id = uuid.uuid4().hex
        self.language = "zh-CN"
        self.main_menu = MainMenu(APP_TITLE, MAIN_MENU_ITEMS)
        self.history = OperationHistory(self.session_id)
        self.datasets = {}
        self.active_name = None
        self.preview_rows = DEFAULT_PREVIEW_ROWS
        self.formatting_rules = []
        self._handlers = {
            "data_import": self._menu_data_import,
            "data_format": self._menu_data_format,
            "data_cleaning": self._menu_data_cleaning,
            "statistics": self._menu_statistics,
            "data_export": self._menu_data_export,
            "history": self._menu_history,
        }

    # ------------------------------------------------------------ 主循环

    def run(self):
        print("=" * 50)
        print(APP_TITLE)
        print("=" * 50)
        target = "main"
        try:
            while True:
                try:
                    if target == "main":
                        target = self._show_main_menu()
                        if target == "exit":
                            break
                        continue
                    target = self._handlers[target]() or "main"
                except _Jump as jump:
                    target = jump.target
        except (KeyboardInterrupt, EOFError):
            print("\n检测到退出指令。")
        print("感谢使用，再见！")

    def _show_main_menu(self):
        print(self.main_menu.render())
        while True:
            raw = self._raw_input("请输入功能编号: ").strip()
            if raw == "0":
                return "exit"
            if raw.isdigit() and 1 <= int(raw) <= len(MAIN_MENU_ITEMS):
                return MAIN_MENU_ITEMS[int(raw) - 1].command
            print("输入无效，请输入主菜单中的功能编号（0 退出）。")

    # ------------------------------------------------------------ 输入工具

    def _raw_input(self, prompt):
        return input(prompt)

    def _menu_choice(self, title, labels):
        """显示子菜单并返回所选下标；返回 None 表示返回主菜单；j1~j6 直接跳转。"""
        print(f"\n--- {title} ---")
        for index, label in enumerate(labels, 1):
            print(f"  {index}. {label}")
        print("  0. 返回主菜单")
        while True:
            raw = self._raw_input("请输入选项编号: ").strip()
            if raw == "0":
                return None
            if re.fullmatch(r"[jJ]\d+", raw):
                number = int(raw[1:])
                if 1 <= number <= len(MAIN_MENU_ITEMS):
                    raise _Jump(MAIN_MENU_ITEMS[number - 1].command)
                print(f"跳转编号无效，可选范围 j1 到 j{len(MAIN_MENU_ITEMS)}。")
                continue
            if raw.isdigit() and 1 <= int(raw) <= len(labels):
                return int(raw) - 1
            print("输入无效，请输入列表中的编号（0 返回主菜单，j1~j6 直接切换功能）。")

    def _run_submenu(self, title, labels, actions):
        while True:
            choice = self._menu_choice(title, labels)
            if choice is None:
                return None
            self._safe(actions[choice])

    def _safe(self, action, *args):
        try:
            return action(*args)
        except _Jump:
            raise
        except _Cancelled:
            print("操作已取消。")
        except ValueError as exc:
            print(f"操作失败：{exc}")
        except Exception as exc:
            print(f"操作失败：{exc}")
        return None

    def _input_text(self, prompt, allow_empty=False):
        while True:
            value = self._raw_input(prompt).strip()
            if value or allow_empty:
                return value
            print("输入不能为空，请重新输入。")

    def _input_int(self, prompt, minimum, maximum, default=None):
        while True:
            raw = self._raw_input(prompt).strip()
            if raw == "" and default is not None:
                return default
            try:
                value = int(raw)
            except ValueError:
                print("请输入整数。")
                continue
            if minimum <= value <= maximum:
                return value
            print(f"输入超出范围，请输入 {minimum} 到 {maximum} 之间的整数。")

    def _input_positive_float(self, prompt, default=None):
        while True:
            raw = self._raw_input(prompt).strip()
            if raw == "" and default is not None:
                return default
            try:
                value = float(raw)
            except ValueError:
                print("请输入数字。")
                continue
            if value > 0:
                return value
            print("输入必须大于0。")

    def _confirm(self, prompt):
        while True:
            raw = self._raw_input(f"{prompt} (y/n): ").strip().lower()
            if raw in ("y", "yes", "是"):
                return True
            if raw in ("n", "no", "否"):
                return False
            print("请输入 y 或 n。")

    def _select_option(self, title, options):
        """显示编号选项并返回所选下标（0 取消）。"""
        if not options:
            raise ValueError("没有可选项。")
        print(f"\n{title}")
        for index, option in enumerate(options, 1):
            print(f"  {index}. {option}")
        print("  0. 取消")
        while True:
            raw = self._raw_input("请输入编号: ").strip()
            if raw == "0":
                raise _Cancelled()
            if raw.isdigit() and 1 <= int(raw) <= len(options):
                return int(raw) - 1
            print("输入无效，请输入列表中的编号。")

    def _select_column(self, df, title, numeric_only=False):
        columns = [
            column for column in df.columns
            if not numeric_only or pd.api.types.is_numeric_dtype(df[column])
        ]
        if not columns:
            raise ValueError("当前数据集中没有符合条件的字段。")
        labels = [str(column) for column in columns]
        return columns[self._select_option(title, labels)]

    def _require_dataset(self):
        if self.active_name is None or self.active_name not in self.datasets:
            raise ValueError("当前没有可用数据集，请先在“数据导入与预览”中导入数据。")
        return self.datasets[self.active_name]

    @staticmethod
    def _clean_path(raw):
        return normalize_path(raw) if raw and str(raw).strip() else ""

    @staticmethod
    def _timestamp():
        return dt.datetime.now().strftime("%Y%m%d_%H%M%S")

    @staticmethod
    def _default_output_dir():
        return os.path.join(os.getcwd(), "output")

    def _unique_dataset_key(self, name):
        key = name
        index = 1
        while key in self.datasets:
            key = f"{name}_{index}"
            index += 1
        return key

    def _choose_csv_options(self):
        delimiter_index = self._select_option(
            "请选择CSV分隔符", ["逗号 (,)", "分号 (;)", "Tab 制表符"]
        )
        delimiter = [",", ";", "\t"][delimiter_index]
        encoding_index = self._select_option("请选择编码", ["UTF-8 (带BOM)", "UTF-8", "GBK"])
        encoding = ["utf-8-sig", "utf-8", "gbk"][encoding_index]
        return delimiter, encoding

    def _print_metadata(self, df):
        metadata = get_metadata(df)
        table = pd.DataFrame([
            {
                "字段名": item["name"],
                "数据类型": item["typeLabel"],
                "缺失比例": f"{item['missingValueProportion']:.2%}",
            }
            for item in metadata
        ])
        print(f"数据规模：{len(df)} 行 × {df.shape[1]} 列")
        if not table.empty:
            print(table.to_string(index=False))

    def _save_dataframe_interactive(self, df):
        index = self._select_option("请选择保存格式", ["Excel 文件 (.xlsx)", "CSV 文件 (.csv)"])
        extension = [".xlsx", ".csv"][index]
        default_path = os.path.join(self._default_output_dir(), f"result_{self._timestamp()}{extension}")
        raw = self._input_text(f"请输入保存路径（回车使用默认路径 {default_path}）：", allow_empty=True)
        path = self._clean_path(raw) or default_path
        if not path.lower().endswith(extension):
            path += extension
        delimiter, encoding = ",", "utf-8-sig"
        if extension == ".csv":
            delimiter, encoding = self._choose_csv_options()
        saved = save_dataframe(df, path, delimiter, encoding)
        print(f"结果已保存：{saved}")
        return saved

    def _apply_result(self, result, operation, rule=None):
        """展示处理结果，询问是否替换当前数据集、是否保存文件，并记录操作历史。"""
        rows = min(self.preview_rows, len(result))
        print(f"\n处理结果：{len(result)} 行 × {result.shape[1]} 列，前 {rows} 行预览：")
        print(result.head(rows).to_string())
        if self._confirm("是否用处理结果替换当前数据集"):
            self.datasets[self.active_name] = result.reset_index(drop=True)
            print("当前数据集已更新。")
            if rule:
                self.formatting_rules.append(rule)
        saved_path = ""
        if self._confirm("是否将处理结果保存为文件"):
            saved_path = self._save_dataframe_interactive(result)
        self.history.add_record(operation, saved_path)

    def _make_formatter(self, apply):
        if not apply:
            return None
        if not self.formatting_rules:
            print("提示：当前没有已配置的格式化规则，将按原始数据导出。")
            return None
        rules = list(self.formatting_rules)
        return lambda frame: apply_formatting_rules(frame, rules)

    def _input_output_dir(self):
        default = self._default_output_dir()
        raw = self._input_text(f"请输入输出目录（回车默认 {default}）：", allow_empty=True)
        return os.path.abspath(self._clean_path(raw) or default)

    # ------------------------------------------------------------ 数据导入与预览

    def _menu_data_import(self):
        labels = [
            "导入Excel文件（选择工作表）",
            "查看当前数据集元数据",
            "预览当前数据集",
            "设置预览行数",
            "切换当前数据集",
        ]
        actions = [
            self._action_import,
            self._action_metadata,
            self._action_preview,
            self._action_set_preview_rows,
            self._action_switch_dataset,
        ]
        return self._run_submenu("数据导入与预览", labels, actions)

    def _action_import(self):
        raw = self._input_text("请输入Excel文件路径（.xlsx/.xls）：")
        path = self._clean_path(raw)
        sheets = list_worksheets(path)
        print("工作簿包含以下工作表：")
        for index, name in enumerate(sheets, 1):
            print(f"  {index}. {name}")
        print("可输入：'全部'（回车默认）、单个序号（如 2）、多个序号（如 1,3）或范围（如 2-4）。")
        selection = self._input_text("请选择要导入的工作表：", allow_empty=True)
        names = parse_sheet_selection(selection, sheets)
        datasets = read_worksheets(path, names)
        keys = []
        for name in names:
            key = self._unique_dataset_key(name)
            self.datasets[key] = datasets[name]
            keys.append(key)
        self.active_name = keys[0]
        for key in keys:
            frame = self.datasets[key]
            print(f"\n已导入工作表“{key}”：")
            self._print_metadata(frame)
        self.history.add_record("数据导入", path)

    def _action_metadata(self):
        df = self._require_dataset()
        print(f"当前数据集：{self.active_name}")
        self._print_metadata(df)

    def _action_preview(self):
        df = self._require_dataset()
        print(f"当前数据集：{self.active_name}（前 {self.preview_rows} 行）")
        print(preview_data(df, self.preview_rows).to_string())

    def _action_set_preview_rows(self):
        self.preview_rows = self._input_int(
            f"请输入预览行数（1-{MAX_PREVIEW_ROWS}，当前 {self.preview_rows}）：",
            1, MAX_PREVIEW_ROWS, default=self.preview_rows,
        )
        print(f"预览行数已设置为 {self.preview_rows}。")

    def _action_switch_dataset(self):
        self._require_dataset()
        names = list(self.datasets.keys())
        index = self._select_option("请选择数据集", names)
        self.active_name = names[index]
        print(f"当前数据集已切换为“{self.active_name}”。")

    # ------------------------------------------------------------ 数据格式操作

    def _menu_data_format(self):
        labels = [
            "行列转换（行转列 / 列转行）",
            "枚举值替换（映射表）",
            "数值格式化",
            "日期标准化",
            "字符串处理",
        ]
        actions = [
            self._action_row_column,
            self._action_mapping,
            self._action_numeric,
            self._action_date,
            self._action_string,
        ]
        return self._run_submenu("数据格式操作", labels, actions)

    def _action_row_column(self):
        df = self._require_dataset()
        mode = self._select_option(
            "请选择转换模式", ["行转列（按聚合键合并值字段）", "列转行（按分隔符逐行拆分）"]
        )
        if mode == 0:
            key = self._select_column(df, "请选择聚合键字段（分组依据）：")
            value = self._select_column(df, "请选择值字段（需要合并的字段）：")
            connector = self._raw_input("请输入连接符（直接回车默认为逗号）：")
            if connector == "":
                connector = ","
            prefix = self._raw_input("请输入前缀文本（可留空）：")
            suffix = self._raw_input("请输入后缀文本（可留空）：")
            result = row_to_column(df, key, value, connector, prefix, suffix)
            self._apply_result(result, "行转列")
        else:
            column = self._select_column(df, "请选择需要拆分的字段：")
            delimiter_index = self._select_option(
                "请选择分隔符", ["自动识别", "逗号 (,)", "分号 (;)", "空格", "Tab 制表符"]
            )
            delimiter = ["auto", ",", ";", " ", "\t"][delimiter_index]
            prefix = self._raw_input("请输入前缀文本（可留空）：")
            suffix = self._raw_input("请输入后缀文本（可留空）：")
            marking_index = self._select_option(
                "请选择文本标记方式", ["不加标记", "单引号 (')", '双引号 (")']
            )
            marking = ["none", "single", "double"][marking_index]
            result = column_to_row(df, column, delimiter, prefix, suffix, marking)
            self._apply_result(result, "列转行")

    def _action_mapping(self):
        df = self._require_dataset()
        raw = self._input_text("请输入映射表文件路径（首行表头，第一列原始值，第二列替换值）：")
        mapping = load_mapping_table(self._clean_path(raw))
        print(f"已加载映射条目 {len(mapping)} 条。")
        column = self._select_column(df, "请选择需要替换枚举值的字段：")
        result = replace_enumerated_values(df, column, mapping)
        self._apply_result(
            result, "枚举值替换",
            {"type": "mapping", "column": column, "mapping": mapping},
        )

    def _action_numeric(self):
        df = self._require_dataset()
        column = self._select_column(df, "请选择数值字段：", numeric_only=True)
        places = self._input_int("请输入小数位数（0-10，默认2）：", 0, 10, default=2)
        index = self._select_option(
            "请选择数值格式", ["小数格式（保留小数位）", "百分比格式", "科学计数法"]
        )
        numeric_format = ["fixed", "percent", "scientific"][index]
        result = format_numeric(df, column, places, numeric_format)
        self._apply_result(
            result, "数值格式化",
            {"type": "numeric", "column": column,
             "decimal_places": places, "numeric_format": numeric_format},
        )

    def _action_date(self):
        df = self._require_dataset()
        column = self._select_column(df, "请选择日期字段：")
        index = self._select_option(
            "请选择日期格式", ["ISO 8601（YYYY-MM-DD）", "自定义格式（如 %d/%m/%Y）"]
        )
        if index == 0:
            date_format = "iso"
        else:
            date_format = self._input_text("请输入自定义日期格式（strftime 格式）：")
            try:
                dt.datetime(2020, 1, 2).strftime(date_format)
            except ValueError as exc:
                raise ValueError(f"日期格式无效：{exc}") from exc
        result = standardize_dates(df, column, date_format)
        self._apply_result(
            result, "日期标准化",
            {"type": "date", "column": column, "date_format": date_format},
        )

    def _action_string(self):
        df = self._require_dataset()
        column = self._select_column(df, "请选择需要处理的字段：")
        index = self._select_option(
            "请选择字符串处理方式",
            ["转大写", "转小写", "首字母大写", "去除首尾空格", "去除所有空格", "过滤特殊字符"],
        )
        mode = ["upper", "lower", "title", "strip", "remove_spaces", "filter_special"][index]
        result = process_strings(df, column, mode)
        self._apply_result(
            result, "字符串处理",
            {"type": "string", "column": column, "mode": mode},
        )

    # ------------------------------------------------------------ 数据内容清洗

    def _menu_data_cleaning(self):
        labels = [
            "缺失值统计",
            "缺失值处理（删除 / 填充）",
            "异常值检测（IQR）",
            "Z-score 标准化与阈值检测",
            "异常值处理（标记 / 删除 / 替换）",
        ]
        actions = [
            self._action_missing_stats,
            self._action_missing_handle,
            self._action_iqr_detect,
            self._action_zscore,
            self._action_outlier_handle,
        ]
        return self._run_submenu("数据内容清洗", labels, actions)

    def _action_missing_stats(self):
        df = self._require_dataset()
        field_table, record_stats = missing_value_report(df)
        print("\n字段级缺失统计：")
        print(field_table.to_string())
        print("\n记录级缺失统计：")
        for key, value in record_stats.items():
            print(f"  {key}: {value}")

    def _action_missing_handle(self):
        df = self._require_dataset()
        column = self._select_column(df, "请选择需要处理缺失值的字段：")
        index = self._select_option(
            "请选择处理方式",
            ["删除该字段缺失的记录", "均值填充（仅数值型）", "中位数填充（仅数值型）",
             "众数填充", "自定义值填充"],
        )
        if index == 4:
            value = self._raw_input("请输入自定义填充值：")
            if value == "":
                raise ValueError("自定义填充值不能为空。")
            method = f"custom:{value}"
        else:
            method = ["drop", "mean", "median", "mode"][index]
        before = int(df[column].isna().sum())
        result = handle_missing_values_fill(df, column, method)
        after = int(result[column].isna().sum())
        print(f"字段“{column}”缺失数：处理前 {before}，处理后 {after}，记录数 {len(result)}。")
        self._apply_result(result, "缺失值处理")

    def _action_iqr_detect(self):
        df = self._require_dataset()
        column = self._select_column(df, "请选择数值字段：", numeric_only=True)
        lower, upper = calculate_iqr_bounds(df, column)
        outliers = detect_outliers_iqr(df, column)
        print(f"IQR 正常范围：[{lower:.4f}, {upper:.4f}]，异常记录数：{len(outliers)}")
        if not outliers.empty:
            print(outliers.head(self.preview_rows).to_string())

    def _action_zscore(self):
        df = self._require_dataset()
        column = self._select_column(df, "请选择数值字段：", numeric_only=True)
        threshold = self._input_positive_float("请输入Z-score阈值（如 3）：", default=3.0)
        z = zscore_normalize(df, column)
        outliers = detect_outliers_zscore(df, column, threshold)
        print(f"|Z| > {threshold} 的异常记录数：{len(outliers)}")
        preview = pd.DataFrame({column: df[column], z.name: z})
        print(preview.head(self.preview_rows).to_string())
        if self._confirm("是否将Z-score标准化结果添加为新字段"):
            new_df = df.copy()
            new_df[z.name] = z
            self.datasets[self.active_name] = new_df
            print(f"已添加字段“{z.name}”。")
            self.history.add_record("Z-score标准化")

    def _action_outlier_handle(self):
        df = self._require_dataset()
        column = self._select_column(df, "请选择数值字段：", numeric_only=True)
        method_index = self._select_option("请选择检测方法", ["IQR 方法", "Z-score 方法"])
        method = ["iqr", "zscore"][method_index]
        threshold = 3.0
        if method == "zscore":
            threshold = self._input_positive_float("请输入Z-score阈值（默认3）：", default=3.0)
        handling_index = self._select_option(
            "请选择处理方式",
            ["标记异常值（新增标记字段）", "删除异常值记录", "截断替换为边界值", "替换为中位数"],
        )
        handling = ["mark", "delete", "cap", "median"][handling_index]
        result = handle_outliers(df, column, method, handling, threshold)
        self._apply_result(result, "异常值处理")

    # ------------------------------------------------------------ 统计分析

    def _menu_statistics(self):
        labels = [
            "描述性统计",
            "频数分布（等宽 / 等频分箱）",
            "两字段相关系数",
            "数值字段相关矩阵",
        ]
        actions = [
            self._action_descriptive,
            self._action_frequency,
            self._action_correlation,
            self._action_correlation_matrix,
        ]
        return self._run_submenu("统计分析", labels, actions)

    def _action_descriptive(self):
        df = self._require_dataset()
        column = self._select_column(df, "请选择需要统计的字段：")
        stats = get_descriptive_stats(df, column)
        print(f"\n字段“{column}”描述性统计：")
        if "mean" in stats:
            rows = [
                ("均值", stats["mean"]),
                ("中位数", stats["median"]),
                ("标准差", stats["std"]),
                ("极差", stats["range"]),
                ("Q1（25%分位数）", stats["quartiles"]["25%"]),
                ("Q3（75%分位数）", stats["quartiles"]["75%"]),
            ]
            for name, value in rows:
                print(f"  {name}: {value:.4f}")
        else:
            table = pd.DataFrame({
                "频数": pd.Series(stats["counts"], dtype="int64"),
                "频率": pd.Series(stats["frequencies"], dtype="float64"),
            })
            table["频率"] = table["频率"].map(lambda rate: f"{rate:.2%}")
            print(table.to_string())
            print(f"  众数: {stats['mode']}")
            print(f"  唯一值数量: {stats['unique_count']}")

    def _action_frequency(self):
        df = self._require_dataset()
        column = self._select_column(df, "请选择数值字段：", numeric_only=True)
        method_index = self._select_option("请选择分箱方式", ["等宽分箱", "等频分箱"])
        method = ["equal_width", "equal_frequency"][method_index]
        bins = self._input_int("请输入分箱数量（2-100，默认10）：", 2, 100, default=10)
        table = frequency_distribution(df, column, method, bins)
        print(table.to_string(index=False))

    def _action_correlation(self):
        df = self._require_dataset()
        column1 = self._select_column(df, "请选择第一个数值字段：", numeric_only=True)
        column2 = self._select_column(df, "请选择第二个数值字段：", numeric_only=True)
        method_index = self._select_option("请选择相关系数方法", ["Pearson", "Spearman"])
        method = ["pearson", "spearman"][method_index]
        value = correlation(df, column1, column2, method)
        print(f"{column1} 与 {column2} 的 {method.capitalize()} 相关系数：{value:.4f}")
        self.history.add_record("相关系数计算")

    def _action_correlation_matrix(self):
        df = self._require_dataset()
        method_index = self._select_option("请选择相关系数方法", ["Pearson", "Spearman"])
        method = ["pearson", "spearman"][method_index]
        matrix = correlation_matrix(df, method)
        print(matrix.round(4).to_string())
        self.history.add_record("相关矩阵计算")

    # ------------------------------------------------------------ 数据拆分与导出

    def _menu_data_export(self):
        labels = [
            "按分类字段拆分并导出为 Excel（独立文件）",
            "按分类字段拆分并导出为 CSV",
            "批量导出所有已导入工作表为 CSV",
            "查看已配置的格式化规则",
        ]
        actions = [
            self._action_split_excel,
            self._action_split_csv,
            self._action_batch_csv,
            self._action_show_rules,
        ]
        return self._run_submenu("数据拆分与导出", labels, actions)

    def _print_split_summary(self, groups):
        print("拆分结果：")
        for key, part in groups.items():
            print(f"  {key}: {len(part)} 行")

    def _action_split_excel(self):
        df = self._require_dataset()
        field = self._select_column(df, "请选择拆分依据的分类字段：")
        groups = split_by_field(df, field)
        self._print_split_summary(groups)
        output_dir = self._input_output_dir()
        apply = self._confirm("导出时是否应用已配置的格式化规则")
        results = export_split_to_excel(groups, output_dir, self._make_formatter(apply))
        for item in results:
            print(f"已导出：{item['path']}（工作表：{item['sheetName']}，{item['rowCount']} 行）")
        self.history.add_record("拆分导出（Excel）", output_dir)

    def _action_split_csv(self):
        df = self._require_dataset()
        field = self._select_column(df, "请选择拆分依据的分类字段：")
        groups = split_by_field(df, field)
        self._print_split_summary(groups)
        delimiter, encoding = self._choose_csv_options()
        output_dir = self._input_output_dir()
        apply = self._confirm("导出时是否应用已配置的格式化规则")
        results = export_split_to_csv(
            groups, output_dir, delimiter, encoding, self._make_formatter(apply)
        )
        for item in results:
            print(f"已导出：{item['path']}（{item['rowCount']} 行）")
        self.history.add_record("拆分导出（CSV）", output_dir)

    def _action_batch_csv(self):
        if not self.datasets:
            raise ValueError("当前没有已导入的数据集。")
        delimiter, encoding = self._choose_csv_options()
        output_dir = self._input_output_dir()
        apply = self._confirm("导出时是否应用已配置的格式化规则")
        results = export_split_to_csv(
            self.datasets, output_dir, delimiter, encoding, self._make_formatter(apply)
        )
        for item in results:
            print(f"已导出：{item['path']}（{item['rowCount']} 行）")
        self.history.add_record("批量导出（CSV）", output_dir)

    def _action_show_rules(self):
        if not self.formatting_rules:
            print("当前没有已配置的格式化规则。")
            return
        print("已配置的格式化规则：")
        for index, rule in enumerate(self.formatting_rules, 1):
            details = {k: v for k, v in rule.items() if k not in ("mapping",)}
            if "mapping" in rule:
                details["mapping条目数"] = len(rule["mapping"])
            print(f"  {index}. {details}")

    # ------------------------------------------------------------ 操作历史

    def _menu_history(self):
        labels = [
            "查看操作历史",
            "保存历史记录到文件（JSON）",
            "加载历史记录文件",
            "加载并预览历史结果文件",
        ]
        actions = [
            self._action_view_history,
            self._action_save_history,
            self._action_load_history,
            self._action_load_result,
        ]
        return self._run_submenu("操作历史", labels, actions)

    def _action_view_history(self):
        print(self.history.format_table())

    def _action_save_history(self):
        default_path = os.path.join(self._default_output_dir(), f"history_{self._timestamp()}.json")
        raw = self._input_text(f"请输入保存路径（回车默认 {default_path}）：", allow_empty=True)
        path = self.history.save(self._clean_path(raw) or default_path)
        print(f"历史记录已保存：{path}")

    def _action_load_history(self):
        raw = self._input_text("请输入历史记录文件路径（.json）：")
        count = self.history.load(self._clean_path(raw))
        print(f"已加载 {count} 条历史记录。")

    def _action_load_result(self):
        raw = self._input_text("请输入历史结果文件路径（.csv/.xlsx/.xls）：")
        path = self._clean_path(raw)
        df = load_result_file(path)
        stem = os.path.splitext(os.path.basename(path))[0] or "result"
        key = self._unique_dataset_key(stem)
        self.datasets[key] = df
        self.active_name = key
        print(f"已加载结果文件为数据集“{key}”：")
        print(preview_data(df, self.preview_rows).to_string())
        self.history.add_record("加载结果文件", path)
