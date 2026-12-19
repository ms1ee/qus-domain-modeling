"""命令行交互界面：菜单系统、输入校验与功能调度。"""
import os

import pandas as pd

from . import analysis, data_io, data_processor, exporter, transform
from .history import HistoryManager

RECOVERABLE_ERRORS = (ValueError, KeyError, FileNotFoundError, ImportError,
                      OSError, TypeError, IndexError, ZeroDivisionError)
MAIN_MENU_ITEMS = ["数据导入", "数据格式操作", "数据内容清洗",
                   "统计分析", "数据拆分与导出", "历史记录"]
NUMBER_MODE_LABELS = {"fixed": "定点小数", "percent": "百分比", "scientific": "科学计数法"}
STRING_MODE_LABELS = {"upper": "转大写", "lower": "转小写", "title": "首字母大写",
                      "strip": "去除首尾空格", "remove_spaces": "去除所有空格",
                      "filter_special": "过滤特殊字符"}


class JumpTo(Exception):
    """用户输入 #编号 时抛出，用于直接切换到其他主功能。"""

    def __init__(self, target):
        super().__init__(target)
        self.target = target


class CLI:
    def __init__(self, history_dir="history"):
        self.file_path = None
        self.sheets = {}
        self.current_sheet = None
        self.df = None
        self.preview_rows = data_io.DEFAULT_PREVIEW_ROWS
        self.format_rules = []
        self.history = HistoryManager(history_dir)
        self.sections = {
            1: self.section_import,
            2: self.section_format,
            3: self.section_clean,
            4: self.section_stats,
            5: self.section_export,
            6: self.section_history,
        }

    # ------------------------------------------------------------ 输入工具

    def _input(self, prompt):
        try:
            return input(prompt).strip()
        except EOFError:
            print()
            raise SystemExit(0)

    def read_menu_choice(self, max_no, back_label="返回上级"):
        while True:
            raw = self._input(f"请输入功能编号（0 {back_label}；输入 #编号 可直接切换功能）：")
            if raw.startswith("#"):
                body = raw[1:]
                if body.isdigit() and 1 <= int(body) <= len(MAIN_MENU_ITEMS):
                    raise JumpTo(int(body))
                print(f"切换编号无效，请输入 #1 至 #{len(MAIN_MENU_ITEMS)} 之间的功能编号。")
                continue
            if raw.isdigit() and 0 <= int(raw) <= max_no:
                return int(raw)
            print(f"输入无效，请输入 0 至 {max_no} 之间的整数。")

    def ask_text(self, prompt, allow_empty=False):
        while True:
            value = self._input(prompt)
            if value or allow_empty:
                return value
            print("输入不能为空，请重新输入。")

    def ask_int(self, prompt, default=None, min_value=None, max_value=None):
        hint = f"（默认 {default}）" if default is not None else ""
        while True:
            raw = self._input(f"{prompt}{hint}：")
            if raw == "" and default is not None:
                return default
            try:
                value = int(raw)
            except ValueError:
                print("输入无效，请输入整数。")
                continue
            if min_value is not None and value < min_value:
                print(f"输入过小，请输入不小于 {min_value} 的整数。")
                continue
            if max_value is not None and value > max_value:
                print(f"输入过大，请输入不大于 {max_value} 的整数。")
                continue
            return value

    def ask_float(self, prompt, default=None, min_value=None):
        hint = f"（默认 {default}）" if default is not None else ""
        while True:
            raw = self._input(f"{prompt}{hint}：")
            if raw == "" and default is not None:
                return default
            try:
                value = float(raw)
            except ValueError:
                print("输入无效，请输入数字。")
                continue
            if min_value is not None and value < min_value:
                print(f"输入过小，请输入不小于 {min_value} 的数字。")
                continue
            return value

    def ask_yes_no(self, prompt, default=False):
        hint = "[Y/n]" if default else "[y/N]"
        while True:
            raw = self._input(f"{prompt} {hint}：").lower()
            if raw == "":
                return default
            if raw in ("y", "yes", "是"):
                return True
            if raw in ("n", "no", "否"):
                return False
            print("请输入 y 或 n。")

    def ask_option(self, prompt, options):
        """options 为 [(键, 显示文本)]，返回所选键。"""
        print(prompt)
        for i, (_, label) in enumerate(options, 1):
            print(f"  {i}. {label}")
        index = self.ask_int("请输入选项编号", min_value=1, max_value=len(options))
        return options[index - 1][0]

    def resolve_column(self, token, columns):
        for col in columns:
            if str(col) == token:
                return col
        if token.isdigit() and 1 <= int(token) <= len(columns):
            return columns[int(token) - 1]
        return None

    def ask_column(self, prompt, multiple=False):
        df = self.require_data()
        columns = list(df.columns)
        print("当前数据字段：")
        for i, col in enumerate(columns, 1):
            print(f"  {i}. {col}")
        while True:
            hint = "，多个字段用逗号分隔" if multiple else ""
            raw = self.ask_text(f"{prompt}（输入编号或字段名{hint}）：")
            tokens = [t.strip() for t in raw.replace("，", ",").split(",") if t.strip()]
            selected = []
            valid = True
            for token in tokens:
                col = self.resolve_column(token, columns)
                if col is None:
                    print(f"字段无效：{token}，请重新输入。")
                    valid = False
                    break
                selected.append(col)
            if not valid or not selected:
                if valid:
                    print("请至少选择一个字段。")
                continue
            if not multiple and len(selected) > 1:
                print("此处只能选择一个字段，请重新输入。")
                continue
            if len(set(selected)) != len(selected):
                print("存在重复选择的字段，请重新输入。")
                continue
            return selected if multiple else selected[0]

    def ask_excel_path(self):
        while True:
            raw = self.ask_text("请输入 Excel 文件路径（.xlsx/.xls）：").strip('"')
            try:
                return data_io.validate_file_path(raw)
            except (ValueError, FileNotFoundError) as exc:
                print(f"{exc}请重新输入。")

    def ask_existing_file(self, prompt):
        while True:
            raw = self.ask_text(prompt).strip('"')
            if os.path.isfile(raw):
                return os.path.abspath(raw)
            print("文件不存在，请重新输入。")

    def ask_output_path(self, prompt, ext):
        raw = self.ask_text(prompt).strip('"')
        if not raw.lower().endswith(ext):
            raw += ext
        return os.path.abspath(raw)

    def ask_output_dir(self, prompt):
        raw = self.ask_text(prompt).strip('"')
        return os.path.abspath(raw)

    def require_data(self):
        if self.df is None:
            raise ValueError("请先在“数据导入”中导入数据。")
        return self.df

    def record_operation(self, operation, summary):
        self.history.add_entry(operation, summary)

    def maybe_apply_rules(self, df):
        if self.format_rules and self.ask_yes_no("导出前是否应用已配置的格式规则？", True):
            return data_processor.apply_format_rules(df, self.format_rules)
        return df

    # ------------------------------------------------------------ 菜单框架

    def _run(self, func):
        """执行功能函数，捕获可恢复错误并输出中文提示。"""
        try:
            func()
        except RECOVERABLE_ERRORS as exc:
            print(f"操作失败：{exc}")

    def run_section(self, title, items):
        """通用子菜单循环，items 为 [(名称, 处理函数)]。"""
        while True:
            print(f"\n========== {title} ==========")
            for i, (label, _) in enumerate(items, 1):
                print(f"  {i}. {label}")
            print("  0. 返回上级")
            choice = self.read_menu_choice(len(items))
            if choice == 0:
                return
            self._run(items[choice - 1][1])

    def print_main_menu(self):
        print("\n========== 主菜单 ==========")
        for i, label in enumerate(MAIN_MENU_ITEMS, 1):
            print(f"  {i}. {label}")
        print("  0. 退出程序")

    def run(self):
        print("欢迎使用命令行数据预处理与分析工具。输入编号选择功能，输入 #编号 可直接切换功能。")
        pending = None
        while True:
            try:
                if pending is None:
                    self.print_main_menu()
                    choice = self.read_menu_choice(len(MAIN_MENU_ITEMS), "退出程序")
                else:
                    choice, pending = pending, None
                if choice == 0:
                    print("感谢使用，再见！")
                    return
                self.sections[choice]()
            except JumpTo as jump:
                pending = jump.target

    # ------------------------------------------------------------ 1. 数据导入

    def section_import(self):
        self.run_section("数据导入", [
            ("导入 Excel 文件（选择或批量导入工作表）", self.action_import),
            ("查看数据元数据", self.action_metadata),
            ("数据预览", self.action_preview),
            ("切换当前工作表", self.action_switch_sheet),
        ])

    def action_import(self):
        path = self.ask_excel_path()
        names = data_io.list_sheet_names(path)
        if not names:
            raise ValueError("该文件中没有工作表。")
        print("该文件包含以下工作表：")
        for i, name in enumerate(names, 1):
            print(f"  {i}. {name}")
        raw = self.ask_text("请输入要导入的工作表编号（多个用逗号分隔，如 1,3；输入 all 批量导入全部）：")
        selected = data_io.parse_sheet_selection(raw, names)
        loaded = data_io.read_sheets(path, selected)
        self.file_path = path
        self.sheets = loaded
        self.current_sheet = selected[0]
        self.df = loaded[selected[0]].copy()
        self.format_rules = []
        print(f"导入成功：共 {len(selected)} 个工作表，当前工作表为“{self.current_sheet}”，"
              f"{len(self.df)} 行 × {len(self.df.columns)} 列。")
        self.record_operation("数据导入", f"文件 {os.path.basename(path)}，工作表 {', '.join(selected)}")

    def action_metadata(self):
        df = self.require_data()
        print(f"当前工作表：{self.current_sheet}，共 {len(df)} 行 × {len(df.columns)} 列")
        meta = data_io.get_metadata(df)
        view = meta.copy()
        view["缺失比例"] = view["缺失比例"].map(lambda v: f"{v:.2%}")
        print(view.to_string(index=False))

    def action_preview(self):
        df = self.require_data()
        n = self.ask_int("请输入预览行数", default=self.preview_rows, min_value=1, max_value=1000)
        self.preview_rows = n
        print(data_io.preview(df, n).to_string())

    def action_switch_sheet(self):
        if not self.sheets:
            raise ValueError("尚未导入数据。")
        names = list(self.sheets)
        for i, name in enumerate(names, 1):
            print(f"  {i}. {name}")
        index = self.ask_int("请选择工作表编号", min_value=1, max_value=len(names))
        if self.current_sheet in self.sheets and self.df is not None:
            self.sheets[self.current_sheet] = self.df
        self.current_sheet = names[index - 1]
        self.df = self.sheets[self.current_sheet]
        print(f"已切换到工作表“{self.current_sheet}”。")

    # ------------------------------------------------------------ 2. 数据格式操作

    def section_format(self):
        self.run_section("数据格式操作", [
            ("行转列（聚合关键字段，宽表或合并）", self.action_row_to_column),
            ("列转行（按分隔符拆分为多行）", self.action_column_to_row),
            ("多列转键值行（melt）", self.action_melt),
            ("枚举值替换（映射表）", self.action_add_enum_rule),
            ("数值格式化（小数位/百分比/科学计数法）", self.action_add_number_rule),
            ("日期标准化", self.action_add_date_rule),
            ("字符串处理", self.action_add_string_rule),
            ("查看已配置的格式规则", self.action_show_rules),
            ("应用格式规则到当前数据", self.action_apply_rules),
            ("清空格式规则", self.action_clear_rules),
        ])

    def action_row_to_column(self):
        df = self.require_data()
        keys = self.ask_column("请选择聚合关键字段", multiple=True)
        value = self.ask_column("请选择值字段")
        mode = self.ask_option("请选择转换模式", [
            ("wide", "宽表：同一关键字段下的值展开为多列"),
            ("join", "合并：同一关键字段下的值用连接符合并为一个单元格"),
        ])
        connector = ", "
        if mode == "join":
            raw = self.ask_text("请输入连接符（直接回车默认为 ', '）：", allow_empty=True)
            connector = raw if raw else ", "
        prefix = self._input("请输入前缀文本（可留空）：")
        suffix = self._input("请输入后缀文本（可留空）：")
        result = transform.row_to_column(df, keys, value, mode, connector, prefix, suffix)
        self.df = result
        print(f"行转列完成：{len(result)} 行 × {len(result.columns)} 列。")
        print(result.head(self.preview_rows).to_string())
        self.record_operation("行转列", f"关键字段 {keys}，值字段 {value}，模式 {mode}")

    def action_column_to_row(self):
        df = self.require_data()
        column = self.ask_column("请选择要拆分的字段")
        delimiter = self.ask_option("请选择分隔符", [
            ("auto", "自动识别（逗号/分号/空格/制表符）"),
            (",", "逗号"), (";", "分号"), (" ", "空格"), ("\t", "制表符"),
        ])
        if delimiter == "auto":
            delimiter = None
        quote = self.ask_option("请选择文本标记模式", [
            ("none", "不加引号"),
            ("double", "双引号包裹"),
            ("single", "单引号包裹"),
            ("auto", "仅当内容含特殊字符时加双引号"),
        ])
        prefix = self._input("请输入前缀文本（可留空）：")
        suffix = self._input("请输入后缀文本（可留空）：")
        result = transform.column_to_row(df, column, delimiter, quote, prefix, suffix)
        self.df = result
        print(f"列转行完成：{len(result)} 行 × {len(result.columns)} 列。")
        print(result.head(self.preview_rows).to_string())
        self.record_operation("列转行", f"字段 {column}，文本标记 {quote}")

    def action_melt(self):
        df = self.require_data()
        ids = self.ask_column("请选择保留的标识字段（可多个）", multiple=True)
        values = self.ask_column("请选择需要转为行的字段（可多个）", multiple=True)
        result = transform.melt_columns(df, ids, values)
        self.df = result
        print(f"多列转键值行完成：{len(result)} 行 × {len(result.columns)} 列。")
        print(result.head(self.preview_rows).to_string())
        self.record_operation("多列转键值行", f"标识字段 {ids}，转换字段 {values}")

    def action_add_enum_rule(self):
        self.require_data()
        column = self.ask_column("请选择要替换枚举值的字段")
        path = self.ask_existing_file("请输入映射表文件路径（xlsx/csv，第一列为原值，第二列为新值）：")
        mapping = data_processor.load_mapping_file(path)
        self.format_rules.append({"type": "enum", "column": column, "mapping": mapping})
        print(f"已添加规则：枚举替换，字段 {column}，映射 {len(mapping)} 条。")
        self.record_operation("配置格式规则", f"枚举替换 {column}")

    def action_add_number_rule(self):
        self.require_data()
        column = self.ask_column("请选择数值字段")
        mode = self.ask_option("请选择数值格式", [
            ("fixed", "定点小数"), ("percent", "百分比"), ("scientific", "科学计数法")])
        decimals = self.ask_int("请输入小数位数", default=2, min_value=0, max_value=15)
        self.format_rules.append({"type": "number", "column": column,
                                  "mode": mode, "decimals": decimals})
        print(f"已添加规则：数值格式化，字段 {column}，{NUMBER_MODE_LABELS[mode]}，{decimals} 位小数。")
        self.record_operation("配置格式规则", f"数值格式化 {column}")

    def action_add_date_rule(self):
        self.require_data()
        column = self.ask_column("请选择日期字段")
        fmt = self.ask_option("请选择日期格式", [
            ("%Y-%m-%d", "ISO 8601（YYYY-MM-DD）"),
            ("%Y/%m/%d", "YYYY/MM/DD"),
            ("%d/%m/%Y", "DD/MM/YYYY"),
            ("custom", "自定义格式"),
        ])
        if fmt == "custom":
            while True:
                fmt = self.ask_text("请输入自定义日期格式（如 %Y年%m月%d日）：")
                try:
                    data_processor.validate_date_format(fmt)
                    break
                except ValueError as exc:
                    print(f"{exc}请重新输入。")
        self.format_rules.append({"type": "date", "column": column, "format": fmt})
        print(f"已添加规则：日期标准化，字段 {column}，格式 {fmt}。")
        self.record_operation("配置格式规则", f"日期标准化 {column}")

    def action_add_string_rule(self):
        self.require_data()
        column = self.ask_column("请选择字符串字段")
        mode = self.ask_option("请选择字符串处理模式", [(k, v) for k, v in STRING_MODE_LABELS.items()])
        self.format_rules.append({"type": "string", "column": column, "mode": mode})
        print(f"已添加规则：字符串处理，字段 {column}，{STRING_MODE_LABELS[mode]}。")
        self.record_operation("配置格式规则", f"字符串处理 {column}")

    def describe_rule(self, rule):
        kind = rule["type"]
        if kind == "enum":
            return f"枚举替换 | 字段：{rule['column']} | 映射条数：{len(rule['mapping'])}"
        if kind == "number":
            return (f"数值格式化 | 字段：{rule['column']} | 模式：{NUMBER_MODE_LABELS[rule['mode']]}"
                    f" | 小数位：{rule['decimals']}")
        if kind == "date":
            return f"日期标准化 | 字段：{rule['column']} | 格式：{rule['format']}"
        return f"字符串处理 | 字段：{rule['column']} | 模式：{STRING_MODE_LABELS[rule['mode']]}"

    def action_show_rules(self):
        if not self.format_rules:
            print("当前没有已配置的格式规则。")
            return
        for i, rule in enumerate(self.format_rules, 1):
            print(f"  {i}. {self.describe_rule(rule)}")

    def action_apply_rules(self):
        df = self.require_data()
        if not self.format_rules:
            print("当前没有已配置的格式规则。")
            return
        self.df = data_processor.apply_format_rules(df, self.format_rules)
        count = len(self.format_rules)
        self.format_rules = []
        print(f"已将 {count} 条格式规则应用到当前数据（规则列表已清空，避免重复应用）。")
        self.record_operation("应用格式规则", f"应用 {count} 条规则")

    def action_clear_rules(self):
        if not self.format_rules:
            print("当前没有已配置的格式规则。")
            return
        if self.ask_yes_no("确定清空所有格式规则吗？"):
            self.format_rules = []
            print("格式规则已清空。")

    # ------------------------------------------------------------ 3. 数据内容清洗

    def section_clean(self):
        self.run_section("数据内容清洗", [
            ("缺失值统计", self.action_missing_stats),
            ("缺失值删除", self.action_drop_missing),
            ("缺失值填充", self.action_fill_missing),
            ("异常值检测", self.action_detect_outliers),
            ("异常值处理（标记/替换/删除）", self.action_handle_outliers),
            ("Z-score 标准化", self.action_zscore),
        ])

    def action_missing_stats(self):
        df = self.require_data()
        field_df, record_df = data_processor.missing_value_stats(df)
        view = field_df.copy()
        view["缺失比例"] = view["缺失比例"].map(lambda v: f"{v:.2%}")
        print("按字段统计：")
        print(view.to_string(index=False))
        rview = record_df.copy()
        rview["比例"] = rview["比例"].map(lambda v: f"{v:.2%}")
        print("按记录统计：")
        print(rview.to_string(index=False))

    def action_drop_missing(self):
        df = self.require_data()
        subset = None
        if self.ask_yes_no("是否仅针对部分字段删除缺失记录？", False):
            subset = self.ask_column("请选择字段（可多个）", multiple=True)
        before = len(df)
        self.df = data_processor.drop_missing_values(df, subset)
        print(f"删除完成：删除 {before - len(self.df)} 条记录，剩余 {len(self.df)} 条。")
        self.record_operation("删除缺失值", f"删除 {before - len(self.df)} 条记录")

    def action_fill_missing(self):
        df = self.require_data()
        column = self.ask_column("请选择要填充的字段")
        method = self.ask_option("请选择填充方法", [
            ("mean", "均值（数值型）"),
            ("median", "中位数（数值型）"),
            ("mode", "众数"),
            ("zero", "零值（数值型）"),
            ("ffill", "前向填充"),
            ("bfill", "后向填充"),
        ])
        self.df = data_processor.handle_missing_values_fill(df, column, method)
        print(f"字段 {column} 已使用 {method} 填充缺失值。")
        self.record_operation("缺失值填充", f"字段 {column}，方法 {method}")

    def _ask_outlier_method(self):
        method = self.ask_option("请选择异常值检测方法", [
            ("iqr", "IQR（四分位距，阈值 1.5 倍）"),
            ("zscore", "Z-score（自定义阈值）"),
        ])
        threshold = analysis.DEFAULT_Z_THRESHOLD
        if method == "zscore":
            threshold = self.ask_float("请输入 Z-score 阈值", default=analysis.DEFAULT_Z_THRESHOLD,
                                       min_value=0.0001)
        return method, threshold

    def action_detect_outliers(self):
        df = self.require_data()
        column = self.ask_column("请选择数值字段")
        method, threshold = self._ask_outlier_method()
        if method == "iqr":
            lower, upper = analysis.get_outlier_bounds(df, column, "iqr")
            outliers = analysis.detect_outliers_iqr(df, column)
            print(f"IQR 边界：[{lower:.4f}, {upper:.4f}]")
        else:
            lower, upper = analysis.get_outlier_bounds(df, column, "zscore", threshold)
            outliers = analysis.detect_outliers_zscore(df, column, threshold)
            print(f"Z-score 边界：[{lower:.4f}, {upper:.4f}]")
        print(f"检测到异常值记录 {len(outliers)} 条。")
        if len(outliers):
            print(outliers.head(self.preview_rows).to_string())
        self.record_operation("异常值检测", f"字段 {column}，方法 {method}，异常 {len(outliers)} 条")

    def action_handle_outliers(self):
        df = self.require_data()
        column = self.ask_column("请选择数值字段")
        method, threshold = self._ask_outlier_method()
        action = self.ask_option("请选择异常值处理方式", [
            ("mark", "标记（新增异常标记列）"),
            ("remove", "删除异常记录"),
            ("replace_bound", "替换为边界值（截断）"),
            ("replace_median", "替换为非异常值中位数"),
        ])
        self.df = data_processor.handle_outliers(df, column, method, action, threshold)
        print(f"异常值处理完成：字段 {column}，方式 {action}，当前 {len(self.df)} 行。")
        self.record_operation("异常值处理", f"字段 {column}，方法 {method}，处理 {action}")

    def action_zscore(self):
        df = self.require_data()
        column = self.ask_column("请选择数值字段")
        self.df = data_processor.add_zscore_column(df, column)
        new_col = f"{column}_zscore"
        print(f"已新增 Z-score 标准化列：{new_col}")
        print(self.df[[column, new_col]].head(self.preview_rows).to_string(index=False))
        self.record_operation("Z-score 标准化", f"字段 {column}")

    # ------------------------------------------------------------ 4. 统计分析

    def section_stats(self):
        self.run_section("统计分析", [
            ("描述性统计", self.action_descriptive),
            ("频数分布（等宽/等频分箱）", self.action_distribution),
            ("相关系数计算（Pearson/Spearman）", self.action_correlation),
        ])

    def action_descriptive(self):
        df = self.require_data()
        column = self.ask_column("请选择要统计的字段")
        stats = analysis.get_descriptive_stats(df, column)
        print(f"字段“{column}”的描述性统计：")
        if "counts" in stats:
            table = pd.DataFrame({
                "取值": list(stats["counts"].keys()),
                "频数": list(stats["counts"].values()),
            })
            table["频率"] = [f"{stats['frequencies'][k]:.2%}" for k in stats["counts"]]
            print(table.to_string(index=False))
            print(f"众数：{', '.join(map(str, stats['mode'])) if stats['mode'] else '无'}")
            print(f"唯一值个数：{stats['unique_count']}")
        else:
            for key in ("mean", "median", "std", "range"):
                value = stats[key]
                print(f"  {key}：{'无有效数据' if value is None else f'{value:.6g}'}")
            q = stats["quartiles"]
            for key in ("25%", "75%"):
                value = q[key]
                print(f"  {key} 分位数：{'无有效数据' if value is None else f'{value:.6g}'}")
        self.record_operation("描述性统计", f"字段 {column}")

    def action_distribution(self):
        df = self.require_data()
        column = self.ask_column("请选择数值字段")
        bins = self.ask_int("请输入分箱数", default=10, min_value=1, max_value=200)
        method = self.ask_option("请选择分箱方式", [
            ("equal_width", "等宽分箱"), ("equal_frequency", "等频分箱")])
        table = analysis.frequency_distribution(df, column, bins, method)
        view = table.copy()
        view["频率"] = view["频率"].map(lambda v: f"{v:.2%}")
        view["累计频率"] = view["累计频率"].map(lambda v: f"{v:.2%}")
        print(view.to_string(index=False))
        self.record_operation("频数分布", f"字段 {column}，{method}，{bins} 箱")

    def action_correlation(self):
        df = self.require_data()
        columns = None
        if not self.ask_yes_no("是否使用全部数值型字段计算？", True):
            columns = self.ask_column("请选择字段（至少两个，可多个）", multiple=True)
        method = self.ask_option("请选择相关系数方法", [
            ("pearson", "Pearson（线性相关）"), ("spearman", "Spearman（秩相关）")])
        matrix = analysis.correlation_matrix(df, columns, method)
        print(matrix.round(4).to_string())
        self.record_operation("相关系数", f"方法 {method}，字段数 {len(matrix.columns)}")

    # ------------------------------------------------------------ 5. 数据拆分与导出

    def section_export(self):
        self.run_section("数据拆分与导出", [
            ("按字段拆分预览", self.action_split_preview),
            ("导出拆分结果为 Excel", self.action_export_excel),
            ("批量导出为 CSV", self.action_export_csv),
            ("导出当前数据", self.action_export_current),
        ])

    def action_split_preview(self):
        df = self.require_data()
        field = self.ask_column("请选择拆分字段")
        groups = exporter.split_by_field(df, field)
        print(f"按字段“{field}”共拆分为 {len(groups)} 组：")
        for label, sub in groups.items():
            print(f"  {label}：{len(sub)} 行")
        self.record_operation("拆分预览", f"字段 {field}，{len(groups)} 组")

    def action_export_excel(self):
        df = self.require_data()
        field = self.ask_column("请选择拆分字段")
        mode = self.ask_option("请选择 Excel 导出方式", [
            ("single", "单个 Excel 文件，每个字段值为一个工作表"),
            ("separate", "每个字段值输出为独立的 Excel 文件"),
        ])
        export_df = self.maybe_apply_rules(df)
        groups = exporter.split_by_field(export_df, field)
        if mode == "single":
            path = self.ask_output_path("请输入输出文件路径（.xlsx）：", ".xlsx")
        else:
            path = self.ask_output_dir("请输入输出目录：")
        written = exporter.export_excel(groups, path, mode)
        print(f"导出完成，共生成 {len(written)} 个文件：")
        for p in written:
            print(f"  {p}")
        self.record_operation("导出 Excel", f"字段 {field}，方式 {mode}，{len(groups)} 组")

    def action_export_csv(self):
        df = self.require_data()
        field = self.ask_column("请选择拆分字段")
        sep = self.ask_option("请选择 CSV 分隔符", [(",", "逗号"), (";", "分号"), ("\t", "制表符")])
        encoding = self.ask_option("请选择文件编码", [
            ("utf-8-sig", "UTF-8（带 BOM，便于 Excel 打开）"),
            ("utf-8", "UTF-8"),
            ("gbk", "GBK"),
        ])
        export_df = self.maybe_apply_rules(df)
        groups = exporter.split_by_field(export_df, field)
        output_dir = self.ask_output_dir("请输入输出目录：")
        paths = exporter.export_csv_batch(groups, output_dir, encoding, sep)
        print(f"批量导出完成，共 {len(paths)} 个 CSV 文件，保存在：{output_dir}")
        self.record_operation("导出 CSV", f"字段 {field}，{len(paths)} 个文件")

    def action_export_current(self):
        df = self.require_data()
        path = self.ask_output_path("请输入输出文件路径（.xlsx 或 .csv）：", ".xlsx")
        export_df = self.maybe_apply_rules(df)
        exporter.export_dataframe(export_df, path)
        print(f"导出完成：{path}")
        self.record_operation("导出当前数据", os.path.basename(path))

    # ------------------------------------------------------------ 6. 历史记录

    def section_history(self):
        self.run_section("历史记录", [
            ("查看操作历史", self.action_view_history),
            ("保存当前数据为历史结果", self.action_save_result),
            ("查看历史结果数据", self.action_view_result),
            ("加载历史结果为当前数据", self.action_load_result),
        ])

    def action_view_history(self):
        print(self.history.format_entries())

    def action_save_result(self):
        df = self.require_data()
        summary = self.ask_text("请输入本次结果的说明：")
        entry = self.history.add_entry("保存结果", summary, df)
        print(f"已保存为历史记录 #{entry['id']}（{entry['rows']} 行 × {entry['columns']} 列）。")

    def _ask_result_entry_id(self):
        if not self.history.entries:
            raise ValueError("暂无历史记录。")
        print(self.history.format_entries())
        entry_id = self.ask_int("请输入历史记录编号")
        self.history.get_entry(entry_id)
        return entry_id

    def action_view_result(self):
        entry_id = self._ask_result_entry_id()
        df = self.history.load_result(entry_id)
        n = self.ask_int("请输入预览行数", default=self.preview_rows, min_value=1, max_value=1000)
        print(df.head(n).to_string())

    def action_load_result(self):
        entry_id = self._ask_result_entry_id()
        self.df = self.history.load_result(entry_id)
        print(f"已加载历史记录 #{entry_id} 为当前数据（{len(self.df)} 行 × {len(self.df.columns)} 列）。")
        self.record_operation("加载历史结果", f"历史记录 #{entry_id}")
