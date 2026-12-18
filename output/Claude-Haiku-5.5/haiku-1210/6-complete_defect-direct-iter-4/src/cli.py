"""Interactive command-line interface: menus, workflows and state management."""
from __future__ import annotations

import os
from typing import Callable, Dict, List, Optional, Tuple

import pandas as pd

from analysis import (
    correlation_matrix,
    detect_outliers_iqr,
    frequency_distribution,
    get_descriptive_stats,
    iqr_bounds,
    to_numeric_series,
)
from data_loader import build_metadata, list_sheet_names
from data_processor import (
    DATE_FORMATS,
    MISSING_FILL_METHODS,
    NUMERIC_FORMAT_MODES,
    OUTLIER_ACTIONS,
    STRING_MODES,
    apply_format_rules,
    describe_rule,
    drop_missing_rows,
    format_numeric,
    handle_missing_values_fill,
    handle_outliers,
    load_mapping_file,
    missing_by_field,
    missing_by_record,
    process_strings,
    replace_enum_values,
    standardize_dates,
    zscore_normalize,
)
from exporter import check_sheet_name, export_split, make_sheet_name, split_by_column
from history import result_to_dataframe
from session import Session
from transform import (
    DELIMITER_OPTIONS,
    QUOTE_MODES,
    column_to_row,
    join_converted,
    row_to_column,
)
from ui import (
    NavigateSignal,
    ask,
    ask_column,
    ask_int,
    ask_path,
    ask_text,
    ask_yes_no,
    print_columns,
    print_df,
    print_dict,
    print_title,
    resolve_column,
)

QUOTE_CHOICES = {"1": "none", "2": "single", "3": "double"}
FORMAT_MODE_CHOICES = {"1": "fixed", "2": "percent", "3": "scientific"}


class CommandLineApp:
    """Main application controller."""

    def __init__(self) -> None:
        self.session = Session()
        self.preview_rows = 10
        self.modules: Dict[str, Tuple[str, Callable[[], None]]] = {
            "1": ("数据导入", self.menu_import),
            "2": ("数据格式操作", self.menu_format),
            "3": ("数据内容清洗", self.menu_clean),
            "4": ("统计分析", self.menu_stats),
            "5": ("数据拆分与导出", self.menu_export),
            "6": ("操作历史", self.menu_history),
        }

    # ------------------------------------------------------------------
    # Core loop and shared helpers
    # ------------------------------------------------------------------

    def run(self) -> None:
        print("欢迎使用命令行数据预处理与分析工具")
        target: Optional[str] = None
        while True:
            try:
                if target is None:
                    options = [(key, name) for key, (name, _) in self.modules.items()]
                    options.append(("0", "退出程序"))
                    choice = self.choose("主菜单", options)
                else:
                    choice, target = target, None
                if choice == "0":
                    break
                self.modules[choice][1]()
            except NavigateSignal as signal:
                if signal.target == "0":
                    break
                target = signal.target
            except EOFError:
                print("\n检测到输入结束，程序退出。")
                break
            except KeyboardInterrupt:
                print("\n已中断，程序退出。")
                break
        print("感谢使用，再见！")

    def choose(self, title: str, options: List[Tuple[str, str]]) -> str:
        self._print_status()
        print_title(title)
        for key, label in options:
            print(f"  {key}. {label}")
        print("  提示：输入 @编号 可直接切换到对应功能（如 @3），@0 退出程序")
        valid = {key for key, _ in options}
        while True:
            raw = ask("请输入选项编号: ")
            if raw in valid:
                return raw
            print("输入无效，请输入列表中显示的编号。")

    def _print_status(self) -> None:
        if not self.session.has_data:
            print("\n[当前状态] 未导入数据")
            return
        df = self.session.working
        file_name = os.path.basename(self.session.file_path or "")
        print(f"\n[当前状态] 文件: {file_name} | 工作表: {self.session.active_sheet} | "
              f"行x列: {df.shape[0]}x{df.shape[1]} | 待应用格式规则: {len(self.session.format_rules)}")

    def _require_data(self) -> bool:
        if not self.session.has_data:
            print("尚未导入数据，请先在【数据导入】中读取 Excel 文件。")
            return False
        return True

    def _guard(self, func: Callable, *args) -> None:
        try:
            func(*args)
        except EOFError:
            raise
        except Exception as exc:  # report errors without terminating the program
            print(f"操作失败：{exc}")

    def _commit(self, operation: str, summary: str, new_df: pd.DataFrame) -> None:
        self.session.working = new_df
        self.session.history.add(operation, summary, new_df)
        print(f"操作完成，当前数据 {new_df.shape[0]} 行 × {new_df.shape[1]} 列。")

    def _offer_result(self, operation: str, summary: str, result: pd.DataFrame) -> None:
        print_df(result, self.preview_rows)
        if ask_yes_no("是否用该结果替换当前工作数据?", default=False):
            self._commit(operation, summary, result)
        else:
            self.session.history.add(operation, summary, result)
            print("结果已记录到操作历史，当前数据保持不变。")

    def _pick_columns(self, df: pd.DataFrame, prompt: str, allow_empty: bool = False) -> Optional[list]:
        print_columns(df)
        while True:
            raw = ask(f"{prompt}: ")
            if raw == "":
                if allow_empty:
                    return None
                print("请至少输入一个字段。")
                continue
            names: list = []
            valid = True
            for part in raw.replace("，", ",").split(","):
                part = part.strip()
                if not part:
                    continue
                col = resolve_column(df, part)
                if col is None:
                    print(f"字段 '{part}' 不存在，请重新输入。")
                    valid = False
                    break
                if col not in names:
                    names.append(col)
            if valid and names:
                return names
            if valid:
                print("请至少输入一个字段。")

    def _ask_delimiter(self) -> str:
        options = [(key, label) for key, (label, _) in DELIMITER_OPTIONS.items()]
        key = self.choose("请选择分隔符", options)
        return DELIMITER_OPTIONS[key][1]

    def _add_rule(self, rule: dict) -> None:
        df = self.session.working
        candidate = self.session.format_rules + [rule]
        preview = apply_format_rules(df, candidate)
        print(f"规则预览（含已配置规则）: {describe_rule(rule)}")
        print_df(preview, self.preview_rows)
        if ask_yes_no("是否将该规则加入待应用列表?", default=True):
            self.session.format_rules.append(rule)
            self.session.history.add("配置格式化规则", describe_rule(rule))
            print("规则已加入待应用列表（导出时自动应用，也可在菜单 8 写入当前数据）。")

    # ------------------------------------------------------------------
    # 1. Data import
    # ------------------------------------------------------------------

    def menu_import(self) -> None:
        while True:
            choice = self.choose("数据导入", [
                ("1", "读取 Excel 文件（选择工作表）"),
                ("2", "查看数据元信息"),
                ("3", "数据预览"),
                ("4", "切换当前工作表"),
                ("5", "恢复当前工作表原始数据"),
                ("0", "返回主菜单"),
            ])
            if choice == "0":
                return
            if choice == "1":
                self._guard(self._import_file)
                continue
            if not self._require_data():
                continue
            if choice == "2":
                print_df(build_metadata(self.session.working), max_rows=500)
            elif choice == "3":
                self._guard(self._preview)
            elif choice == "4":
                self._guard(self._switch_sheet)
            elif choice == "5":
                if ask_yes_no("确认恢复当前工作表的原始数据（将丢失未应用的处理结果）?", default=False):
                    self.session.reset_active_sheet()
                    print("已恢复原始数据。")

    def _import_file(self) -> None:
        path = ask_path("请输入 Excel 文件路径（.xlsx/.xls）: ", must_exist=True,
                        extensions=(".xlsx", ".xls"))
        try:
            names = list_sheet_names(path)
        except (ValueError, RuntimeError) as exc:
            print(f"导入失败: {exc}")
            return
        if not names:
            print("该文件不包含任何工作表。")
            return
        print(f"共发现 {len(names)} 个工作表：")
        for index, name in enumerate(names, start=1):
            print(f"  {index}. {name}")
        selected = self._ask_sheets(names)
        if not selected:
            print("已取消导入。")
            return
        try:
            self.session.load_file(path, selected)
        except Exception as exc:
            print(f"读取失败: {exc}")
            return
        print(f"已导入 {len(selected)} 个工作表，当前工作表: {self.session.active_sheet}")
        print_df(build_metadata(self.session.working), max_rows=500)
        self.session.history.add("数据导入", f"文件 {os.path.basename(path)}，工作表: {', '.join(selected)}")

    def _ask_sheets(self, names: List[str]) -> Optional[List[str]]:
        while True:
            raw = ask_text("请选择工作表（编号或名称，多个用逗号分隔；输入 all 批量导入全部；直接回车返回）: ",
                           allow_empty=True)
            if raw == "":
                return None
            if raw.lower() == "all":
                return list(names)
            selected: List[str] = []
            valid = True
            for part in raw.replace("，", ",").split(","):
                part = part.strip()
                if not part:
                    continue
                name = None
                if part in names:
                    name = part
                elif part.isdigit() and 1 <= int(part) <= len(names):
                    name = names[int(part) - 1]
                if name is None:
                    print(f"工作表 '{part}' 无效，请重新输入。")
                    valid = False
                    break
                if name not in selected:
                    selected.append(name)
            if valid and selected:
                return selected

    def _preview(self) -> None:
        n = ask_int("请输入预览行数（1-100，默认 10）: ", 1, 100, default=10)
        print_df(self.session.working, max_rows=n)

    def _switch_sheet(self) -> None:
        names = self.session.sheet_names
        if len(names) <= 1:
            print("当前仅导入了一个工作表，无需切换。")
            return
        for index, name in enumerate(names, start=1):
            marker = " (当前)" if name == self.session.active_sheet else ""
            print(f"  {index}. {name}{marker}")
        index = ask_int("请输入工作表编号: ", 1, len(names))
        self.session.switch_sheet(names[index - 1])
        print(f"已切换到工作表: {self.session.active_sheet}")

    # ------------------------------------------------------------------
    # 2. Data format operations
    # ------------------------------------------------------------------

    def menu_format(self) -> None:
        while True:
            choice = self.choose("数据格式操作", [
                ("1", "行转列（按键聚合合并值）"),
                ("2", "列转行（逐行转换，支持文本标记）"),
                ("3", "枚举值替换（映射表）"),
                ("4", "数值格式化（小数位 / 百分比 / 科学计数法）"),
                ("5", "日期标准化"),
                ("6", "字符串处理（大小写 / 空格 / 特殊字符）"),
                ("7", "查看 / 管理已配置的格式化规则"),
                ("8", "将已配置的格式化规则应用到当前数据"),
                ("0", "返回主菜单"),
            ])
            if choice == "0":
                return
            if choice == "7":
                self._guard(self._manage_rules)
                continue
            if choice == "8":
                self._guard(self._apply_rules)
                continue
            if not self._require_data():
                continue
            handlers = {
                "1": self._row_to_column,
                "2": self._column_to_row,
                "3": self._enum_rule,
                "4": self._numeric_rule,
                "5": self._date_rule,
                "6": self._string_rule,
            }
            self._guard(handlers[choice], self.session.working)

    def _row_to_column(self, df: pd.DataFrame) -> None:
        key = ask_column(df, "请选择聚合键字段")
        value = ask_column(df, "请选择值字段")
        while value == key:
            print("值字段不能与聚合键字段相同。")
            value = ask_column(df, "请重新选择值字段")
        delimiter = self._ask_delimiter()
        connector = ask_text("请输入连接符（键与合并结果之间，可留空直接回车）: ", allow_empty=True)
        prefix = ask_text("请输入每个值的前缀文本（可留空）: ", allow_empty=True)
        suffix = ask_text("请输入每个值的后缀文本（可留空）: ", allow_empty=True)
        result = row_to_column(df, key, value, delimiter, connector, prefix, suffix)
        summary = f"键={key}, 值={value}, 分隔符={delimiter!r}, 连接符={connector!r}"
        self._offer_result("行转列", summary, result)

    def _column_to_row(self, df: pd.DataFrame) -> None:
        column = ask_column(df, "请选择需要转换的字段")
        quote_choice = self.choose("请选择文本标记方式", [
            ("1", "不加标记"),
            ("2", "单引号 '"),
            ("3", "双引号 \""),
        ])
        quote = QUOTE_CHOICES[quote_choice]
        delimiter = self._ask_delimiter()
        prefix = ask_text("请输入每个值的前缀文本（可留空）: ", allow_empty=True)
        suffix = ask_text("请输入每个值的后缀文本（可留空）: ", allow_empty=True)
        result = column_to_row(df, column, quote, prefix, suffix)
        joined = join_converted(result, delimiter)
        print_df(result, self.preview_rows)
        print("\n合并结果：")
        print(joined)
        if ask_yes_no("是否将合并结果保存为文本文件?", default=False):
            path = ask_path("请输入保存路径（.txt）: ", must_exist=False, extensions=(".txt",))
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(joined)
            print(f"已保存到: {path}")
        summary = f"字段={column}, 标记={QUOTE_MODES[quote]}, 分隔符={delimiter!r}"
        self.session.history.add("列转行", summary, result)

    def _enum_rule(self, df: pd.DataFrame) -> None:
        column = ask_column(df, "请选择需要替换枚举值的字段")
        path = ask_path("请输入映射表路径（.xlsx/.xls/.csv，第一列原值、第二列新值）: ",
                        must_exist=True, extensions=(".xlsx", ".xls", ".csv"))
        mapping = load_mapping_file(path)
        print(f"已读取 {len(mapping)} 条映射关系。")
        self._add_rule({"kind": "enum", "column": column, "mapping": mapping})

    def _numeric_rule(self, df: pd.DataFrame) -> None:
        column = ask_column(df, "请选择数值字段", numeric=True)
        mode_choice = self.choose("请选择数值格式类型", [
            ("1", "小数位数（保留指定位数小数）"),
            ("2", "百分比（如 0.1234 → 12.34%）"),
            ("3", "科学计数法"),
            ("0", "取消"),
        ])
        if mode_choice == "0":
            return
        mode = FORMAT_MODE_CHOICES[mode_choice]
        decimals = ask_int("请输入小数位数（0-10，默认 2）: ", 0, 10, default=2)
        self._add_rule({"kind": "numeric", "column": column, "mode": mode, "decimals": decimals})

    def _date_rule(self, df: pd.DataFrame) -> None:
        column = ask_column(df, "请选择日期字段")
        options = [(str(i), fmt) for i, fmt in enumerate(DATE_FORMATS, start=1)]
        options.append(("0", "取消"))
        choice = self.choose("请选择日期输出格式", options)
        if choice == "0":
            return
        fmt = DATE_FORMATS[int(choice) - 1]
        self._add_rule({"kind": "date", "column": column, "format": fmt})

    def _string_rule(self, df: pd.DataFrame) -> None:
        column = ask_column(df, "请选择字符串字段")
        options = [(str(i), label) for i, label in enumerate(STRING_MODES.values(), start=1)]
        options.append(("0", "取消"))
        choice = self.choose("请选择字符串处理方式", options)
        if choice == "0":
            return
        mode = list(STRING_MODES.keys())[int(choice) - 1]
        self._add_rule({"kind": "string", "column": column, "mode": mode})

    def _manage_rules(self) -> None:
        rules = self.session.format_rules
        if not rules:
            print("当前没有已配置的格式化规则。")
            return
        for index, rule in enumerate(rules, start=1):
            print(f"  {index}. {describe_rule(rule)}")
        choice = self.choose("规则管理", [
            ("1", "清空所有规则"),
            ("2", "删除指定规则"),
            ("0", "返回"),
        ])
        if choice == "1":
            if ask_yes_no("确认清空所有格式化规则?", default=False):
                self.session.format_rules = []
                print("已清空。")
        elif choice == "2":
            index = ask_int("请输入要删除的规则编号: ", 1, len(rules))
            removed = self.session.format_rules.pop(index - 1)
            print(f"已删除规则: {describe_rule(removed)}")

    def _apply_rules(self) -> None:
        rules = self.session.format_rules
        if not rules:
            print("当前没有待应用的格式化规则。")
            return
        new_df = apply_format_rules(self.session.working, rules)
        print_df(new_df, self.preview_rows)
        if ask_yes_no(f"是否将 {len(rules)} 条规则写入当前数据（写入后规则列表将清空）?", default=True):
            self._commit("应用格式化规则", f"应用 {len(rules)} 条规则", new_df)
            self.session.format_rules = []

    # ------------------------------------------------------------------
    # 3. Data content cleaning
    # ------------------------------------------------------------------

    def menu_clean(self) -> None:
        while True:
            choice = self.choose("数据内容清洗", [
                ("1", "缺失值统计（按字段 / 按记录）"),
                ("2", "删除含缺失值的记录"),
                ("3", "缺失值填充"),
                ("4", "IQR 异常值检测"),
                ("5", "异常值处理（标记 / 截断 / 中位数 / 空值）"),
                ("6", "Z-score 标准化"),
                ("0", "返回主菜单"),
            ])
            if choice == "0":
                return
            if not self._require_data():
                continue
            handlers = {
                "1": self._missing_stats,
                "2": self._drop_missing,
                "3": self._fill_missing,
                "4": self._detect_outliers,
                "5": self._handle_outliers,
                "6": self._zscore,
            }
            self._guard(handlers[choice], self.session.working)

    def _missing_stats(self, df: pd.DataFrame) -> None:
        field_table = missing_by_field(df)
        print_title("按字段统计缺失")
        print_df(field_table, max_rows=500)
        record_table = missing_by_record(df)
        print_title(f"按记录统计缺失（共 {len(record_table)} 条含缺失记录）")
        print_df(record_table, max_rows=self.preview_rows)
        self.session.history.add("缺失值统计", f"含缺失记录 {len(record_table)} 条", field_table)

    def _drop_missing(self, df: pd.DataFrame) -> None:
        mode = self.choose("删除缺失记录", [
            ("1", "任意字段存在缺失即删除"),
            ("2", "仅考虑指定字段"),
            ("0", "取消"),
        ])
        if mode == "0":
            return
        columns = None
        if mode == "2":
            columns = self._pick_columns(df, "请输入参与判断的字段编号或名称（逗号分隔）")
        new_df = drop_missing_rows(df, columns)
        removed = len(df) - len(new_df)
        print(f"将删除 {removed} 条记录，剩余 {len(new_df)} 条。")
        if removed == 0:
            return
        if ask_yes_no("确认删除?", default=False):
            self._commit("删除缺失记录", f"删除 {removed} 条记录", new_df)

    def _fill_missing(self, df: pd.DataFrame) -> None:
        column = ask_column(df, "请选择需要填充的字段")
        options = [(str(i), label) for i, label in enumerate(MISSING_FILL_METHODS.values(), start=1)]
        options.append(("0", "取消"))
        choice = self.choose("请选择填充方法", options)
        if choice == "0":
            return
        method = list(MISSING_FILL_METHODS.keys())[int(choice) - 1]
        new_df = handle_missing_values_fill(df, column, method)
        filled = int(df[column].isna().sum() - new_df[column].isna().sum())
        print(f"已填充 {filled} 个缺失值。")
        self._commit("缺失值填充", f"字段={column}, 方法={MISSING_FILL_METHODS[method]}", new_df)

    def _detect_outliers(self, df: pd.DataFrame) -> None:
        column = ask_column(df, "请选择数值字段", numeric=True)
        values = to_numeric_series(df[column]).dropna()
        if values.empty:
            print("该字段没有有效数值。")
            return
        lower, upper = iqr_bounds(values)
        outliers = detect_outliers_iqr(df, column)
        print(f"IQR 边界: 下界 {lower:.4f}，上界 {upper:.4f}")
        print(f"检测到异常值 {len(outliers)} 条。")
        print_df(outliers, self.preview_rows)
        self.session.history.add("IQR异常值检测",
                                 f"字段={column}, 异常值 {len(outliers)} 条", outliers)

    def _handle_outliers(self, df: pd.DataFrame) -> None:
        column = ask_column(df, "请选择数值字段", numeric=True)
        options = [(str(i), label) for i, label in enumerate(OUTLIER_ACTIONS.values(), start=1)]
        options.append(("0", "取消"))
        choice = self.choose("请选择异常值处理方式", options)
        if choice == "0":
            return
        action = list(OUTLIER_ACTIONS.keys())[int(choice) - 1]
        new_df = handle_outliers(df, column, action)
        self._commit("异常值处理", f"字段={column}, 方式={OUTLIER_ACTIONS[action]}", new_df)

    def _zscore(self, df: pd.DataFrame) -> None:
        column = ask_column(df, "请选择数值字段", numeric=True)
        new_df = zscore_normalize(df, column)
        new_column = f"{column}_Z分数"
        print_df(new_df[[column, new_column]], self.preview_rows)
        self._commit("Z-score标准化", f"字段={column}，新增列 {new_column}", new_df)

    # ------------------------------------------------------------------
    # 4. Statistical analysis
    # ------------------------------------------------------------------

    def menu_stats(self) -> None:
        while True:
            choice = self.choose("统计分析", [
                ("1", "描述性统计"),
                ("2", "数值字段频数分布（分箱）"),
                ("3", "字段相关系数矩阵"),
                ("0", "返回主菜单"),
            ])
            if choice == "0":
                return
            if not self._require_data():
                continue
            handlers = {
                "1": self._descriptive,
                "2": self._distribution,
                "3": self._correlation,
            }
            self._guard(handlers[choice], self.session.working)

    def _descriptive(self, df: pd.DataFrame) -> None:
        column = ask_column(df, "请选择字段")
        stats = get_descriptive_stats(df, column)
        print_title(f"字段 '{column}' 的描述性统计")
        print_dict(stats)
        self.session.history.add("描述性统计", f"字段={column}", stats)

    def _distribution(self, df: pd.DataFrame) -> None:
        column = ask_column(df, "请选择数值字段", numeric=True)
        choice = self.choose("请选择分箱方式", [
            ("1", "等宽分箱（equal-width）"),
            ("2", "等频分箱（equal-frequency）"),
            ("0", "取消"),
        ])
        if choice == "0":
            return
        method = "width" if choice == "1" else "frequency"
        bins = ask_int("请输入分箱数（2-100，默认 10）: ", 2, 100, default=10)
        table = frequency_distribution(df, column, bins, method)
        print_df(table, max_rows=500)
        self.session.history.add("频数分布", f"字段={column}, 方式={method}, 分箱数={bins}", table)

    def _correlation(self, df: pd.DataFrame) -> None:
        choice = self.choose("请选择相关系数方法", [
            ("1", "Pearson"),
            ("2", "Spearman"),
            ("0", "取消"),
        ])
        if choice == "0":
            return
        method = "pearson" if choice == "1" else "spearman"
        print("请选择参与计算的数值字段（直接回车使用全部数值字段）：")
        columns = self._pick_columns(df, "字段编号或名称（逗号分隔）", allow_empty=True)
        matrix = correlation_matrix(df, columns, method)
        print_df(matrix, max_rows=500)
        self.session.history.add("相关系数矩阵", f"方法={method}", matrix)

    # ------------------------------------------------------------------
    # 5. Data splitting and export
    # ------------------------------------------------------------------

    def menu_export(self) -> None:
        while True:
            choice = self.choose("数据拆分与导出", [
                ("1", "按分类字段拆分并导出"),
                ("0", "返回主菜单"),
            ])
            if choice == "0":
                return
            if not self._require_data():
                continue
            self._guard(self._export_split)

    def _export_split(self) -> None:
        df = self.session.working
        column = ask_column(df, "请选择拆分字段")
        rules = list(self.session.format_rules)
        apply_rules = bool(rules) and ask_yes_no("是否应用已配置的格式化规则?", default=True)
        source = apply_format_rules(df, rules) if apply_rules else df
        groups = split_by_column(source, column)
        if not groups:
            print("拆分字段没有有效值，无法导出。")
            return

        print_title("拆分预览")
        used: set = set()
        for key, part in groups.items():
            legal, reason = check_sheet_name(key)
            sheet = make_sheet_name(key, used)
            status = "合法" if legal else f"需修正（{reason}）"
            print(f"  {key} -> 行数 {len(part)} | 工作表名: {sheet} | 原名称: {status}")

        mode_choice = self.choose("请选择导出方式", [
            ("1", "单文件多工作表（每个取值一个工作表）"),
            ("2", "每组独立 Excel 文件"),
            ("0", "取消"),
        ])
        if mode_choice == "0":
            return
        if mode_choice == "1":
            output = ask_path("请输入输出文件路径（.xlsx，不存在将新建）: ",
                              must_exist=False, extensions=(".xlsx",))
            mode = "multi_sheet"
        else:
            output = ask_text("请输入输出目录路径: ")
            output = os.path.abspath(os.path.expanduser(output.strip('"')))
            mode = "separate"

        report = export_split(df, column, output, mode, rules if apply_rules else None)
        report_df = pd.DataFrame(report)
        print_title("导出完成")
        print_df(report_df, max_rows=500)
        self.session.history.add("数据拆分导出",
                                 f"字段={column}, 方式={mode}, 组数={len(report)}",
                                 report_df)

    # ------------------------------------------------------------------
    # 6. Operation history
    # ------------------------------------------------------------------

    def menu_history(self) -> None:
        while True:
            choice = self.choose("操作历史", [
                ("1", "查看历史记录列表"),
                ("2", "查看某条历史结果"),
                ("3", "保存历史记录到 JSON 文件"),
                ("4", "加载历史记录文件"),
                ("5", "将某条历史结果导出为 Excel"),
                ("6", "清空历史记录"),
                ("0", "返回主菜单"),
            ])
            if choice == "0":
                return
            self._guard(self._history_action, choice)

    def _history_action(self, choice: str) -> None:
        history = self.session.history
        if choice == "1":
            if len(history) == 0:
                print("暂无历史记录。")
                return
            rows = [{"序号": r["序号"], "时间": r["时间"], "操作": r["操作"],
                     "摘要": r["摘要"], "来源": r["来源"]} for r in history.records]
            print_df(pd.DataFrame(rows), max_rows=500)
        elif choice == "2":
            if len(history) == 0:
                print("暂无历史记录。")
                return
            index = ask_int(f"请输入历史记录序号（1-{len(history)}）: ", 1, len(history))
            self._show_record(history.get(index))
        elif choice == "3":
            if len(history) == 0:
                print("暂无历史记录可保存。")
                return
            path = ask_path("请输入保存路径（.json）: ", must_exist=False, extensions=(".json",))
            count = history.save(path)
            print(f"已保存 {count} 条历史记录到: {path}")
        elif choice == "4":
            path = ask_path("请输入历史记录文件路径（.json）: ", must_exist=True, extensions=(".json",))
            count = history.load(path)
            print(f"已加载 {count} 条历史记录。")
        elif choice == "5":
            if len(history) == 0:
                print("暂无历史记录。")
                return
            index = ask_int(f"请输入历史记录序号（1-{len(history)}）: ", 1, len(history))
            record = history.get(index)
            frame = result_to_dataframe(record.get("结果"))
            if frame is None:
                print("该记录没有可导出的结构化结果。")
                return
            path = ask_path("请输入导出路径（.xlsx）: ", must_exist=False, extensions=(".xlsx",))
            frame.to_excel(path, index=False, engine="openpyxl")
            print(f"已导出到: {path}")
        elif choice == "6":
            if ask_yes_no("确认清空所有历史记录?", default=False):
                history.clear()
                print("历史记录已清空。")

    def _show_record(self, record: dict) -> None:
        print_title(f"历史记录 #{record['序号']}")
        print(f"时间: {record['时间']} | 操作: {record['操作']} | 来源: {record['来源']}")
        print(f"摘要: {record['摘要']}")
        result = record.get("结果")
        if isinstance(result, pd.DataFrame):
            print_df(result, max_rows=50)
        elif isinstance(result, dict):
            print_dict(result)
        else:
            print("（无结构化结果）")
