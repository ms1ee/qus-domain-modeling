"""命令行交互界面模块：主菜单、子菜单与各功能的交互流程。"""
import math
import os

import pandas as pd

import analysis
import data_io
import data_processor as dp
import exporter
from history import OperationHistory, save_result_file
from validators import (
    NavigationRequest,
    prompt_choice,
    prompt_column,
    prompt_column_list,
    prompt_existing_file,
    prompt_float,
    prompt_index_selection,
    prompt_int,
    prompt_text,
    prompt_yes_no,
)

MAIN_OPTIONS = [
    ("1", "数据导入"),
    ("2", "数据格式操作"),
    ("3", "数据内容清洗"),
    ("4", "统计分析"),
    ("5", "数据拆分与导出"),
    ("6", "操作历史"),
    ("0", "退出程序"),
]
SEPARATOR_MAP = {"comma": ",", "semicolon": ";", "tab": "\t"}


def _fmt(value):
    if value is None:
        return "无"
    if isinstance(value, float) and math.isnan(value):
        return "无"
    if isinstance(value, float):
        return f"{value:.4f}"
    return str(value)


class Session:
    """用户会话状态：已导入数据、当前工作数据、格式规则与操作历史。"""

    def __init__(self):
        self.file_path = None
        self.sheet_names = []
        self.datasets = {}
        self.active_sheet = None
        self.working = None
        self.formatting_rules = []
        self.history = OperationHistory(50)
        self.output_dir = os.path.abspath("output")
        self.preview_rows = 10

    # ------------------------------------------------------------ 基础工具
    @staticmethod
    def title(text):
        print("\n" + "=" * 60)
        print(f" {text}")
        print("=" * 60)

    def require_data(self):
        if self.working is None:
            print("提示：尚未导入数据，请先使用【数据导入】功能。")
            return False
        return True

    def submenu(self, title, items):
        while True:
            self.title(title)
            for i, (label, _) in enumerate(items, 1):
                print(f"  {i}. {label}")
            print("  0. 返回主菜单")
            print("  提示：输入 :m 返回主菜单，:1~:6 直接切换功能，:q 退出程序")
            options = [(str(i), label) for i, (label, _) in enumerate(items, 1)]
            options.append(("0", "返回主菜单"))
            choice = prompt_choice("请选择操作编号：", options, show=False)
            if choice == "0":
                return
            try:
                items[int(choice) - 1][1]()
            except (ValueError, KeyError, OSError) as exc:
                print(f"操作失败：{exc}")

    def commit(self, op_name, df):
        """将转换/清洗结果设为当前工作数据，并可选择保存。"""
        self.working = df.reset_index(drop=True)
        print(f"操作完成：当前数据 {len(self.working)} 行 × {self.working.shape[1]} 列。")
        print(self.working.head(5).to_string())
        saved = ""
        if prompt_yes_no("是否将本次结果保存到输出目录？", default=False):
            saved = save_result_file(self.working, self.output_dir, op_name, ".xlsx")
            print(f"结果已保存：{saved}")
        self.history.add(op_name, saved)

    def register_rule(self, rule, description):
        """格式规则不直接修改当前数据，预览后登记，导出时可选择应用。"""
        preview = dp.apply_formatting_rules(self.working, [rule])
        col = rule["column"]
        print("格式化预览（前 5 行）：")
        print(preview[[col]].head(5).to_string())
        print("说明：格式规则不会直接修改当前数据，可在导出时选择应用。")
        if prompt_yes_no("是否登记该格式规则？", default=True):
            self.formatting_rules.append({**rule, "description": description})
            print("已登记格式规则。")
            self.history.add(f"格式规则登记：{description}", "")

    def choose_rules(self):
        if not self.formatting_rules:
            return None
        if prompt_yes_no(f"检测到 {len(self.formatting_rules)} 条已登记的格式规则，是否应用于导出？", default=True):
            return list(self.formatting_rules)
        return None

    # ------------------------------------------------------------ 主菜单
    def show_main_menu(self):
        self.title("命令行数据预处理与分析工具 - 主菜单")
        for key, label in MAIN_OPTIONS:
            print(f"  {key}. {label}")
        print("  提示：可随时输入 :1~:6 直接切换功能，:m 返回主菜单，:q 退出")

    def run(self):
        handlers = {
            "1": self.menu_import,
            "2": self.menu_format,
            "3": self.menu_clean,
            "4": self.menu_stats,
            "5": self.menu_export,
            "6": self.menu_history,
        }
        target = "main"
        while True:
            try:
                if target == "main":
                    self.show_main_menu()
                    choice = prompt_choice("请选择功能编号：", MAIN_OPTIONS, show=False)
                    if choice == "0":
                        print("感谢使用，再见！")
                        return
                    target = choice
                else:
                    handlers[target]()
                    target = "main"
            except NavigationRequest as nav:
                if nav.target == "q":
                    print("感谢使用，再见！")
                    return
                target = nav.target if nav.target in handlers else "main"

    # ------------------------------------------------------------ 数据导入
    def menu_import(self):
        self.submenu("数据导入", [
            ("选择 Excel 文件并导入工作表（支持多选）", self.import_file),
            ("查看当前数据元数据", self.show_metadata),
            ("数据预览", self.preview),
            ("切换活动工作表", self.switch_sheet),
        ])

    def import_file(self):
        path = prompt_existing_file("请输入 Excel 文件路径（.xlsx/.xls）：")
        try:
            sheets = data_io.list_sheets(path)
        except data_io.DataIOError as exc:
            print(f"错误：{exc}")
            return
        print(f"该文件包含 {len(sheets)} 个工作表：")
        for i, name in enumerate(sheets, 1):
            print(f"  {i}. {name}")
        selection = prompt_index_selection("请选择要导入的工作表（如 1,3-4，或 all 表示全部）：", len(sheets))
        chosen = [sheets[i] for i in selection]
        try:
            datasets = data_io.read_sheets(path, chosen)
        except data_io.DataIOError as exc:
            print(f"错误：{exc}")
            return
        self.file_path = path
        self.sheet_names = sheets
        self.datasets = datasets
        self.active_sheet = chosen[0]
        self.working = datasets[chosen[0]].copy()
        self.formatting_rules = []
        print(f"已导入 {len(chosen)} 个工作表，当前活动工作表：{self.active_sheet}")
        print(f"记录数：{len(self.working)}  字段数：{self.working.shape[1]}")
        self.history.add("数据导入", path)

    def show_metadata(self):
        if not self.require_data():
            return
        rows = data_io.get_metadata(self.working)
        table = pd.DataFrame([{
            "字段": r["field"],
            "数据类型": r["type_label"],
            "缺失数": r["missing_count"],
            "缺失率": f"{r['missing_ratio']:.2%}",
            "唯一值数": r["unique_count"],
        } for r in rows])
        print(f"活动工作表：{self.active_sheet}    记录数：{len(self.working)}    字段数：{self.working.shape[1]}")
        if self.sheet_names:
            print("文件内全部工作表：" + "、".join(self.sheet_names))
        print(table.to_string(index=False))
        self.history.add("查看元数据")

    def preview(self):
        if not self.require_data():
            return
        n = prompt_int(f"请输入预览行数（默认 {self.preview_rows}，范围 1~1000）：", 1, 1000,
                       default=self.preview_rows)
        self.preview_rows = n
        print(data_io.preview_data(self.working, n).to_string())
        self.history.add("数据预览")

    def switch_sheet(self):
        if not self.datasets:
            print("提示：尚未导入数据。")
            return
        names = list(self.datasets)
        for i, name in enumerate(names, 1):
            print(f"  {i}. {name}")
        idx = prompt_int("请选择活动工作表编号：", 1, len(names))
        name = names[idx - 1]
        print("注意：切换工作表后，当前工作数据将被替换为原始数据。")
        self.active_sheet = name
        self.working = self.datasets[name].copy()
        print(f"已切换到工作表：{name}")

    # ------------------------------------------------------------ 数据格式操作
    def menu_format(self):
        self.submenu("数据格式操作", [
            ("行转列（聚合或透视）", self.row_to_column_op),
            ("列转行（逐行拆分，可选分隔符与文本标记）", self.column_to_row_op),
            ("枚举值替换（映射表）", self.mapping_op),
            ("数值格式化（小数位/百分比/科学计数法）", self.numeric_format_op),
            ("日期标准化", self.date_op),
            ("字符串处理（大小写/去空格/特殊字符过滤）", self.string_op),
            ("查看/管理已登记的格式规则", self.show_rules),
        ])

    def row_to_column_op(self):
        if not self.require_data():
            return
        df = self.working
        key = prompt_column("请选择关键字段（聚合键）的序号或名称：", df)
        value = prompt_column("请选择值字段的序号或名称：", df)
        mode = prompt_choice("请选择转换模式：", [
            ("aggregate", "按关键字段聚合为一行（值以连接符拼接）"),
            ("wide", "关键字段取值转为列（同键多值按序纵向排列）"),
        ], default="aggregate")
        raw = prompt_text("请输入连接符（回车默认 \", \"，输入 none 表示无连接符）：", allow_empty=True)
        connector = ", " if raw == "" else ("" if raw.lower() == "none" else raw)
        prefix = prompt_text("请输入前缀文本（可留空）：", allow_empty=True)
        suffix = prompt_text("请输入后缀文本（可留空）：", allow_empty=True)
        result = dp.row_to_column(df, key, value, mode, connector, prefix, suffix)
        self.commit("行转列", result)

    def column_to_row_op(self):
        if not self.require_data():
            return
        df = self.working
        col = prompt_column("请选择需要拆分的字段序号或名称：", df)
        delimiter = prompt_choice("请选择分隔符：", [
            ("auto", "自动识别（逗号/分号/空格/Tab）"),
            ("comma", "逗号 ,"),
            ("semicolon", "分号 ;"),
            ("space", "空格"),
            ("tab", "Tab 制表符"),
        ], default="auto")
        mark = prompt_choice("请选择文本标记模式：", [
            ("none", "不加标记"),
            ("double", "双引号包裹，如 \"值\""),
            ("single", "单引号包裹，如 '值'"),
            ("bracket", "方括号包裹，如 [值]"),
        ], default="none")
        result = dp.column_to_row(df, col, delimiter, mark)
        self.commit("列转行", result)

    def mapping_op(self):
        if not self.require_data():
            return
        col = prompt_column("请选择需要替换枚举值的字段：", self.working)
        path = prompt_existing_file("请输入映射表路径（CSV/Excel，第一列原值，第二列新值）：",
                                    extensions=(".csv", ".xlsx", ".xls"))
        mapping = dp.load_mapping_table(path)
        print(f"已加载 {len(mapping)} 条映射规则。")
        rule = {"type": "mapping", "column": col, "mapping": mapping}
        self.register_rule(rule, f"枚举替换 {col}（映射表：{os.path.basename(path)}）")

    def numeric_format_op(self):
        if not self.require_data():
            return
        col = prompt_column("请选择需要格式化的数值字段：", self.working, numeric=True)
        mode = prompt_choice("请选择数值格式：", [
            ("fixed", "固定小数位"),
            ("percent", "百分比（如 12.35%）"),
            ("scientific", "科学计数法（如 1.23e+04）"),
        ], default="fixed")
        places = prompt_int("请输入小数位数（0~10，默认 2）：", 0, 10, default=2)
        rule = {"type": "numeric", "column": col, "mode": mode, "decimal_places": places}
        self.register_rule(rule, f"数值格式化 {col}（{mode}, {places}位小数）")

    def date_op(self):
        if not self.require_data():
            return
        col = prompt_column("请选择需要标准化的日期字段：", self.working)
        pattern = prompt_choice("请选择日期格式：", [
            ("iso", "ISO 8601 日期 (YYYY-MM-DD)"),
            ("iso_datetime", "ISO 8601 日期时间 (YYYY-MM-DD HH:MM:SS)"),
            ("slash", "斜线格式 (YYYY/MM/DD)"),
            ("cn", "中文格式 (YYYY年MM月DD日)"),
            ("compact", "紧凑格式 (YYYYMMDD)"),
            ("custom", "自定义格式（strftime 语法）"),
        ], default="iso")
        if pattern == "custom":
            pattern = prompt_text("请输入自定义格式（如 %d/%m/%Y）：")
        rule = {"type": "date", "column": col, "pattern": pattern}
        self.register_rule(rule, f"日期标准化 {col}（{pattern}）")

    def string_op(self):
        if not self.require_data():
            return
        col = prompt_column("请选择需要处理的字符串字段：", self.working)
        mode = prompt_choice("请选择字符串处理模式（可用 + 组合多种，如 strip+upper）：", [
            ("upper", "转大写"),
            ("lower", "转小写"),
            ("title", "首字母大写"),
            ("strip", "去除首尾空格"),
            ("remove_spaces", "去除所有空白字符"),
            ("filter_special", "过滤特殊字符（保留字母、数字、汉字）"),
            ("custom", "手动输入组合模式"),
        ], default="strip")
        if mode == "custom":
            mode = prompt_text("请输入组合模式（如 strip+lower）：")
        rule = {"type": "string", "column": col, "mode": mode}
        self.register_rule(rule, f"字符串处理 {col}（{mode}）")

    def show_rules(self):
        if not self.formatting_rules:
            print("当前没有已登记的格式规则。")
            return
        for i, rule in enumerate(self.formatting_rules, 1):
            print(f"  {i}. {rule['description']}")
        idx = prompt_int("请输入要删除的规则编号（0 表示清空全部，直接回车跳过）：", 0,
                         len(self.formatting_rules), default=-1)
        if idx == 0:
            self.formatting_rules = []
            print("已清空全部格式规则。")
        elif idx > 0:
            removed = self.formatting_rules.pop(idx - 1)
            print(f"已删除规则：{removed['description']}")

    # ------------------------------------------------------------ 数据内容清洗
    def menu_clean(self):
        self.submenu("数据内容清洗", [
            ("缺失值统计（按字段与记录）", self.missing_stats_op),
            ("缺失值处理（删除或填充）", self.missing_handle_op),
            ("异常值检测（IQR 算法）", self.outlier_detect_op),
            ("异常值处理（标记/删除/截断/中位数替换）", self.outlier_handle_op),
            ("Z-score 标准化", self.zscore_op),
        ])

    def missing_stats_op(self):
        if not self.require_data():
            return
        stats = dp.missing_statistics(self.working)
        table = stats["by_field"].copy()
        table["缺失率"] = table["缺失率"].map(lambda x: f"{x:.2%}")
        print(table.to_string(index=False))
        print(f"总记录数：{stats['total_records']}")
        print(f"存在缺失值的记录数：{stats['records_with_missing']}（占比 {stats['record_missing_ratio']:.2%}）")
        self.history.add("缺失值统计")

    def missing_handle_op(self):
        if not self.require_data():
            return
        df = self.working
        action = prompt_choice("请选择处理方式：", [
            ("delete", "删除含缺失值的记录"),
            ("fill", "填充缺失值"),
        ], default="fill")
        if action == "delete":
            scope = prompt_choice("请选择删除范围：", [
                ("any", "检查全部字段，任一字段缺失即删除"),
                ("field", "仅检查指定字段"),
            ], default="any")
            cols = None
            if scope == "field":
                cols = [prompt_column("请选择字段：", df)]
            before = len(df)
            result = dp.delete_missing_rows(df, cols)
            print(f"删除记录 {before - len(result)} 条。")
            self.commit("缺失值删除", result)
        else:
            col = prompt_column("请选择需要填充的字段：", df)
            method = prompt_choice("请选择填充方式：", [
                ("mean", "均值（数值型）"),
                ("median", "中位数（数值型）"),
                ("mode", "众数"),
                ("zero", "填充为 0（数值型）"),
                ("ffill", "向前填充"),
                ("bfill", "向后填充"),
                ("const", "指定常量"),
            ], default="mode")
            if method == "const":
                value = prompt_text("请输入填充常量：")
                method = f"const:{value}"
            result = dp.handle_missing_values_fill(df, col, method)
            self.commit("缺失值填充", result)

    def outlier_detect_op(self):
        if not self.require_data():
            return
        col = prompt_column("请选择需要检测异常值的数值字段：", self.working, numeric=True)
        series = self.working[col]
        q1, q3, lower, upper = analysis.iqr_bounds(series)
        outliers = analysis.detect_outliers_iqr(self.working, col)
        self.title(f"IQR 异常值检测：{col}")
        print(f"  Q1={_fmt(q1)}  Q3={_fmt(q3)}  下界={_fmt(lower)}  上界={_fmt(upper)}")
        print(f"  异常值数量：{len(outliers)}（占比 {len(outliers) / max(len(self.working), 1):.2%}）")
        if len(outliers):
            print(outliers.head(10).to_string())
        self.history.add("异常值检测（IQR）")

    def outlier_handle_op(self):
        if not self.require_data():
            return
        df = self.working
        col = prompt_column("请选择需要处理异常值的数值字段：", df, numeric=True)
        method = prompt_choice("请选择检测方法：", [
            ("iqr", "IQR 四分位距法"),
            ("zscore", "Z-score 法"),
        ], default="iqr")
        threshold = 3.0
        if method == "zscore":
            threshold = prompt_float("请输入 Z-score 阈值（默认 3.0）：", 0.1, 10, default=3.0)
        handling = prompt_choice("请选择处理方式：", [
            ("mark", "标记异常值（新增标记列）"),
            ("remove", "删除异常值所在记录"),
            ("cap", "截断到边界值"),
            ("median", "替换为中位数"),
        ], default="mark")
        mask = dp.detect_outlier_mask(df, col, method, threshold)
        print(f"检测到异常值 {int(mask.sum())} 个。")
        result = dp.handle_outliers(df, col, method, handling, threshold)
        self.commit("异常值处理", result)

    def zscore_op(self):
        if not self.require_data():
            return
        col = prompt_column("请选择需要标准化的数值字段：", self.working, numeric=True)
        new_col = prompt_text(f"请输入新字段名（回车默认 {col}_zscore）：", allow_empty=True)
        result = dp.zscore_normalize(self.working, col, new_col or None)
        self.commit("Z-score标准化", result)

    # ------------------------------------------------------------ 统计分析
    def menu_stats(self):
        self.submenu("统计分析", [
            ("描述性统计", self.descriptive_op),
            ("频数分布（等宽/等频分箱）", self.distribution_op),
            ("相关系数分析（Pearson/Spearman）", self.correlation_op),
        ])

    def descriptive_op(self):
        if not self.require_data():
            return
        col = prompt_column("请选择要统计的字段：", self.working)
        stats = analysis.get_descriptive_stats(self.working, col)
        self.title(f"描述性统计：{col}")
        if "mean" in stats:
            print(f"  均值：{_fmt(stats['mean'])}")
            print(f"  中位数：{_fmt(stats['median'])}")
            print(f"  标准差（样本）：{_fmt(stats['std'])}")
            print(f"  极差：{_fmt(stats['range'])}")
            print(f"  下四分位数（25%）：{_fmt(stats['quartiles']['25%'])}")
            print(f"  上四分位数（75%）：{_fmt(stats['quartiles']['75%'])}")
        else:
            print(f"  唯一值数量：{stats['unique_count']}")
            print(f"  众数：{', '.join(stats['mode']) if stats['mode'] else '无'}")
            values = list(stats["counts"].keys())
            freq = pd.DataFrame({
                "值": values,
                "频数": [stats["counts"][v] for v in values],
                "频率": [f"{stats['frequencies'][v]:.2%}" for v in values],
            })
            print(freq.head(50).to_string(index=False))
            if len(values) > 50:
                print(f"（仅显示前 50 项，共 {len(values)} 项）")
        self.history.add("描述性统计")

    def distribution_op(self):
        if not self.require_data():
            return
        col = prompt_column("请选择数值字段：", self.working, numeric=True)
        method = prompt_choice("请选择分箱方法：", [
            ("equal_width", "等宽分箱"),
            ("equal_frequency", "等频分箱"),
        ], default="equal_width")
        bins = prompt_int("请输入分箱数量（默认 10，范围 1~100）：", 1, 100, default=10)
        table = analysis.frequency_distribution(self.working, col, method, bins)
        show = table.copy()
        show["frequency_rate"] = show["frequency_rate"].map(lambda x: f"{x:.2%}")
        show["cumulative_rate"] = show["cumulative_rate"].map(lambda x: f"{x:.2%}")
        self.title(f"频数分布：{col}（{method}, {bins} 箱）")
        print(show.to_string(index=False))
        saved = ""
        if prompt_yes_no("是否保存频数分布结果？", default=False):
            saved = save_result_file(table, self.output_dir, f"频数分布_{col}", ".xlsx")
            print(f"已保存：{saved}")
        self.history.add("频数分布", saved)

    def correlation_op(self):
        if not self.require_data():
            return
        numeric_cols = [c for c in self.working.columns if analysis.is_numeric_column(self.working, c)]
        if len(numeric_cols) < 2:
            print("提示：数值型字段不足两个，无法计算相关系数。")
            return
        cols = prompt_column_list("请输入两个及以上数值字段（逗号分隔，可用名称或序号）：",
                                  self.working, numeric=True, min_count=2)
        method = prompt_choice("请选择相关系数方法：", [
            ("pearson", "Pearson（线性相关）"),
            ("spearman", "Spearman（秩相关）"),
        ], default="pearson")
        matrix = analysis.correlation_matrix(self.working, cols, method)
        self.title(f"相关系数矩阵（{method}）")
        print(matrix.round(4).to_string())
        saved = ""
        if prompt_yes_no("是否保存相关系数矩阵？", default=False):
            saved = save_result_file(matrix.reset_index().rename(columns={"index": "字段"}),
                                     self.output_dir, f"相关系数_{method}", ".xlsx")
            print(f"已保存：{saved}")
        self.history.add("相关系数分析", saved)

    # ------------------------------------------------------------ 数据拆分与导出
    def menu_export(self):
        self.submenu("数据拆分与导出", [
            ("按字段拆分并导出为多个 Excel 文件", self.split_excel_op),
            ("批量导出为 CSV 文件", self.csv_export_op),
            ("设置输出目录", self.set_output_dir),
        ])

    def split_excel_op(self):
        if not self.require_data():
            return
        col = prompt_column("请选择拆分字段（分类型字段，取值将作为工作表名）：", self.working)
        unique_count = self.working[col].nunique(dropna=False)
        if unique_count > 100:
            if not prompt_yes_no(f"该字段有 {unique_count} 个不同取值，将生成大量文件，是否继续？", default=False):
                return
        rules = self.choose_rules()
        outputs = exporter.export_split_excel(self.working, col, self.output_dir, rules)
        print(f"共导出 {len(outputs)} 个 Excel 文件到：{self.output_dir}")
        for item in outputs:
            note = "（工作表名已调整为合法名称）" if item["adjusted"] else ""
            print(f"  {os.path.basename(item['file'])} -> 工作表“{item['sheet']}”，{item['rows']} 行 {note}")
        self.history.add("拆分导出Excel", self.output_dir)

    def csv_export_op(self):
        if not self.require_data():
            return
        field = None
        if prompt_yes_no("是否按字段拆分为多个 CSV 文件？", default=False):
            field = prompt_column("请选择拆分字段：", self.working)
        sep_key = prompt_choice("请选择 CSV 分隔符：", [
            ("comma", "逗号 ,"),
            ("semicolon", "分号 ;"),
            ("tab", "制表符"),
        ], default="comma")
        enc_key = prompt_choice("请选择文件编码：", [
            ("utf-8-sig", "UTF-8 带 BOM（推荐，Excel 兼容）"),
            ("utf-8", "UTF-8"),
            ("gbk", "GBK（简体中文 Windows 常用）"),
        ], default="utf-8-sig")
        rules = self.choose_rules()
        paths = exporter.export_csv_batch(self.working, self.output_dir, field, enc_key,
                                          SEPARATOR_MAP[sep_key], rules)
        print(f"共导出 {len(paths)} 个 CSV 文件：")
        for p in paths:
            print(f"  {p}")
        self.history.add("批量导出CSV", self.output_dir)

    def set_output_dir(self):
        raw = prompt_text(f"请输入输出目录（当前：{self.output_dir}）：")
        self.output_dir = os.path.abspath(raw)
        os.makedirs(self.output_dir, exist_ok=True)
        print(f"输出目录已设置为：{self.output_dir}")

    # ------------------------------------------------------------ 操作历史
    def menu_history(self):
        self.submenu("操作历史", [
            ("查看操作历史记录", self.show_history),
            ("查看历史结果（加载结果文件）", self.load_result_op),
            ("保存操作历史到 JSON 文件", self.save_history_op),
            ("从 JSON 文件加载操作历史", self.load_history_op),
            ("设置历史记录最大条数", self.set_history_limit),
        ])

    def show_history(self):
        records = self.history.records()
        if not records:
            print("暂无操作历史记录。")
            return
        table = pd.DataFrame([{
            "序号": i,
            "时间": r.timestamp,
            "操作类型": r.operation_type,
            "结果文件": r.result_path or "（无）",
        } for i, r in enumerate(records, 1)])
        print(table.to_string(index=False))

    def load_result_op(self):
        records = self.history.records()
        if not records:
            print("暂无操作历史记录。")
            return
        self.show_history()
        idx = prompt_int(f"请输入要查看的记录序号（1~{len(records)}）：", 1, len(records))
        record = records[idx - 1]
        if not record.result_path or not os.path.isfile(record.result_path):
            print("该记录没有可用的结果文件。")
            return
        df = data_io.load_dataframe(record.result_path)
        print(f"结果文件：{record.result_path}（{len(df)} 行 × {df.shape[1]} 列）")
        print(df.head(10).to_string())
        if prompt_yes_no("是否将该结果设为当前工作数据？", default=False):
            self.working = df.reset_index(drop=True)
            print("已设置为当前工作数据。")
        self.history.add("查看历史结果", record.result_path)

    def save_history_op(self):
        default_path = os.path.join(self.output_dir, "history.json")
        path = prompt_text(f"请输入保存路径（回车默认 {default_path}）：", allow_empty=True)
        path = os.path.abspath(path or default_path)
        self.history.save(path)
        print(f"操作历史已保存：{path}")

    def load_history_op(self):
        path = prompt_existing_file("请输入历史 JSON 文件路径：", extensions=(".json",))
        count = self.history.load(path)
        print(f"已加载 {count} 条历史记录。")

    def set_history_limit(self):
        limit = prompt_int("请输入历史记录最大条数（1~1000）：", 1, 1000, default=self.history.max_entries)
        self.history.set_max_entries(limit)
        print(f"历史记录上限已设置为 {limit} 条。")


def main():
    session = Session()
    try:
        session.run()
    except (EOFError, KeyboardInterrupt):
        print("\n程序已退出。")
