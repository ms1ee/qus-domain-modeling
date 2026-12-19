"""命令行入口：交互式菜单、功能调度与状态管理。

运行方式：python src/main.py
"""
from __future__ import annotations

import os
import re
from typing import Callable, Dict, List, Optional, Tuple

import pandas as pd

import analysis
import data_import
import data_processor as dp
import exporter
import history as hist
from cli_utils import (
    ask,
    ask_choice,
    ask_column,
    ask_columns,
    ask_float,
    ask_int,
    ask_yes_no,
)

MAIN_MENU: List[Tuple[str, str]] = [
    ("1", "数据导入"),
    ("2", "数据格式操作"),
    ("3", "数据内容清洗"),
    ("4", "统计分析"),
    ("5", "数据拆分与导出"),
    ("6", "操作历史与结果管理"),
]
MAIN_KEYS = {key for key, _ in MAIN_MENU}
ALL_MAIN_KEYS = MAIN_KEYS | {"0"}

STRING_OPTIONS: List[Tuple[str, str]] = [
    ("upper", "转大写"),
    ("lower", "转小写"),
    ("title", "首字母大写"),
    ("strip", "去除首尾空格"),
    ("remove_spaces", "去除所有空格"),
    ("filter_special", "过滤特殊字符"),
]

FILL_OPTIONS: List[Tuple[str, str]] = [
    ("mean", "均值填充（数值字段）"),
    ("median", "中位数填充（数值字段）"),
    ("mode", "众数填充"),
    ("zero", "零值填充（数值字段）"),
    ("ffill", "前向填充"),
    ("bfill", "后向填充"),
    ("custom", "自定义常量"),
]

DELIMITER_OPTIONS: List[Tuple[str, str]] = [
    ("auto", "自动识别"),
    (",", "逗号"),
    (";", "分号"),
    (" ", "空格"),
    ("\t", "Tab制表符"),
]

QUOTE_OPTIONS: List[Tuple[str, str]] = [
    ("none", "不加引号"),
    ("double", "双引号"),
    ("single", "单引号"),
    ("auto", "自动（含分隔符或空白时加双引号）"),
]

SubItem = Tuple[str, str, Callable[[], None]]


class App:
    """应用状态与菜单调度。"""

    def __init__(self) -> None:
        self.data_file: Optional[data_import.DataFile] = None
        self.sheets: Dict[str, pd.DataFrame] = {}
        self.current_sheet: Optional[str] = None
        self.df: Optional[pd.DataFrame] = None
        self.history = hist.OperationHistory()
        self.formatting_rule = dp.FormattingRule()
        self.results_dir = os.path.join(os.getcwd(), "results")
        self.export_dir = os.path.join(os.getcwd(), "output")
        self.preview_rows = 10
        self.handlers: Dict[str, Callable[[], Optional[str]]] = {
            "1": self.menu_import,
            "2": self.menu_format,
            "3": self.menu_cleaning,
            "4": self.menu_stats,
            "5": self.menu_export,
            "6": self.menu_history,
        }

    # ------------------------------------------------------------------
    # 通用框架
    # ------------------------------------------------------------------
    def run(self) -> None:
        print("欢迎使用命令行数据预处理与分析工具。")
        next_key: Optional[str] = None
        while True:
            if next_key is None:
                next_key = self.main_menu()
            if next_key == "0":
                print("已退出程序，再见！")
                return
            handler = self.handlers[next_key]
            next_key = handler()

    def main_menu(self) -> str:
        print("\n==============================")
        print("   数据预处理与分析工具 - 主菜单")
        print("==============================")
        for key, label in MAIN_MENU:
            print(f"  {key}. {label}")
        print("  0. 退出程序")
        while True:
            raw = ask("请选择功能编号")
            if raw in ALL_MAIN_KEYS:
                return raw
            print("无效的编号，请输入 0-6 之间的数字。")

    def submenu(self, title: str, items: List[SubItem]) -> Optional[str]:
        """子菜单循环。返回 None 表示回到主菜单；返回 "1"~"6" 表示直接切换到对应功能。"""
        while True:
            print(f"\n----- {title} -----")
            for key, label, _ in items:
                print(f"  {key}. {label}")
            print("  0. 返回主菜单")
            print("  提示：输入 M1~M6 可直接切换到对应功能")
            raw = ask("请选择操作").strip().upper()
            if raw == "0":
                return None
            if len(raw) == 2 and raw[0] == "M" and raw[1] in MAIN_KEYS:
                return raw[1]
            if raw == "M0":
                return "0"
            matched = next((func for key, _, func in items if key == raw), None)
            if matched is None:
                print("无效的选择，请重新输入。")
                continue
            self.run_action(matched)

    def run_action(self, func: Callable[[], None]) -> None:
        try:
            func()
        except (ValueError, FileNotFoundError, KeyError, RuntimeError, OSError) as exc:
            print(f"操作失败：{exc}")
        except Exception as exc:  # noqa: BLE001
            print(f"发生未预期的错误：{exc}")

    def require_data(self) -> None:
        if self.df is None:
            raise ValueError("当前没有可用数据，请先在“数据导入”中导入数据（M1）")

    def set_working(self, df: pd.DataFrame, operation: str, detail: str = "") -> None:
        self.df = df
        if self.current_sheet is not None:
            self.sheets[self.current_sheet] = df
        self.history.add(operation, "", detail)
        print(f"操作完成：当前数据共 {len(df)} 行 × {df.shape[1]} 列。")
        print(df.head(5).to_string())

    def offer_save(self, table: pd.DataFrame, label: str) -> None:
        if ask_yes_no("是否将该结果保存到结果目录", default=False):
            path = hist.save_result(table, self.results_dir, label)
            self.history.add(f"保存结果-{label}", path, "")
            print(f"结果已保存：{path}")

    # ------------------------------------------------------------------
    # 1. 数据导入
    # ------------------------------------------------------------------
    def menu_import(self) -> Optional[str]:
        return self.submenu("数据导入", [
            ("1", "导入Excel文件（支持选择或批量导入工作表）", self.import_file),
            ("2", "查看工作表列表", self.show_sheets),
            ("3", "切换当前工作表", self.switch_sheet),
            ("4", "查看数据元数据", self.show_metadata),
            ("5", "数据预览", self.preview),
            ("6", "设置默认预览行数", self.set_preview_rows),
        ])

    def import_file(self) -> None:
        raw = ask("请输入Excel文件路径（.xlsx/.xls）")
        data_file = data_import.open_excel_file(raw)
        names = data_import.list_worksheets(data_file)
        print(f"检测到 {len(names)} 个工作表：")
        for index, name in enumerate(names, 1):
            print(f"  {index}. {name}")
        print("请输入编号（多个用逗号分隔）选择工作表，或输入 all 批量导入全部工作表。")
        while True:
            try:
                selected = self._parse_sheet_selection(ask("请选择工作表", default="all"), names)
                break
            except ValueError as exc:
                print(f"{exc}，请重新输入。")
        sheets = data_import.read_worksheets(data_file, selected)
        self.data_file = data_file
        self.sheets = sheets
        self.current_sheet = selected[0]
        self.df = sheets[selected[0]]
        self.history.add("数据导入", data_file.file_path, f"工作表：{'、'.join(selected)}")
        print(f"导入成功：{data_file.file_name}，共 {len(selected)} 个工作表。")
        print(f"当前工作表：{self.current_sheet}（{self.df.shape[0]} 行 × {self.df.shape[1]} 列）")

    @staticmethod
    def _parse_sheet_selection(raw: str, names: List[str]) -> List[str]:
        text = raw.strip()
        if text.lower() in ("all", "全部"):
            return list(names)
        chosen: List[str] = []
        for token in re.split(r"[,，\s]+", text):
            if not token:
                continue
            if token.isdigit() and 1 <= int(token) <= len(names):
                name = names[int(token) - 1]
            elif token in names:
                name = token
            else:
                raise ValueError(f"无效的工作表编号或名称：{token}")
            if name not in chosen:
                chosen.append(name)
        if not chosen:
            raise ValueError("请至少选择一个工作表")
        return chosen

    def show_sheets(self) -> None:
        if self.data_file is None:
            raise ValueError("尚未导入文件")
        names = data_import.list_worksheets(self.data_file)
        print(f"文件：{self.data_file.file_name}，共 {len(names)} 个工作表")
        for index, name in enumerate(names, 1):
            loaded = "已加载" if name in self.sheets else "未加载"
            print(f"  {index}. {name}  [{loaded}]")
        if self.sheets:
            for info in data_import.worksheet_info(self.sheets):
                print(f"  - {info['name']}：{info['rowCount']} 行 × {info['columnCount']} 列")

    def switch_sheet(self) -> None:
        if not self.sheets:
            raise ValueError("尚未导入任何工作表")
        names = list(self.sheets.keys())
        for index, name in enumerate(names, 1):
            print(f"  {index}. {name}")
        raw = ask("请选择要切换的工作表编号或名称")
        if raw.isdigit() and 1 <= int(raw) <= len(names):
            target = names[int(raw) - 1]
        elif raw in names:
            target = raw
        else:
            raise ValueError("工作表编号或名称无效")
        self.current_sheet = target
        self.df = self.sheets[target]
        print(f"已切换到工作表：{target}")

    def show_metadata(self) -> None:
        self.require_data()
        meta = data_import.build_metadata(self.df)
        display = meta.copy()
        display["缺失率"] = display["缺失率"].map(lambda v: f"{v:.2%}")
        print(f"工作表：{self.current_sheet}，{self.df.shape[0]} 行 × {self.df.shape[1]} 列")
        print(display.to_string(index=False))

    def preview(self) -> None:
        self.require_data()
        rows = ask_int("预览行数", default=self.preview_rows, min_value=1, max_value=1000)
        print(data_import.preview_data(self.df, rows).to_string())

    def set_preview_rows(self) -> None:
        self.preview_rows = ask_int("默认预览行数", default=self.preview_rows, min_value=1, max_value=1000)
        print(f"默认预览行数已设置为 {self.preview_rows}")

    # ------------------------------------------------------------------
    # 2. 数据格式操作
    # ------------------------------------------------------------------
    def menu_format(self) -> Optional[str]:
        return self.submenu("数据格式操作", [
            ("1", "行转列（聚合关键字段与值字段）", self.action_row_to_column),
            ("2", "列转行（自动识别分隔符拆分）", self.action_column_to_row),
            ("3", "枚举值替换（映射表）", self.action_enum_replace),
            ("4", "数值格式化（小数位数/百分比/科学计数法）", self.action_numeric_format),
            ("5", "日期标准化", self.action_date_standardize),
            ("6", "字符串处理", self.action_string_process),
        ])

    def action_row_to_column(self) -> None:
        self.require_data()
        key = ask_column(self.df, "请选择聚合关键字段")
        value = ask_column(self.df, "请选择值字段")
        if key == value:
            raise ValueError("聚合关键字段与值字段不能相同")
        connector = ask("连接符（用于生成列名）", default="_")
        prefix = ask("前缀文本", default="")
        suffix = ask("后缀文本", default="")
        result = dp.row_to_column(self.df, key, value, connector, prefix, suffix)
        self.set_working(result, "行转列", f"聚合键：{key}，值字段：{value}")

    def action_column_to_row(self) -> None:
        self.require_data()
        column = ask_column(self.df, "请选择要拆分的字段")
        delimiter = ask_choice("请选择分隔符", DELIMITER_OPTIONS, default="auto")
        connector = ask("中间连接符（留空则不生成合并文本列）", default="")
        prefix = ask("前缀文本", default="")
        suffix = ask("后缀文本", default="")
        quote_mode = ask_choice("请选择文本标记模式", QUOTE_OPTIONS, default="none")
        result = dp.column_to_row(
            self.df, column, delimiter=delimiter,
            connector=connector or None, prefix=prefix, suffix=suffix,
            quote_mode=quote_mode,
        )
        self.set_working(result, "列转行", f"字段：{column}，分隔符：{delimiter!r}，标记：{quote_mode}")

    def action_enum_replace(self) -> None:
        self.require_data()
        path = ask("映射文件路径（.xlsx/.xls/.csv，第一列为原值，第二列为替换值，首行为表头）")
        mapping = dp.load_mapping_table(path)
        column = ask_column(self.df, "请选择要替换的字段")
        result = dp.replace_enum_values(self.df, column, mapping)
        self.set_working(result, "枚举值替换", f"字段：{column}，映射条目数：{len(mapping)}")

    def action_numeric_format(self) -> None:
        self.require_data()
        columns = ask_columns(self.df, "请选择数值字段（可多选，逗号分隔）")
        places = ask_int("小数位数", default=2, min_value=0, max_value=15)
        percentage = ask_yes_no("是否转换为百分比格式", default=False)
        scientific = ask_yes_no("是否使用科学计数法（优先于百分比）", default=False)
        result = dp.format_numeric(self.df, columns, places, percentage, scientific)
        self.set_working(result, "数值格式化", f"字段：{'、'.join(columns)}，小数位：{places}")

    def action_date_standardize(self) -> None:
        self.require_data()
        column = ask_column(self.df, "请选择日期字段")
        choice = ask_choice("请选择日期输出格式", [
            ("ISO", "ISO 8601（YYYY-MM-DD）"),
            ("custom", "自定义格式（strftime 语法，如 %Y年%m月%d日）"),
        ], default="ISO")
        fmt = dp.ISO_DATE_FORMAT
        if choice == "custom":
            fmt = ask("请输入自定义日期格式", default="%Y-%m-%d")
        result = dp.standardize_dates(self.df, column, fmt)
        self.set_working(result, "日期标准化", f"字段：{column}，格式：{fmt}")

    def action_string_process(self) -> None:
        self.require_data()
        columns = ask_columns(self.df, "请选择字符串字段（可多选，逗号分隔）")
        mode = ask_choice("请选择字符串处理模式", STRING_OPTIONS, default="strip")
        result = dp.process_strings(self.df, columns, mode)
        self.set_working(result, "字符串处理", f"字段：{'、'.join(columns)}，模式：{mode}")

    # ------------------------------------------------------------------
    # 3. 数据内容清洗
    # ------------------------------------------------------------------
    def menu_cleaning(self) -> Optional[str]:
        return self.submenu("数据内容清洗", [
            ("1", "缺失值统计（按字段/按记录）", self.action_missing_stats),
            ("2", "删除缺失值", self.action_delete_missing),
            ("3", "填充缺失值", self.action_fill_missing),
            ("4", "IQR异常值检测", self.action_iqr_detect),
            ("5", "Z-score标准化", self.action_zscore),
            ("6", "异常值处理（标记/删除/替换）", self.action_outlier_handle),
        ])

    def action_missing_stats(self) -> None:
        self.require_data()
        by_field = dp.compute_missing_by_field(self.df)
        display = by_field.copy()
        display["缺失率"] = display["缺失率"].map(lambda v: f"{v:.2%}")
        print("按字段统计：")
        print(display.to_string(index=False))
        by_record = dp.compute_missing_by_record(self.df)
        print(f"\n按记录统计：记录总数 {by_record['记录总数']}，含缺失值记录 {by_record['含缺失记录数']}")
        print("各记录缺失字段数分布（缺失字段数：记录数）：")
        for missing_count, rows in by_record["缺失字段数分布"].items():
            print(f"  {missing_count}：{rows}")

    def action_delete_missing(self) -> None:
        self.require_data()
        columns = ask_columns(self.df, "请输入检查字段（多个用逗号分隔，直接回车表示全部字段）", allow_empty=True)
        before = len(self.df)
        result = dp.delete_missing_values(self.df, columns or None)
        print(f"已删除 {before - len(result)} 条含缺失值的记录。")
        self.set_working(result, "删除缺失值", f"字段：{'、'.join(columns) if columns else '全部'}")

    def action_fill_missing(self) -> None:
        self.require_data()
        column = ask_column(self.df, "请选择要填充的字段")
        method = ask_choice("请选择填充方式", FILL_OPTIONS, default="mode")
        if method == "custom":
            method = ask("请输入自定义填充值")
        result = dp.handle_missing_values_fill(self.df, column, method)
        self.set_working(result, "填充缺失值", f"字段：{column}，方式：{method}")

    def action_iqr_detect(self) -> None:
        self.require_data()
        column = ask_column(self.df, "请选择数值字段")
        lower, upper = analysis.get_outlier_bounds(self.df, column, "iqr")
        outliers = analysis.detect_outliers_iqr(self.df, column)
        print(f"IQR判定边界：[{lower:.4f}, {upper:.4f}]")
        print(f"异常值数量：{len(outliers)}（占比 {len(outliers) / max(len(self.df), 1):.2%}）")
        if not outliers.empty:
            print(outliers.head(20).to_string())
            if len(outliers) > 20:
                print(f"（仅显示前 20 条，共 {len(outliers)} 条）")

    def action_zscore(self) -> None:
        self.require_data()
        column = ask_column(self.df, "请选择数值字段")
        threshold = ask_float("Z-score异常阈值", default=3.0, min_value=0.1)
        z_values = analysis.zscore_normalize(self.df, column)
        outliers = analysis.detect_outliers_zscore(self.df, column, threshold)
        print(f"Z-score标准化完成，阈值 {threshold}，异常值数量：{len(outliers)}")
        print(pd.DataFrame({column: self.df[column], z_values.name: z_values}).head(20).to_string())
        if ask_yes_no("是否将Z-score结果添加为新字段到当前数据", default=True):
            result = self.df.copy()
            result[z_values.name] = z_values.values
            self.set_working(result, "Z-score标准化", f"字段：{column}，阈值：{threshold}")

    def action_outlier_handle(self) -> None:
        self.require_data()
        column = ask_column(self.df, "请选择数值字段")
        method = ask_choice("请选择异常值检测算法", [("iqr", "IQR算法"), ("zscore", "Z-score算法")], default="iqr")
        if method == "iqr":
            threshold = ask_float("IQR倍数", default=1.5, min_value=0.1)
        else:
            threshold = ask_float("Z-score阈值", default=3.0, min_value=0.1)
        handling = ask_choice("请选择处理方式", [
            ("mark", "标记异常值（新增标记字段）"),
            ("delete", "删除异常记录"),
            ("replace", "替换为边界值"),
        ], default="mark")
        result = analysis.handle_outliers(self.df, column, method, handling, threshold)
        self.set_working(result, "异常值处理", f"字段：{column}，算法：{method}，方式：{handling}")

    # ------------------------------------------------------------------
    # 4. 统计分析
    # ------------------------------------------------------------------
    def menu_stats(self) -> Optional[str]:
        return self.submenu("统计分析", [
            ("1", "描述性统计", self.action_descriptive),
            ("2", "数据分布分析（频数分布表）", self.action_frequency),
            ("3", "两字段相关系数", self.action_correlation),
            ("4", "相关系数矩阵", self.action_corr_matrix),
        ])

    def action_descriptive(self) -> None:
        self.require_data()
        column = ask_column(self.df, "请选择要统计的字段")
        stats = analysis.get_descriptive_stats(self.df, column)
        print(f"\n字段「{column}」描述性统计：")
        if "counts" in stats:
            print(f"唯一值数量：{stats['unique_count']}")
            print(f"众数：{'、'.join(stats['mode'])}")
            keys = list(stats["counts"].keys())
            table = pd.DataFrame({
                "取值": keys,
                "频数": [stats["counts"][k] for k in keys],
                "频率": [stats["frequencies"][k] for k in keys],
            })
            display = table.copy()
            display["频率"] = display["频率"].map(lambda v: f"{v:.2%}")
            print(display.to_string(index=False))
        else:
            quartiles = stats["quartiles"]
            table = pd.DataFrame([
                ("均值", stats["mean"]),
                ("中位数", stats["median"]),
                ("标准差（样本）", stats["std"]),
                ("极差", stats["range"]),
                ("25%分位数（Q1）", quartiles["25%"]),
                ("75%分位数（Q3）", quartiles["75%"]),
            ], columns=["指标", "数值"])
            display = table.copy()
            display["数值"] = display["数值"].map(lambda v: f"{v:.4f}")
            print(display.to_string(index=False))
        self.offer_save(table, f"描述统计_{column}")

    def action_frequency(self) -> None:
        self.require_data()
        column = ask_column(self.df, "请选择数值字段")
        method = ask_choice("请选择分箱方式", [("width", "等宽分箱"), ("frequency", "等频分箱")], default="width")
        bins = ask_int("分箱数量", default=10, min_value=1, max_value=1000)
        table = analysis.frequency_distribution(self.df, column, method, bins)
        display = table.copy()
        display["频率"] = display["频率"].map(lambda v: f"{v:.2%}")
        print(display.to_string(index=False))
        self.offer_save(table, f"频数分布_{column}")

    def action_correlation(self) -> None:
        self.require_data()
        col_a = ask_column(self.df, "请选择第一个数值字段")
        col_b = ask_column(self.df, "请选择第二个数值字段")
        method = ask_choice("请选择相关系数方法", [("pearson", "Pearson"), ("spearman", "Spearman")], default="pearson")
        coef = analysis.calculate_correlation(self.df, col_a, col_b, method)
        print(f"{method.capitalize()} 相关系数（{col_a} 与 {col_b}）：{coef:.6f}")

    def action_corr_matrix(self) -> None:
        self.require_data()
        columns = ask_columns(self.df, "请选择数值字段（至少两个，逗号分隔）")
        method = ask_choice("请选择相关系数方法", [("pearson", "Pearson"), ("spearman", "Spearman")], default="pearson")
        matrix = analysis.correlation_matrix(self.df, columns, method)
        print(matrix.round(4).to_string())
        self.offer_save(matrix.reset_index().rename(columns={"index": "字段"}), f"相关矩阵_{method}")

    # ------------------------------------------------------------------
    # 5. 数据拆分与导出
    # ------------------------------------------------------------------
    def menu_export(self) -> Optional[str]:
        return self.submenu("数据拆分与导出", [
            ("1", "按分类字段拆分并导出为独立Excel文件", self.action_split_excel),
            ("2", "批量导出CSV", self.action_export_csv),
            ("3", "配置格式化规则", self.action_configure_rule),
            ("4", "查看当前格式化规则", self.action_show_rule),
            ("5", "导出当前数据为单个文件", self.action_export_single),
        ])

    def action_split_excel(self) -> None:
        self.require_data()
        field = ask_column(self.df, "请选择拆分的分类字段")
        output_dir = ask("输出目录", default=self.export_dir)
        apply_rule = ask_yes_no("导出时是否应用格式化规则", default=False)
        rule = self.formatting_rule if apply_rule else None
        files = exporter.export_split_excel(self.df, field, output_dir, rule)
        print(f"共导出 {len(files)} 个Excel文件：")
        for item in files:
            print(f"  {item.file_path}（工作表：{item.worksheet_name}）")
        self.history.add("拆分导出Excel", output_dir, f"字段：{field}，文件数：{len(files)}")

    def action_export_csv(self) -> None:
        self.require_data()
        field = ask_column(self.df, "请选择拆分字段（留空则整体导出为一个CSV）", allow_empty=True)
        delimiter = ask_choice("请选择CSV分隔符", [(",", "逗号"), (";", "分号"), ("\t", "Tab制表符")], default=",")
        encoding = ask_choice("请选择文件编码", [
            ("utf-8-sig", "UTF-8（带BOM，Excel兼容）"),
            ("utf-8", "UTF-8"),
            ("gbk", "GBK"),
        ], default="utf-8-sig")
        output_dir = ask("输出目录", default=self.export_dir)
        apply_rule = ask_yes_no("导出时是否应用格式化规则", default=False)
        rule = self.formatting_rule if apply_rule else None
        files = exporter.export_split_csv(self.df, field or None, output_dir, rule, delimiter, encoding)
        print(f"共导出 {len(files)} 个CSV文件：")
        for item in files:
            print(f"  {item.file_path}")
        self.history.add("批量导出CSV", output_dir, f"文件数：{len(files)}")

    def action_configure_rule(self) -> None:
        rule = self.formatting_rule
        places = ask_int("小数位数", default=rule.decimal_places, min_value=0, max_value=15)
        percentage = ask_yes_no("是否启用百分比格式", default=rule.percentage)
        scientific = ask_yes_no("是否启用科学计数法", default=rule.scientific_notation)
        date_fmt = dp.normalize_date_format(
            ask("日期格式（输入 ISO 表示 ISO 8601，或输入自定义 strftime 格式）", default=rule.date_format)
        )
        string_mode = ask_choice("字符串处理模式", [("none", "不处理")] + STRING_OPTIONS, default="none")
        mapping_path = ask("枚举映射文件路径（留空表示不使用）", default=rule.mapping_path or "")
        mapping = dp.load_mapping_table(mapping_path) if mapping_path else None
        self.formatting_rule = dp.FormattingRule(
            decimal_places=places,
            percentage=percentage,
            scientific_notation=scientific,
            date_format=date_fmt,
            string_processing_mode=None if string_mode == "none" else string_mode,
            mapping_table=mapping,
            mapping_path=mapping_path or None,
        )
        print("格式化规则已更新：")
        for line in self.formatting_rule.describe():
            print(f"  {line}")

    def action_show_rule(self) -> None:
        print("当前格式化规则：")
        for line in self.formatting_rule.describe():
            print(f"  {line}")

    def action_export_single(self) -> None:
        self.require_data()
        path = ask("输出文件路径（.xlsx 或 .csv）", default=os.path.join(self.export_dir, "导出结果.xlsx"))
        apply_rule = ask_yes_no("导出时是否应用格式化规则", default=False)
        data = self.formatting_rule.apply(self.df) if apply_rule else self.df
        saved = exporter.write_dataframe(data, path)
        self.history.add("导出当前数据", saved, f"行数：{len(data)}")
        print(f"已导出：{saved}")

    # ------------------------------------------------------------------
    # 6. 操作历史与结果管理
    # ------------------------------------------------------------------
    def menu_history(self) -> Optional[str]:
        return self.submenu("操作历史与结果管理", [
            ("1", "查看操作历史", self.action_view_history),
            ("2", "保存当前数据结果", self.action_save_current),
            ("3", "加载历史结果为当前数据", self.action_load_result),
            ("4", "查看已保存的结果文件", self.action_list_results),
            ("5", "保存操作历史到文件", self.action_save_history),
            ("6", "从文件加载操作历史", self.action_load_history),
            ("7", "设置结果保存目录", self.action_set_results_dir),
        ])

    def action_view_history(self) -> None:
        for line in self.history.format_lines():
            print(line)

    def action_save_current(self) -> None:
        self.require_data()
        label = ask("结果名称", default="当前数据")
        path = hist.save_result(self.df, self.results_dir, label)
        self.history.add("保存结果", path, label)
        print(f"结果已保存：{path}")

    def action_load_result(self) -> None:
        path = ask("请输入结果文件路径（.xlsx/.csv）")
        df = hist.load_result(path)
        self.set_working(df, "加载历史结果", path)

    def action_list_results(self) -> None:
        files = hist.list_saved_results(self.results_dir)
        print(f"结果目录：{self.results_dir}")
        if not files:
            print("暂无已保存的结果文件。")
        for index, name in enumerate(files, 1):
            print(f"  {index}. {name}")

    def action_save_history(self) -> None:
        default_path = os.path.join(self.results_dir, "operation_history.json")
        path = ask("历史记录保存路径", default=default_path)
        self.history.save(path)
        print(f"操作历史已保存：{path}")

    def action_load_history(self) -> None:
        path = ask("历史记录文件路径（.json）")
        count = self.history.load(path)
        print(f"已加载 {count} 条历史记录。")

    def action_set_results_dir(self) -> None:
        self.results_dir = ask("结果保存目录", default=self.results_dir)
        print(f"结果保存目录已设置为：{self.results_dir}")


def main() -> None:
    app = App()
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\n程序已退出。")


if __name__ == "__main__":
    main()
