"""命令行交互界面与状态管理模块：主菜单、子菜单、导航跳转、各功能流程。"""
import os
import re
from dataclasses import asdict
from datetime import datetime

import pandas as pd

import analysis
import data_io
import data_processor as dp
import exporter
from history import OperationHistory, ResultStore
from utils import (
    NAV_MAIN,
    NAV_QUIT,
    NavigationSignal,
    ask,
    ask_choice,
    ask_column,
    ask_float,
    ask_int,
    ask_multi_columns,
    ask_path,
    ask_text,
    ask_yes_no,
    print_df,
    print_section,
)

OUTPUT_DIR = os.path.join(os.getcwd(), "output")
DEFAULT_PREVIEW_ROWS = 10
MAX_PREVIEW_ROWS = 1000
MAX_EXPORT_GROUPS = 200
CSV_SEPARATORS = [(",", "逗号 ,"), (";", "分号 ;"), ("\t", "制表符")]
CSV_ENCODINGS = [
    ("utf-8-sig", "UTF-8（带 BOM，Excel 兼容）"),
    ("utf-8", "UTF-8"),
    ("gbk", "GBK"),
]
DATE_PRESETS = [
    ("%Y-%m-%d", "ISO 8601 日期（YYYY-MM-DD）"),
    ("%Y-%m-%dT%H:%M:%S", "ISO 8601 日期时间（YYYY-MM-DDTHH:MM:SS）"),
    ("%Y/%m/%d", "斜杠日期（YYYY/MM/DD）"),
    ("%Y年%m月%d日", "中文日期（YYYY年MM月DD日）"),
    ("custom", "自定义格式"),
]


class App:
    """命令行应用：维护当前数据、格式化规则、映射表与操作历史等全局状态。"""

    def __init__(self):
        self.data_file = None
        self.worksheets = {}
        self.current_sheet = None
        self.format_rule = dp.FormattingRule()
        self.mapping = None
        self.history = OperationHistory()
        self.history_path = os.path.join(OUTPUT_DIR, "operation_history.json")
        self.results = ResultStore(os.path.join(OUTPUT_DIR, "results"))
        self.modules = {
            "1": ("数据导入", self.menu_import),
            "2": ("数据格式操作", self.menu_format),
            "3": ("数据内容清洗", self.menu_clean),
            "4": ("统计分析", self.menu_analysis),
            "5": ("数据拆分与导出", self.menu_export),
            "6": ("操作历史", self.menu_history),
        }

    # ------------------------------------------------------------ 状态辅助

    @property
    def df(self):
        if self.current_sheet is None:
            return None
        return self.worksheets.get(self.current_sheet)

    def set_df(self, new_df):
        self.worksheets[self.current_sheet] = new_df

    def require_data(self):
        if self.df is None:
            print("尚未导入数据，请先在“数据导入”中导入 Excel 文件。")
            return False
        return True

    def numeric_columns(self):
        return [c for c in self.df.columns if analysis.is_numeric_column(self.df[c])]

    def log(self, operation, status, params=None):
        self.history.add(operation, status, params)

    def run_operation(self, op_type, func, params=None):
        """执行一个数据操作：捕获错误并输出中文提示，同时记录操作历史。"""
        try:
            outcome = func()
        except NavigationSignal:
            raise
        except Exception as exc:
            print(f"操作失败：{exc}")
            self.log(op_type, "失败", {**(params or {}), "错误信息": str(exc)})
            return None
        self.log(op_type, "成功", params)
        return outcome

    def base_name(self, suffix):
        stem = "data"
        if self.data_file is not None:
            stem = os.path.splitext(os.path.basename(self.data_file.file_path))[0]
        return f"{stem}_{suffix}" if suffix else stem

    def apply_result(self, result, op_name):
        """展示处理结果，询问是否替换当前工作表，否则可保存为结果文件。"""
        print(f"\n结果预览（共 {len(result)} 行，{result.shape[1]} 列）：")
        print_df(result, max_rows=20)
        if ask_yes_no("是否用该结果替换当前工作表数据？", default=True):
            self.set_df(result)
            print("当前工作表数据已更新。")
        else:
            self.offer_save(op_name, result)

    def offer_save(self, name, content):
        if not ask_yes_no("是否将该结果保存到文件？", default=False):
            return None
        try:
            if isinstance(content, pd.DataFrame):
                path = self.results.save_dataframe(name, content)
            else:
                path = self.results.save_text(name, str(content))
        except OSError as exc:
            print(f"保存失败：{exc}")
            return None
        print(f"结果已保存：{path}")
        self.log("保存分析结果", "成功", {"结果名称": name, "保存路径": path})
        return path

    def ask_apply_formatting(self):
        if ask_yes_no("导出前是否应用当前格式化规则？", default=False):
            rule = self.format_rule
            return lambda d: dp.apply_formatting(d, rule)
        return None

    def choose_date_format(self):
        fmt = ask_choice("请选择日期格式", DATE_PRESETS)
        if fmt != "custom":
            return fmt
        while True:
            pattern = ask_text("请输入自定义日期格式（例如 %d/%m/%Y）")
            try:
                datetime(2024, 1, 2, 3, 4, 5).strftime(pattern)
                return pattern
            except ValueError:
                print("日期格式无效，请重新输入。")

    @staticmethod
    def parse_sheet_selection(raw, sheet_names):
        if raw.lower() == "all":
            return list(sheet_names)
        tokens = [t for t in re.split(r"[,，\s]+", raw) if t]
        if not tokens:
            raise ValueError("请输入至少一个工作表编号。")
        selected = []
        for token in tokens:
            if not token.isdigit():
                raise ValueError(f"'{token}' 不是有效的编号。")
            index = int(token)
            if not 1 <= index <= len(sheet_names):
                raise ValueError(f"编号 {index} 超出范围（1-{len(sheet_names)}）。")
            name = sheet_names[index - 1]
            if name not in selected:
                selected.append(name)
        return selected

    def split_groups(self, field):
        try:
            groups = exporter.split_by_field(self.df, field)
        except ValueError as exc:
            print(f"拆分失败：{exc}")
            return None
        print(f"按字段 [{field}] 共拆分为 {len(groups)} 组：")
        print_df(pd.DataFrame([{"工作表名": k, "行数": len(v)} for k, v in groups.items()]), max_rows=50)
        if len(groups) > MAX_EXPORT_GROUPS:
            if not ask_yes_no(f"分组数量较多（{len(groups)} 组），是否继续导出？", default=False):
                return None
        return groups

    def export_dir(self, default):
        raw = ask_text(f"请输入输出目录（直接回车使用默认目录 {default}）", allow_empty=True)
        return raw or default

    @staticmethod
    def print_files(files):
        print("导出完成，生成文件：")
        for item in files:
            print(f"  [{item['format']}] {item['file_path']}（工作表：{item['sheet_name']}）")

    def submenu(self, title, options, back_label="返回主菜单"):
        """通用子菜单循环。options: [(编号, 名称, 处理函数), ...]"""
        while True:
            print_section(title)
            for key, label, _ in options:
                print(f"  {key}. {label}")
            print(f"  0. {back_label}")
            print("  导航：m 返回主菜单 | q 退出程序 | @编号 直接跳转模块（如 @4）")
            choice = ask("请选择功能编号")
            if choice == "0":
                return
            handler = next((h for k, _, h in options if k == choice), None)
            if handler is None:
                print("无效的功能编号，请重新选择。")
                continue
            handler()

    # ------------------------------------------------------------ 主循环

    def show_main_menu(self):
        print_section("主菜单")
        for key, (label, _) in self.modules.items():
            print(f"  {key}. {label}")
        print("  0. 退出程序")
        print("  导航：m 返回主菜单 | q 退出程序 | @编号 直接跳转模块（如 @2）")
        return ask("请选择功能编号")

    def run(self):
        print("欢迎使用命令行数据预处理与分析工具")
        pending = None
        while True:
            try:
                if pending is None:
                    choice = self.show_main_menu()
                    if choice == "0":
                        break
                else:
                    choice, pending = pending, None
                if choice not in self.modules:
                    print("无效的功能编号，请重新选择。")
                    continue
                self.modules[choice][1]()
            except NavigationSignal as nav:
                pending = None
                if nav.target == NAV_QUIT:
                    break
                if nav.target == NAV_MAIN:
                    continue
                if nav.target in self.modules:
                    pending = nav.target
                else:
                    print("无效的跳转编号。")
            except (EOFError, KeyboardInterrupt):
                print("\n程序已退出。")
                break
            except Exception as exc:
                print(f"发生未预期的错误：{exc}")
        print("感谢使用，再见！")

    # ------------------------------------------------------------ 1. 数据导入

    def menu_import(self):
        self.submenu("数据导入", [
            ("1", "导入 Excel 文件（选择工作表，支持批量导入）", self.import_file),
            ("2", "查看数据元数据（字段名、类型、缺失率）", self.show_metadata),
            ("3", "数据预览", self.preview),
            ("4", "切换当前工作表", self.switch_sheet),
        ])

    def import_file(self):
        path = ask_path("请输入 Excel 文件路径（.xlsx 或 .xls）")
        try:
            data_file = data_io.open_workbook(path)
        except data_io.DataImportError as exc:
            print(f"导入失败：{exc}")
            self.log("数据导入", "失败", {"文件路径": path, "错误信息": str(exc)})
            return
        names = [ws.name for ws in data_file.worksheets]
        print(f"文件读取成功，共 {len(names)} 个工作表：")
        print_df(pd.DataFrame([
            {"编号": i, "工作表名称": ws.name, "行数": ws.row_count, "列数": ws.column_count}
            for i, ws in enumerate(data_file.worksheets, 1)
        ]))
        while True:
            raw = ask("请输入要导入的工作表编号（多个用逗号分隔，输入 all 导入全部）")
            try:
                selected = self.parse_sheet_selection(raw, names)
                break
            except ValueError as exc:
                print(f"输入无效：{exc}")
        frames = data_io.select_worksheets(data_file, selected)
        for frame in frames.values():
            frame.columns = [str(c) for c in frame.columns]
        self.data_file = data_file
        self.worksheets = frames
        self.current_sheet = selected[0]
        self.log("数据导入", "成功", {"文件路径": path, "导入工作表": selected})
        print(f"已导入 {len(selected)} 个工作表，当前工作表：{self.current_sheet}")

    def show_metadata(self):
        if not self.require_data():
            return
        print(f"文件路径：{self.data_file.file_path}")
        print(f"文件格式：{self.data_file.file_format}  导入时间：{self.data_file.imported_at:%Y-%m-%d %H:%M:%S}")
        print(f"工作表总数：{self.data_file.worksheet_count}  当前工作表：{self.current_sheet}")
        print(f"行数：{len(self.df)}  列数：{self.df.shape[1]}")
        meta = data_io.build_field_metadata(self.df)
        table = pd.DataFrame([{
            "字段名": m["name"],
            "数据类型": m["data_type_label"],
            "缺失率": f"{m['missing_rate'] * 100:.2f}%",
        } for m in meta])
        print_df(table, max_rows=200)

    def preview(self):
        if not self.require_data():
            return
        n = ask_int("请输入预览行数", default=DEFAULT_PREVIEW_ROWS, min_value=1, max_value=MAX_PREVIEW_ROWS)
        print(f"工作表 [{self.current_sheet}] 前 {n} 行数据：")
        print_df(data_io.preview_data(self.df, n), max_rows=n)

    def switch_sheet(self):
        if not self.worksheets:
            print("尚未导入数据。")
            return
        target = ask_column(list(self.worksheets.keys()), "已导入的工作表")
        self.current_sheet = target
        print(f"当前工作表已切换为：{target}")

    # ------------------------------------------------------------ 2. 数据格式操作

    def menu_format(self):
        self.submenu("数据格式操作", [
            ("1", "行列转换（行转列 / 列转行）", self.menu_transform),
            ("2", "枚举值替换（使用映射表）", self.enum_replace),
            ("3", "数值格式化（小数位 / 百分比 / 科学计数法）", self.numeric_format),
            ("4", "日期标准化", self.date_standardize),
            ("5", "字符串处理（大小写 / 空格 / 特殊字符）", self.string_process),
            ("6", "配置格式化参数", self.configure_format_rule),
            ("7", "按当前参数批量应用格式化规则", self.apply_rule),
        ], back_label="返回主菜单")

    def menu_transform(self):
        self.submenu("行列转换", [
            ("1", "行转列（按关键字段聚合）", self.rows_to_cols_flow),
            ("2", "列转行（按分隔符逐行拆分）", self.cols_to_rows_flow),
        ], back_label="返回数据格式操作")

    def rows_to_cols_flow(self):
        if not self.require_data():
            return
        columns = list(self.df.columns)
        key = ask_column(columns, "请选择聚合关键字段")
        pool = [c for c in columns if c != key]
        if not pool:
            print("没有可选的值字段。")
            return
        values = ask_multi_columns(pool, "请选择值字段", min_count=1)
        connector = ask_text("请输入中间连接符（直接回车使用 \", \"）", allow_empty=True) or ", "
        prefix = ask_text("请输入前缀文本（可留空）", allow_empty=True)
        suffix = ask_text("请输入后缀文本（可留空）", allow_empty=True)
        params = {"聚合字段": key, "值字段": values, "连接符": connector, "前缀": prefix, "后缀": suffix}
        result = self.run_operation(
            "行转列",
            lambda: dp.rows_to_columns(self.df, key, values, connector, prefix, suffix),
            params)
        if result is not None:
            self.apply_result(result, "行转列结果")

    def cols_to_rows_flow(self):
        if not self.require_data():
            return
        column = ask_column(list(self.df.columns), "请选择包含多个值的字段")
        delimiter = ask_choice("请选择分隔符", list(dp.DELIMITER_OPTIONS.items()))
        quote_mode = ask_choice("请选择文本标记模式", list(dp.QUOTE_MODES.items()))
        prefix = ask_text("请输入前缀文本（可留空）", allow_empty=True)
        suffix = ask_text("请输入后缀文本（可留空）", allow_empty=True)
        params = {"拆分字段": column, "分隔符": delimiter, "文本标记": quote_mode,
                  "前缀": prefix, "后缀": suffix}
        result = self.run_operation(
            "列转行",
            lambda: dp.columns_to_rows(self.df, column, delimiter, prefix, suffix, quote_mode),
            params)
        if result is not None:
            self.apply_result(result, "列转行结果")

    def enum_replace(self):
        if not self.require_data():
            return
        path = ask_path("请输入映射表文件路径（CSV 或 Excel，第一列原值、第二列新值）")
        try:
            mapping = dp.load_mapping_table(path)
        except Exception as exc:
            print(f"映射表读取失败：{exc}")
            self.log("枚举值替换", "失败", {"映射表": path, "错误信息": str(exc)})
            return
        self.mapping = mapping
        print(f"映射表加载成功，共 {len(mapping)} 条映射。")
        column = ask_column(list(self.df.columns), "请选择需要替换枚举值的字段")
        outcome = self.run_operation(
            "枚举值替换",
            lambda: dp.replace_enum_values(self.df, column, mapping),
            {"字段": column, "映射表": path, "映射条数": len(mapping)})
        if outcome is None:
            return
        result, changed = outcome
        print(f"共替换 {changed} 个单元格。")
        self.apply_result(result, "枚举值替换结果")

    def numeric_format(self):
        if not self.require_data():
            return
        column = ask_column(list(self.df.columns), "请选择需要格式化的字段")
        number_format = ask_choice("请选择数值格式", list(dp.NUMBER_FORMATS.items()))
        decimals = ask_int("请输入小数位数", default=self.format_rule.decimal_places, min_value=0, max_value=10)
        result = self.run_operation(
            "数值格式化",
            lambda: dp.format_numeric(self.df, column, decimals, number_format),
            {"字段": column, "格式": number_format, "小数位": decimals})
        if result is not None:
            self.apply_result(result, "数值格式化结果")

    def date_standardize(self):
        if not self.require_data():
            return
        column = ask_column(list(self.df.columns), "请选择需要标准化的日期字段")
        date_format = self.choose_date_format()
        result = self.run_operation(
            "日期标准化",
            lambda: dp.standardize_dates(self.df, column, date_format),
            {"字段": column, "日期格式": date_format})
        if result is not None:
            self.apply_result(result, "日期标准化结果")

    def string_process(self):
        if not self.require_data():
            return
        column = ask_column(list(self.df.columns), "请选择需要处理的字段")
        mode = ask_choice("请选择字符串处理模式", list(dp.STRING_MODES.items()))
        result = self.run_operation(
            "字符串处理",
            lambda: dp.process_strings(self.df, column, mode),
            {"字段": column, "处理模式": mode})
        if result is not None:
            self.apply_result(result, "字符串处理结果")

    def configure_format_rule(self):
        rule = self.format_rule
        decimals = ask_int("请输入默认小数位数", default=rule.decimal_places, min_value=0, max_value=10)
        number_format = ask_choice("请选择数值格式", list(dp.NUMBER_FORMATS.items()))
        date_format = self.choose_date_format()
        string_mode = ask_choice("请选择字符串处理模式", list(dp.STRING_MODES.items()))
        self.format_rule = dp.FormattingRule(decimals, number_format, date_format, string_mode)
        print("格式化参数已更新。")
        self.log("配置格式化参数", "成功", asdict(self.format_rule))

    def apply_rule(self):
        if not self.require_data():
            return
        rule = self.format_rule
        result = self.run_operation(
            "应用格式化规则",
            lambda: dp.apply_formatting(self.df, rule),
            asdict(rule))
        if result is not None:
            self.apply_result(result, "格式化规则应用结果")

    # ------------------------------------------------------------ 3. 数据内容清洗

    def menu_clean(self):
        self.submenu("数据内容清洗", [
            ("1", "缺失值统计（按字段 / 按记录）", self.missing_stats),
            ("2", "缺失值处理（删除或填充）", self.missing_handle),
            ("3", "异常值检测与处理（IQR / Z-score）", self.outlier_flow),
        ])

    def missing_stats(self):
        if not self.require_data():
            return
        by_field = dp.missing_by_field(self.df)
        by_record = dp.missing_by_record(self.df)
        display = by_field.copy()
        display["缺失率"] = (display["缺失率"] * 100).round(2).astype(str) + "%"
        print("按字段统计：")
        print_df(display, max_rows=200)
        print("按记录统计：")
        print(f"  记录总数：{by_record['记录总数']}")
        print(f"  含缺失记录数：{by_record['含缺失记录数']}")
        print(f"  完整记录数：{by_record['完整记录数']}")
        print(f"  含缺失记录比例：{by_record['含缺失记录比例'] * 100:.2f}%")
        self.offer_save("缺失值统计", by_field)

    def missing_handle(self):
        if not self.require_data():
            return
        column = ask_column(list(self.df.columns), "请选择需要处理缺失值的字段")
        options = list(dp.FILL_METHODS.items()) + [
            ("constant", "使用自定义常量填充"),
            ("drop_any", "删除所有含缺失值的记录"),
        ]
        method = ask_choice(f"请选择字段 [{column}] 的缺失值处理方式", options)
        before = int(self.df[column].isna().sum())
        params = {"字段": column, "处理方式": method}
        if method == "constant":
            value = ask_text("请输入填充常量")
            func = lambda: dp.fill_missing_constant(self.df, column, value)  # noqa: E731
        elif method == "drop_any":
            func = lambda: dp.delete_missing_rows(self.df)  # noqa: E731
        else:
            func = lambda: dp.handle_missing_values_fill(self.df, column, method)  # noqa: E731
        result = self.run_operation("缺失值处理", func, params)
        if result is None:
            return
        print(f"处理完成：字段缺失数 {before} -> {int(result[column].isna().sum())}，"
              f"记录数 {len(self.df)} -> {len(result)}")
        self.apply_result(result, "缺失值处理结果")

    def outlier_flow(self):
        if not self.require_data():
            return
        numeric = self.numeric_columns()
        if not numeric:
            print("当前工作表没有可用的数值型字段。")
            return
        column = ask_column(numeric, "可选数值型字段")
        method = ask_choice("请选择异常值检测方法", list(analysis.OUTLIER_METHODS.items()))
        threshold = 3.0
        if method == "zscore":
            threshold = ask_float("请输入 Z-score 阈值", default=3.0, min_value=0.5, max_value=10.0)
        try:
            if method == "iqr":
                outliers = analysis.detect_outliers_iqr(self.df, column)
            else:
                outliers = analysis.detect_outliers_zscore(self.df, column, threshold)
        except ValueError as exc:
            print(f"异常值检测失败：{exc}")
            self.log("异常值检测", "失败", {"字段": column, "错误信息": str(exc)})
            return
        self.log("异常值检测", "成功", {"字段": column, "方法": method, "阈值": threshold,
                                       "异常值数量": len(outliers)})
        print(f"检测到异常值记录 {len(outliers)} 条（共 {len(self.df)} 条）。")
        if len(outliers):
            print_df(outliers, max_rows=20)
        if ask_yes_no("是否生成该字段的 Z-score 标准化列？", default=False):
            result = self.run_operation(
                "Z-score标准化",
                lambda: analysis.add_zscore_column(self.df, column),
                {"字段": column})
            if result is not None:
                self.apply_result(result, "Z-score标准化结果")
        if len(outliers) == 0 or not ask_yes_no("是否对异常值进行处理？", default=False):
            return
        handling = ask_choice("请选择异常值处理方式", list(analysis.OUTLIER_HANDLING.items()))
        outcome = self.run_operation(
            "异常值处理",
            lambda: analysis.handle_outliers(self.df, column, method, handling, threshold),
            {"字段": column, "检测方法": method, "处理方式": handling, "阈值": threshold})
        if outcome is None:
            return
        result, count = outcome
        print(f"已处理异常值 {count} 个。")
        self.apply_result(result, "异常值处理结果")

    # ------------------------------------------------------------ 4. 统计分析

    def menu_analysis(self):
        self.submenu("统计分析", [
            ("1", "描述性统计", self.descriptive),
            ("2", "数据分布分析（频数分布表）", self.distribution),
            ("3", "字段相关系数（Pearson / Spearman）", self.correlation),
        ])

    def descriptive(self):
        if not self.require_data():
            return
        column = ask_column(list(self.df.columns), "请选择需要统计的字段")
        stats = self.run_operation("描述性统计", lambda: analysis.get_descriptive_stats(self.df, column),
                                   {"字段": column})
        if stats is None:
            return
        if "mean" in stats:
            table = pd.DataFrame([
                ("均值", stats["mean"]),
                ("中位数", stats["median"]),
                ("标准差（样本）", stats["std"]),
                ("极差", stats["range"]),
                ("下四分位数 Q1（25%）", stats["quartiles"]["25%"]),
                ("上四分位数 Q3（75%）", stats["quartiles"]["75%"]),
            ], columns=["指标", "数值"])
            table["数值"] = table["数值"].round(4)
            print(f"字段 [{column}] 描述性统计（数值型）：")
            print_df(table)
            content = table
        else:
            print(f"字段 [{column}] 描述性统计（分类型）：")
            print(f"  唯一值数量：{stats['unique_count']}")
            print(f"  众数：{stats['mode']}")
            content = pd.DataFrame({
                "取值": list(stats["counts"].keys()),
                "频数": list(stats["counts"].values()),
                "频率(%)": [round(v * 100, 2) for v in stats["frequencies"].values()],
            })
            print_df(content, max_rows=100)
        self.offer_save(f"描述性统计_{column}", content)

    def distribution(self):
        if not self.require_data():
            return
        numeric = self.numeric_columns()
        if not numeric:
            print("当前工作表没有数值型字段。")
            return
        column = ask_column(numeric, "可选数值型字段")
        method = ask_choice("请选择分箱方式", list(analysis.DISTRIBUTION_METHODS.items()))
        bins = ask_int("请输入分箱数量", default=10, min_value=1, max_value=200)
        table = self.run_operation(
            "频数分布",
            lambda: analysis.frequency_distribution(self.df, column, method, bins),
            {"字段": column, "分箱方式": method, "分箱数": bins})
        if table is None:
            return
        print(f"字段 [{column}] 频数分布表：")
        print_df(table, max_rows=200)
        self.offer_save(f"频数分布_{column}", table)

    def correlation(self):
        if not self.require_data():
            return
        numeric = self.numeric_columns()
        if len(numeric) < 2:
            print("至少需要两个数值型字段才能计算相关系数。")
            return
        columns = ask_multi_columns(numeric, "可选数值型字段", min_count=2)
        method = ask_choice("请选择相关系数方法", list(analysis.CORRELATION_METHODS.items()))
        matrix = self.run_operation(
            "相关系数计算",
            lambda: analysis.correlation_matrix(self.df, columns, method),
            {"字段": columns, "方法": method})
        if matrix is None:
            return
        if len(columns) == 2:
            value = matrix.iloc[0, 1]
            print(f"{columns[0]} 与 {columns[1]} 的相关系数（{analysis.CORRELATION_METHODS[method]}）："
                  f"{value:.4f}" if pd.notna(value) else "相关系数无法计算（字段取值恒定）。")
        else:
            print(f"相关系数矩阵（{analysis.CORRELATION_METHODS[method]}）：")
        display = matrix.round(4).reset_index().rename(columns={"index": "字段"})
        print_df(display, max_rows=100)
        self.offer_save(f"相关系数_{method}", matrix.round(4))

    # ------------------------------------------------------------ 5. 数据拆分与导出

    def menu_export(self):
        self.submenu("数据拆分与导出", [
            ("1", "按字段拆分并导出为独立 Excel 文件", self.export_split_excel),
            ("2", "按字段拆分并批量导出为 CSV 文件", self.export_split_csv),
            ("3", "导出当前工作表为 CSV 文件", self.export_current_csv),
            ("4", "导出全部工作表为一个 Excel 工作簿", self.export_workbook),
        ])

    def export_split_excel(self):
        if not self.require_data():
            return
        field = ask_column(list(self.df.columns), "请选择拆分字段（按该字段的取值拆分）")
        groups = self.split_groups(field)
        if groups is None:
            return
        out_dir = self.export_dir(os.path.join(OUTPUT_DIR, "export"))
        apply_fn = self.ask_apply_formatting()
        base = self.base_name(f"按{field}拆分")
        files = self.run_operation(
            "拆分导出Excel",
            lambda: exporter.export_split_excel(groups, out_dir, base, apply_fn),
            {"拆分字段": field, "输出目录": out_dir, "应用格式化": apply_fn is not None,
             "文件数": len(groups)})
        if files:
            self.print_files(files)

    def export_split_csv(self):
        if not self.require_data():
            return
        field = ask_column(list(self.df.columns), "请选择拆分字段（按该字段的取值拆分）")
        groups = self.split_groups(field)
        if groups is None:
            return
        sep = ask_choice("请选择 CSV 分隔符", CSV_SEPARATORS)
        encoding = ask_choice("请选择文件编码", CSV_ENCODINGS)
        out_dir = self.export_dir(os.path.join(OUTPUT_DIR, "export"))
        apply_fn = self.ask_apply_formatting()
        base = self.base_name(f"按{field}拆分")
        files = self.run_operation(
            "拆分导出CSV",
            lambda: exporter.export_split_csv(groups, out_dir, base, sep, encoding, apply_fn),
            {"拆分字段": field, "输出目录": out_dir, "分隔符": sep, "编码": encoding,
             "应用格式化": apply_fn is not None, "文件数": len(groups)})
        if files:
            self.print_files(files)

    def export_current_csv(self):
        if not self.require_data():
            return
        default = os.path.join(OUTPUT_DIR, "export", f"{self.current_sheet}.csv")
        path = ask_text(f"请输入保存路径（直接回车使用默认路径 {default}）", allow_empty=True) or default
        if not path.lower().endswith(".csv"):
            path += ".csv"
        sep = ask_choice("请选择 CSV 分隔符", CSV_SEPARATORS)
        encoding = ask_choice("请选择文件编码", CSV_ENCODINGS)
        apply_fn = self.ask_apply_formatting()
        files = self.run_operation(
            "导出CSV",
            lambda: exporter.export_csv_file(apply_fn(self.df) if apply_fn else self.df, path, sep, encoding),
            {"工作表": self.current_sheet, "路径": path, "分隔符": sep, "编码": encoding,
             "应用格式化": apply_fn is not None})
        if files:
            self.print_files(files)

    def export_workbook(self):
        if not self.require_data():
            return
        default = os.path.join(OUTPUT_DIR, "export", "workbook.xlsx")
        path = ask_text(f"请输入保存路径（直接回车使用默认路径 {default}）", allow_empty=True) or default
        if not path.lower().endswith(".xlsx"):
            path += ".xlsx"
        apply_fn = self.ask_apply_formatting()
        sheets = dict(self.worksheets)
        files = self.run_operation(
            "导出Excel工作簿",
            lambda: exporter.export_workbook(sheets, path, apply_fn),
            {"路径": path, "工作表数": len(sheets), "应用格式化": apply_fn is not None})
        if files:
            self.print_files(files)

    # ------------------------------------------------------------ 6. 操作历史

    def menu_history(self):
        self.submenu("操作历史与分析结果", [
            ("1", "查看操作历史", self.show_history),
            ("2", "保存操作历史到文件", self.save_history),
            ("3", "加载历史记录文件", self.load_history),
            ("4", "查看已保存的分析结果列表", self.list_results),
            ("5", "加载并显示分析结果", self.show_result),
        ])

    def show_history(self):
        if not self.history.records:
            print("暂无操作记录。")
            return
        for line in self.history.format_lines():
            print(line)

    def save_history(self):
        path = ask_text(f"请输入保存路径（直接回车使用默认路径 {self.history_path}）",
                        allow_empty=True) or self.history_path
        try:
            saved = self.history.save(path)
        except OSError as exc:
            print(f"保存失败：{exc}")
            return
        print(f"操作历史已保存：{saved}")

    def load_history(self):
        path = ask_path("请输入历史记录文件路径（JSON）")
        try:
            count = self.history.load(path)
        except (ValueError, OSError) as exc:
            print(f"加载失败：{exc}")
            return
        print(f"已加载 {count} 条历史记录。")

    def list_results(self):
        paths = self.results.list_results()
        if not paths:
            print("暂无已保存的分析结果。")
            return
        for index, path in enumerate(paths, 1):
            print(f"  {index}. {path}")

    def show_result(self):
        paths = self.results.list_results()
        if not paths:
            print("暂无已保存的分析结果。")
            return
        for index, path in enumerate(paths, 1):
            print(f"  {index}. {path}")
        index = ask_int("请输入要查看的结果编号", min_value=1, max_value=len(paths))
        try:
            text = self.results.read_result(paths[index - 1])
        except (ValueError, OSError, pd.errors.ParserError) as exc:
            print(f"读取失败：{exc}")
            return
        print(text)
