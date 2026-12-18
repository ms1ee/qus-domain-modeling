"""命令行交互界面模块。

提供主菜单与各功能子菜单，支持在子菜单中输入 m 返回主菜单，
输入 /编号 直接切换到其他功能；所有输入均进行有效性校验，错误提示为中文。
"""
import os
import re
from datetime import datetime

import pandas as pd

import analysis
import data_export
import data_io
import data_processor as dp
from history import OperationHistory

MAIN_MENU_ITEMS = [
    ("1", "数据导入", "import"),
    ("2", "数据格式操作", "format"),
    ("3", "数据内容清洗", "clean"),
    ("4", "统计分析", "stats"),
    ("5", "数据拆分与导出", "export"),
    ("6", "操作历史", "history"),
    ("0", "退出程序", "exit"),
]
MAIN_KEY_BY_CODE = {code: key for code, _, key in MAIN_MENU_ITEMS}

TYPE_LABELS = {"numerical": "数值型", "categorical": "分类型", "date": "日期型"}
NUMBER_FORMAT_OPTIONS = [
    ("decimal", "普通小数"),
    ("percent", "百分比"),
    ("scientific", "科学计数法"),
]
DATE_FORMAT_OPTIONS = [("none", "不设置")] + [
    (fmt, f"{fmt}（示例：{datetime(2024, 1, 31).strftime(fmt)}）") for fmt in dp.DATE_FORMATS
]
STRING_MODE_OPTIONS = [
    ("none", "不设置"),
    ("upper", "转大写"),
    ("lower", "转小写"),
    ("title", "首字母大写"),
    ("strip_spaces", "去除所有空格"),
    ("filter_special", "过滤特殊字符（保留字母、数字、汉字）"),
]
FILL_METHOD_OPTIONS = [
    ("mean", "均值填充"),
    ("median", "中位数填充"),
    ("mode", "众数填充"),
    ("zero", "零值填充"),
    ("ffill", "前向填充"),
    ("bfill", "后向填充"),
]
MARKING_OPTIONS = [
    ("none", "不加标记"),
    ("single", "单引号 '"),
    ("double", '双引号 "'),
]
OUTLIER_OPTIONS = [
    ("none", "不处理"),
    ("mark", "仅标记异常值（新增标记列）"),
    ("clip", "截断为 IQR 边界值"),
    ("median", "替换为非异常值中位数"),
    ("delete", "删除异常值所在记录"),
]


class BackToMain(Exception):
    """用户请求返回主菜单。"""


class JumpTo(Exception):
    """用户请求直接切换到某个功能。"""

    def __init__(self, key: str):
        super().__init__(key)
        self.key = key


class CommandLineInterface:
    """命令行交互主程序。"""

    def __init__(self, output_dir=None):
        self.output_dir = os.path.abspath(output_dir or os.path.join(os.getcwd(), "output"))
        self.history = OperationHistory(os.path.join(self.output_dir, "history"), max_entries=50)
        self.data_file = None
        self.datasets = {}
        self.selected_sheets = []
        self.current_sheet = None
        self.df = None
        self.preview_rows = 5
        self.formatting_rule = None
        self.handlers = {
            "import": self.menu_import,
            "format": self.menu_format,
            "clean": self.menu_clean,
            "stats": self.menu_stats,
            "export": self.menu_export,
            "history": self.menu_history,
        }

    # ------------------------------------------------------------------
    # 输入与校验
    # ------------------------------------------------------------------
    def _raw_input(self, prompt: str) -> str:
        try:
            return input(prompt).strip()
        except EOFError:
            raise SystemExit("\n输入结束，程序退出。")

    def _input(self, prompt: str) -> str:
        text = self._raw_input(prompt)
        if text.lower() == "m":
            raise BackToMain()
        if text.startswith("/") and text[1:] in MAIN_KEY_BY_CODE:
            raise JumpTo(MAIN_KEY_BY_CODE[text[1:]])
        return text

    def _ask_int(self, prompt, min_value=None, max_value=None, default=None) -> int:
        while True:
            text = self._input(prompt)
            if text == "" and default is not None:
                return default
            try:
                value = int(text)
            except ValueError:
                print("输入无效：请输入整数。")
                continue
            if (min_value is not None and value < min_value) or \
               (max_value is not None and value > max_value):
                print(f"输入无效：请输入 {min_value} 到 {max_value} 之间的整数。")
                continue
            return value

    def _ask_text(self, prompt, default=None) -> str:
        while True:
            text = self._input(prompt)
            if text == "" and default is not None:
                return default
            if text == "":
                print("输入不能为空，请重新输入。")
                continue
            return text

    def _ask_yes_no(self, prompt, default=False) -> bool:
        hint = "[Y/n]" if default else "[y/N]"
        while True:
            text = self._input(f"{prompt} {hint}：").lower()
            if text == "":
                return default
            if text in ("y", "yes", "是"):
                return True
            if text in ("n", "no", "否"):
                return False
            print("输入无效：请输入 y 或 n。")

    def _ask_choice(self, prompt, options, default=None):
        """options 为 [(值, 说明)]，返回所选值。"""
        for idx, (_, label) in enumerate(options, 1):
            print(f"  {idx}. {label}")
        while True:
            text = self._input(prompt)
            if text == "" and default is not None:
                return default
            if text.isdigit() and 1 <= int(text) <= len(options):
                return options[int(text) - 1][0]
            print("输入无效：请输入列表中的有效编号。")

    def _print_columns(self, columns) -> None:
        for idx, col in enumerate(columns, 1):
            print(f"  {idx}. {col}")

    def _ask_column(self, prompt, columns):
        if not columns:
            raise ValueError("没有可选的字段。")
        self._print_columns(columns)
        names = {str(c): c for c in columns}
        while True:
            text = self._input(prompt)
            if text.isdigit() and 1 <= int(text) <= len(columns):
                return columns[int(text) - 1]
            if text in names:
                return names[text]
            print("输入无效：请输入字段编号或字段名称。")

    def _ask_columns(self, prompt, columns) -> list:
        if not columns:
            raise ValueError("没有可选的字段。")
        self._print_columns(columns)
        names = {str(c): c for c in columns}
        while True:
            text = self._input(prompt)
            tokens = [t for t in re.split(r"[,，\s]+", text) if t]
            selected = []
            valid = bool(tokens)
            for token in tokens:
                if token.isdigit() and 1 <= int(token) <= len(columns):
                    col = columns[int(token) - 1]
                elif token in names:
                    col = names[token]
                else:
                    valid = False
                    break
                if col not in selected:
                    selected.append(col)
            if valid and selected:
                return selected
            print("输入无效：请输入有效的字段编号或名称（多个用逗号分隔）。")

    def _require_file(self) -> bool:
        if self.data_file is None:
            print("请先在『数据导入』中打开 Excel 文件。")
            return False
        return True

    def _require_data(self) -> bool:
        if self.df is None:
            print("请先在『数据导入』中选择并导入工作表后再执行此操作。")
            return False
        return True

    def _save_working(self) -> None:
        if self.current_sheet is not None and self.df is not None:
            self.datasets[self.current_sheet] = self.df

    # ------------------------------------------------------------------
    # 菜单框架
    # ------------------------------------------------------------------
    def _show_main_menu(self) -> None:
        print("\n==== 数据预处理与分析工具 - 主菜单 ====")
        for code, label, _ in MAIN_MENU_ITEMS:
            print(f"  {code}. {label}")
        status = "未导入数据"
        if self.df is not None:
            status = f"当前工作表：{self.current_sheet}（{len(self.df)} 行 × {self.df.shape[1]} 列）"
        print(f"  状态：{status}")
        print("  提示：子菜单中输入 m 返回主菜单，输入 /编号 可直接切换功能")

    def _submenu(self, title, items) -> None:
        while True:
            print(f"\n----- {title} -----")
            for idx, (label, _) in enumerate(items, 1):
                print(f"  {idx}. {label}")
            print("  0. 返回主菜单")
            choice = self._input("请选择操作编号：")
            if choice == "0":
                return
            if not choice.isdigit() or not 1 <= int(choice) <= len(items):
                print("输入无效：请输入菜单中的有效编号。")
                continue
            try:
                items[int(choice) - 1][1]()
            except (BackToMain, JumpTo, SystemExit):
                raise
            except (EOFError, KeyboardInterrupt):
                raise
            except Exception as exc:
                print(f"操作失败：{exc}")

    def run(self) -> None:
        print("=" * 56)
        print("        命令行数据预处理与分析工具")
        print("=" * 56)
        pending = None
        while True:
            try:
                if pending is None:
                    self._show_main_menu()
                    code = self._raw_input("请输入功能编号：")
                    if code not in MAIN_KEY_BY_CODE:
                        print("输入无效：请输入主菜单中列出的编号。")
                        continue
                    key = MAIN_KEY_BY_CODE[code]
                else:
                    key = pending
                    pending = None
                if key == "exit":
                    break
                self.handlers[key]()
            except JumpTo as jump:
                pending = jump.key
            except BackToMain:
                pending = None
            except (EOFError, KeyboardInterrupt):
                break
            except SystemExit:
                break
            except Exception as exc:
                print(f"操作失败：{exc}")
        print("程序已退出，再见。")

    # ------------------------------------------------------------------
    # 数据导入
    # ------------------------------------------------------------------
    def menu_import(self) -> None:
        self._submenu("数据导入", [
            ("打开 Excel 文件（.xlsx/.xls）", self.action_open_file),
            ("选择工作表导入（支持批量）", self.action_select_sheets),
            ("查看工作表列表", self.action_list_sheets),
            ("查看当前工作表元数据", self.action_show_metadata),
            ("数据预览（前 N 行）", self.action_preview),
            ("切换当前工作表", self.action_switch_sheet),
            ("恢复当前工作表原始数据", self.action_reset_sheet),
        ])

    def _print_sheet_list(self) -> None:
        for idx, name in enumerate(self.data_file.sheet_names, 1):
            status = "已选择" if name in self.selected_sheets else "未选择"
            detail = ""
            if name in self.datasets:
                data = self.datasets[name]
                detail = f"  行数：{len(data)}  列数：{data.shape[1]}"
            print(f"  {idx}. {name}  [{status}]{detail}")

    def action_open_file(self) -> None:
        path = self._ask_text("请输入 Excel 文件路径（.xlsx/.xls）：")
        self.data_file = data_io.open_data_file(path)
        self.datasets = {}
        self.selected_sheets = []
        self.current_sheet = None
        self.df = None
        print(f"文件打开成功，共 {self.data_file.sheet_count} 个工作表：")
        self._print_sheet_list()
        self.history.record("打开Excel文件", saved_path=self.data_file.file_path)

    def action_list_sheets(self) -> None:
        if not self._require_file():
            return
        self._print_sheet_list()

    def action_select_sheets(self) -> None:
        if not self._require_file():
            return
        self._print_sheet_list()
        text = self._ask_text("请输入要导入的工作表（编号或名称，多个用逗号分隔，all 表示全部）：")
        names = data_io.parse_sheet_selection(text, self.data_file.sheet_names)
        self._save_working()
        self.datasets = data_io.read_worksheets(self.data_file, names)
        self.selected_sheets = names
        self.current_sheet = names[0]
        self.df = self.datasets[names[0]]
        print("导入完成：")
        for name in names:
            info = data_io.build_worksheet_info(name, self.datasets[name])
            print(f"  {info.name}：{info.row_count} 行 × {info.column_count} 列")
        print(f"当前工作表已设置为：{self.current_sheet}")
        self.history.record("导入工作表")

    def action_show_metadata(self) -> None:
        if not self._require_data():
            return
        print(f"当前工作表：{self.current_sheet}  行数：{len(self.df)}  列数：{self.df.shape[1]}")
        metas = data_io.get_field_metadata(self.df)
        table = pd.DataFrame([{
            "字段名": m.name,
            "数据类型": TYPE_LABELS.get(m.data_type, m.data_type),
            "缺失率": f"{m.missing_rate:.2%}",
        } for m in metas])
        print(table.to_string(index=False))

    def action_preview(self) -> None:
        if not self._require_data():
            return
        rows = self._ask_int(f"请输入预览行数（1-1000，默认 {self.preview_rows}）：",
                             1, 1000, default=self.preview_rows)
        self.preview_rows = rows
        print(data_io.preview_rows(self.df, rows).to_string(index=False))

    def action_switch_sheet(self) -> None:
        if not self.selected_sheets:
            print("尚未导入任何工作表。")
            return
        for idx, name in enumerate(self.selected_sheets, 1):
            print(f"  {idx}. {name}")
        idx = self._ask_int("请输入要切换的工作表编号：", 1, len(self.selected_sheets))
        self._save_working()
        self.current_sheet = self.selected_sheets[idx - 1]
        self.df = self.datasets[self.current_sheet]
        print(f"已切换到工作表：{self.current_sheet}")

    def action_reset_sheet(self) -> None:
        if not self._require_file() or self.current_sheet is None:
            print("请先选择并导入工作表。")
            return
        if not self._ask_yes_no("确认恢复当前工作表的原始数据（未保存的修改将丢失）？", False):
            return
        self.df = data_io.read_worksheet(self.data_file, self.current_sheet)
        self.datasets[self.current_sheet] = self.df
        print("已恢复原始数据。")

    # ------------------------------------------------------------------
    # 数据格式操作
    # ------------------------------------------------------------------
    def menu_format(self) -> None:
        self._submenu("数据格式操作", [
            ("行列转换：行转列（按聚合键合并值）", self.action_row_to_column),
            ("行列转换：列转行（逐行合并文本）", self.action_column_to_row),
            ("枚举值替换（使用映射表）", self.action_enum_mapping),
            ("数值格式化（小数位数/百分比/科学计数法）", self.action_number_format),
            ("日期标准化", self.action_date_format),
            ("字符串处理（大小写/去空格/过滤特殊字符）", self.action_string_processing),
            ("设置导出格式规则", self.action_set_formatting_rule),
        ])

    def action_row_to_column(self) -> None:
        if not self._require_data():
            return
        columns = list(self.df.columns)
        print("请选择聚合键字段：")
        key = self._ask_column("请输入聚合键字段编号或名称：", columns)
        print("请选择需要合并的值字段：")
        value = self._ask_column("请输入值字段编号或名称：", columns)
        delimiter = self._ask_text("请输入分隔符（默认逗号）：", default=",")
        connector = self._ask_text("请输入连接符（用于字段名与值之间，默认冒号加空格）：", default=": ")
        prefix = self._ask_text("请输入前缀文本（可留空）：", default="")
        suffix = self._ask_text("请输入后缀文本（可留空）：", default="")
        marking = self._ask_choice("请选择文本标记方式（默认不加标记）：", MARKING_OPTIONS, default="none")
        include_key = self._ask_yes_no("是否在结果前添加聚合键及连接符？", default=False)
        result = dp.row_to_column(self.df, key, value, delimiter, connector, prefix,
                                  suffix, marking, include_key)
        self.df = result
        self._save_working()
        print(f"行转列完成，结果共 {len(result)} 行：")
        print(result.head(self.preview_rows).to_string(index=False))
        self.history.record("行转列")

    def action_column_to_row(self) -> None:
        if not self._require_data():
            return
        print("请选择需要逐行合并的字段（多个用逗号分隔）：")
        columns = self._ask_columns("请输入字段编号或名称：", list(self.df.columns))
        delimiter = self._ask_text("请输入分隔符（默认逗号）：", default=",")
        connector = self._ask_text("请输入连接符（默认冒号加空格）：", default=": ")
        prefix = self._ask_text("请输入前缀文本（可留空）：", default="")
        suffix = self._ask_text("请输入后缀文本（可留空）：", default="")
        marking = self._ask_choice("请选择文本标记方式（默认不加标记）：", MARKING_OPTIONS, default="none")
        include_names = self._ask_yes_no("是否在每个值前加上字段名及连接符？", default=False)
        output_name = self._ask_text("请输入结果列名（默认：行合并结果）：", default="行合并结果")
        result = dp.column_to_row(self.df, columns, delimiter, connector, prefix, suffix,
                                  marking, include_names, output_name)
        self.df = result
        self._save_working()
        print(f"列转行完成，已新增结果列：{output_name}")
        print(result[[output_name]].head(self.preview_rows).to_string(index=False))
        self.history.record("列转行")

    def action_enum_mapping(self) -> None:
        if not self._require_data():
            return
        path = self._ask_text("请输入映射表文件路径（首行为表头，前两列为原值与新值）：").strip('"').strip("'")
        mapping = dp.load_mapping_table(path)
        print(f"已加载映射条目 {len(mapping)} 条。")
        column = self._ask_column("请选择需要替换的字段编号或名称：", list(self.df.columns))
        self.df = dp.replace_enum_values(self.df, column, mapping)
        self._save_working()
        print("枚举值替换完成。")
        print(self.df[[column]].head(self.preview_rows).to_string(index=False))
        self.history.record("枚举值替换")

    def action_number_format(self) -> None:
        if not self._require_data():
            return
        numeric_cols = data_io.columns_by_type(self.df, "numerical")
        if not numeric_cols:
            print("当前工作表没有数值型字段。")
            return
        column = self._ask_column("请选择数值字段：", numeric_cols)
        places = self._ask_int("请输入小数位数（0-10，默认 2）：", 0, 10, default=2)
        number_format = self._ask_choice("请选择数值格式：", NUMBER_FORMAT_OPTIONS, default="decimal")
        self.df = dp.format_numbers(self.df, column, places, number_format)
        self._save_working()
        print("数值格式化完成。")
        print(self.df[[column]].head(self.preview_rows).to_string(index=False))
        self.history.record("数值格式化")

    def action_date_format(self) -> None:
        if not self._require_data():
            return
        date_cols = data_io.columns_by_type(self.df, "date")
        if not date_cols:
            date_cols = list(self.df.columns)
            print("未自动识别到日期型字段，以下为全部字段：")
        column = self._ask_column("请选择日期字段：", date_cols)
        date_format = self._ask_choice("请选择目标日期格式：", DATE_FORMAT_OPTIONS[1:])
        self.df = dp.standardize_dates(self.df, column, date_format)
        self._save_working()
        print("日期标准化完成。")
        print(self.df[[column]].head(self.preview_rows).to_string(index=False))
        self.history.record("日期标准化")

    def action_string_processing(self) -> None:
        if not self._require_data():
            return
        column = self._ask_column("请选择字符串字段：", list(self.df.columns))
        mode = self._ask_choice("请选择字符串处理模式：", STRING_MODE_OPTIONS[1:])
        self.df = dp.process_strings(self.df, column, mode)
        self._save_working()
        print("字符串处理完成。")
        print(self.df[[column]].head(self.preview_rows).to_string(index=False))
        self.history.record("字符串处理")

    def action_set_formatting_rule(self) -> None:
        places = self._ask_int("请输入导出时的小数位数（0-10，默认 2）：", 0, 10, default=2)
        number_format = self._ask_choice("请选择导出时的数值格式：", NUMBER_FORMAT_OPTIONS, default="decimal")
        date_format = self._ask_choice("请选择导出时的日期格式：", DATE_FORMAT_OPTIONS, default="none")
        string_mode = self._ask_choice("请选择导出时的字符串处理模式：", STRING_MODE_OPTIONS, default="none")
        self.formatting_rule = dp.FormattingRule(
            decimal_places=places,
            number_format=number_format,
            date_format=None if date_format == "none" else date_format,
            string_processing_mode=None if string_mode == "none" else string_mode,
        )
        print("导出格式规则已设置：")
        print(f"  小数位数：{places}，数值格式：{number_format}，"
              f"日期格式：{date_format}，字符串处理：{string_mode}")

    # ------------------------------------------------------------------
    # 数据内容清洗
    # ------------------------------------------------------------------
    def menu_clean(self) -> None:
        self._submenu("数据内容清洗", [
            ("缺失值统计（按字段/按记录）", self.action_missing_stats),
            ("缺失值处理（删除/填充）", self.action_missing_handle),
            ("异常值检测（IQR）与处理", self.action_outliers),
            ("Z-score 标准化", self.action_zscore),
        ])

    def action_missing_stats(self) -> None:
        if not self._require_data():
            return
        by_field = dp.missing_by_field(self.df)
        table = by_field.copy()
        table["missing_rate"] = table["missing_rate"].map(lambda v: f"{v:.2%}")
        table.columns = ["字段", "缺失数", "缺失率"]
        print("按字段统计：")
        print(table.to_string(index=False))
        by_record = dp.missing_by_record(self.df)
        rows_with_missing = int((by_record["missing_count"] > 0).sum())
        print(f"\n按记录统计：含缺失值的记录共 {rows_with_missing} 条（总计 {len(by_record)} 条）")
        distribution = by_record["missing_count"].value_counts().sort_index()
        for missing_num, count in distribution.items():
            print(f"  缺失 {missing_num} 个字段的记录：{count} 条")
        self.history.record("缺失值统计")

    def action_missing_handle(self) -> None:
        if not self._require_data():
            return
        action = self._ask_choice("请选择缺失值处理方式：", [
            ("delete_all", "删除含缺失值的记录（任意字段缺失）"),
            ("delete_field", "删除指定字段缺失的记录"),
            ("fill", "统计量或邻近值填充"),
            ("constant", "自定义常量填充"),
        ])
        before = len(self.df)
        if action == "delete_all":
            self.df = dp.delete_missing_values(self.df)
            print(f"已删除 {before - len(self.df)} 条记录。")
        elif action == "delete_field":
            column = self._ask_column("请选择字段：", list(self.df.columns))
            self.df = dp.delete_missing_values(self.df, column)
            print(f"已删除 {before - len(self.df)} 条记录。")
        elif action == "fill":
            column = self._ask_column("请选择需要填充的字段：", list(self.df.columns))
            method = self._ask_choice("请选择填充方法：", FILL_METHOD_OPTIONS)
            self.df = dp.handle_missing_values_fill(self.df, column, method)
            print("填充完成。")
        else:
            column = self._ask_column("请选择需要填充的字段：", list(self.df.columns))
            value = self._ask_text("请输入填充常量：")
            self.df = dp.fill_missing_constant(self.df, column, value)
            print("填充完成。")
        self._save_working()
        self.history.record("缺失值处理")

    def action_outliers(self) -> None:
        if not self._require_data():
            return
        numeric_cols = data_io.columns_by_type(self.df, "numerical")
        if not numeric_cols:
            print("当前工作表没有数值型字段。")
            return
        column = self._ask_column("请选择数值字段：", numeric_cols)
        bounds = analysis.iqr_bounds(self.df, column)
        outliers = analysis.detect_outliers_iqr(self.df, column)
        print(f"Q1={bounds['q1']:.4f}  Q3={bounds['q3']:.4f}  IQR={bounds['iqr']:.4f}")
        print(f"异常值边界：[{bounds['lower']:.4f}, {bounds['upper']:.4f}]")
        print(f"异常值数量：{len(outliers)}")
        if len(outliers) > 0:
            print(outliers.head(20).to_string(index=False))
        mode = self._ask_choice("请选择异常值处理方式：", OUTLIER_OPTIONS, default="none")
        if mode == "none":
            return
        self.df = analysis.handle_outliers(self.df, column, mode)
        self._save_working()
        print("异常值处理完成。")
        self.history.record("异常值处理")

    def action_zscore(self) -> None:
        if not self._require_data():
            return
        numeric_cols = data_io.columns_by_type(self.df, "numerical")
        if not numeric_cols:
            print("当前工作表没有数值型字段。")
            return
        column = self._ask_column("请选择数值字段：", numeric_cols)
        self.df = analysis.zscore_normalize(self.df, column)
        self._save_working()
        new_col = f"{column}_zscore"
        print(f"Z-score 标准化完成，已新增列：{new_col}")
        print(self.df[[column, new_col]].head(self.preview_rows).to_string(index=False))
        self.history.record("Z-score标准化")

    # ------------------------------------------------------------------
    # 统计分析
    # ------------------------------------------------------------------
    def menu_stats(self) -> None:
        self._submenu("统计分析", [
            ("描述性统计", self.action_descriptive),
            ("频数分布（等宽/等频分箱）", self.action_distribution),
            ("相关系数（Pearson/Spearman）", self.action_correlation),
        ])

    def action_descriptive(self) -> None:
        if not self._require_data():
            return
        column = self._ask_column("请选择字段：", list(self.df.columns))
        stats = analysis.get_descriptive_stats(self.df, column)
        if "mean" in stats:
            print(f"字段 [{column}] 描述性统计（数值型）：")
            print(f"  均值：{stats['mean']:.4f}")
            print(f"  中位数：{stats['median']:.4f}")
            print(f"  标准差：{stats['std']:.4f}")
            print(f"  极差：{stats['range']:.4f}")
            print(f"  25% 分位数（Q1）：{stats['quartiles']['25%']:.4f}")
            print(f"  75% 分位数（Q3）：{stats['quartiles']['75%']:.4f}")
        else:
            print(f"字段 [{column}] 描述性统计（分类型）：")
            print(f"  众数：{stats['mode']}")
            print(f"  唯一值数量：{stats['unique_count']}")
            table = pd.DataFrame({
                "取值": list(stats["counts"].keys()),
                "频数": list(stats["counts"].values()),
                "频率": [stats["frequencies"][k] for k in stats["counts"].keys()],
            })
            table["频率"] = table["频率"].map(lambda v: f"{v:.2%}")
            print(table.to_string(index=False))
        self.history.record("描述性统计", result=stats)

    def action_distribution(self) -> None:
        if not self._require_data():
            return
        numeric_cols = data_io.columns_by_type(self.df, "numerical")
        if not numeric_cols:
            print("当前工作表没有数值型字段。")
            return
        column = self._ask_column("请选择数值字段：", numeric_cols)
        method = self._ask_choice("请选择分箱方法：", [
            ("equal_width", "等宽分箱"),
            ("equal_frequency", "等频分箱"),
        ])
        bins = self._ask_int("请输入分箱数量（1-100，默认 10）：", 1, 100, default=10)
        table = analysis.frequency_distribution(self.df, column, method, bins)
        print(table.to_string(index=False))
        self.history.record("频数分布", result=table)

    def action_correlation(self) -> None:
        if not self._require_data():
            return
        numeric_cols = data_io.columns_by_type(self.df, "numerical")
        if len(numeric_cols) < 2:
            print("相关系数分析至少需要两个数值型字段。")
            return
        method = self._ask_choice("请选择相关系数方法：", [
            ("pearson", "Pearson"),
            ("spearman", "Spearman"),
        ])
        mode = self._ask_choice("请选择计算方式：", [
            ("pair", "两个字段之间的相关系数"),
            ("matrix", "所有数值字段的相关系数矩阵"),
        ])
        if mode == "pair":
            col1 = self._ask_column("请选择第一个字段：", numeric_cols)
            col2 = self._ask_column("请选择第二个字段：", numeric_cols)
            coef = analysis.correlation_coefficient(self.df, col1, col2, method)
            print(f"{col1} 与 {col2} 的 {method} 相关系数：{coef:.4f}")
            self.history.record("相关系数", result={
                "method": method, "field1": str(col1), "field2": str(col2),
                "coefficient": coef})
        else:
            matrix = analysis.correlation_matrix(self.df, numeric_cols, method)
            print(matrix.round(4).to_string())
            self.history.record("相关系数矩阵", result=matrix.reset_index())

    # ------------------------------------------------------------------
    # 数据拆分与导出
    # ------------------------------------------------------------------
    def menu_export(self) -> None:
        self._submenu("数据拆分与导出", [
            ("按分类字段拆分并导出多个 Excel 文件", self.action_split_export),
            ("导出当前工作数据为 Excel 文件", self.action_export_current),
        ])

    def _ask_use_formatting(self) -> bool:
        if self.formatting_rule is None:
            print("尚未设置导出格式规则（可在『数据格式操作』中设置），将按原始数据导出。")
            return False
        return self._ask_yes_no("是否应用已配置的格式化规则？", default=True)

    def action_split_export(self) -> None:
        if not self._require_data():
            return
        print("请选择拆分字段（分类字段，其取值将作为工作表名称）：")
        field = self._ask_column("请输入字段编号或名称：", list(self.df.columns))
        default_dir = os.path.join(self.output_dir, "split_export")
        out_dir = self._ask_text(f"请输入导出目录（默认 {default_dir}）：", default=default_dir)
        out_dir = out_dir.strip('"').strip("'")
        rule = self.formatting_rule if self._ask_use_formatting() else None
        paths = data_export.export_split_files(self.df, field, out_dir, rule)
        print(f"导出完成，共生成 {len(paths)} 个文件：")
        for path in paths:
            print(f"  {path}")
        self.history.record("数据拆分导出", saved_path=os.path.abspath(out_dir))

    def action_export_current(self) -> None:
        if not self._require_data():
            return
        default_path = os.path.join(self.output_dir, "export", "export_result.xlsx")
        path = self._ask_text(f"请输入导出文件路径（默认 {default_path}）：", default=default_path)
        path = path.strip('"').strip("'")
        if not path.lower().endswith(".xlsx"):
            path += ".xlsx"
        rule = self.formatting_rule if self._ask_use_formatting() else None
        sheet = self.current_sheet or "Sheet1"
        saved = data_export.export_to_excel(self.df, path, sheet, rule)
        print(f"导出完成：{saved}")
        self.history.record("导出当前数据", saved_path=saved)

    # ------------------------------------------------------------------
    # 操作历史
    # ------------------------------------------------------------------
    def menu_history(self) -> None:
        self._submenu("操作历史", [
            ("查看历史记录列表", self.action_history_list),
            ("查看历史结果详情", self.action_history_view),
            ("保存当前数据到历史", self.action_history_save),
            ("加载历史结果为当前工作数据", self.action_history_load),
        ])

    def _ask_history_index(self) -> int:
        entries = self.history.list_entries()
        if not entries:
            raise ValueError("暂无历史记录。")
        self.action_history_list()
        idx = self._ask_int("请输入历史记录编号：", 1, len(entries))
        return idx - 1

    def action_history_list(self) -> None:
        entries = self.history.list_entries()
        if not entries:
            print("暂无历史记录。")
            return
        table = pd.DataFrame([{
            "编号": idx,
            "时间": entry.timestamp,
            "操作类型": entry.operation_type,
            "保存路径": entry.saved_file_path or "-",
        } for idx, entry in enumerate(entries, 1)])
        print(table.to_string(index=False))

    def action_history_view(self) -> None:
        index = self._ask_history_index()
        result = self.history.load_result(index)
        if result is None:
            print("该记录没有保存的结果数据。")
        elif isinstance(result, pd.DataFrame):
            print(result.head(50).to_string(index=False))
        else:
            for key, value in result.items():
                print(f"  {key}: {value}")

    def action_history_save(self) -> None:
        if not self._require_data():
            return
        entry = self.history.record("保存当前数据", result=self.df)
        print(f"已保存到历史记录：{entry.saved_file_path}")

    def action_history_load(self) -> None:
        index = self._ask_history_index()
        result = self.history.load_result(index)
        if not isinstance(result, pd.DataFrame):
            print("该记录不是可加载的表格结果。")
            return
        self.df = result
        self._save_working()
        print(f"已加载历史结果为当前工作数据，共 {len(result)} 行 × {result.shape[1]} 列。")
        self.history.record("加载历史结果")
