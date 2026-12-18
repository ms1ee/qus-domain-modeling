"""命令行交互界面：主菜单、功能子菜单及各功能的交互流程。"""
from __future__ import annotations

import datetime as dt
import os

import pandas as pd

from src import analysis, data_io, data_processor, exporter, formatter, transformer
from src import validators as v
from src.state import DEFAULT_OUTPUT_DIR, Session
from src.validators import CONTROL_EXCEPTIONS

MAIN_LABELS = {
    "1": "数据导入",
    "2": "数据格式操作",
    "3": "数据内容清洗",
    "4": "统计分析",
    "5": "数据拆分与导出",
    "6": "历史记录与结果管理",
}
DELIMITER_NAMES = {",": "逗号", ";": "分号", " ": "空格", "\t": "Tab"}
DELIMITER_CHOICES = {"2": ",", "3": ";", "4": " ", "5": "\t"}
QUOTE_CHOICES = {"1": "none", "2": "single", "3": "double"}
QUOTE_NAMES = {"none": "不加引号", "single": "单引号", "double": "双引号"}
DATE_CHOICES = {"1": formatter.ISO_DATE, "2": formatter.ISO_DATETIME}
NUMERIC_MODE_CHOICES = {"1": "fixed", "2": "percent", "3": "scientific"}
STRING_MODE_CHOICES = {
    "1": "upper",
    "2": "lower",
    "3": "title",
    "4": "strip",
    "5": "remove_spaces",
    "6": "filter_special",
}
EXPORT_DELIMITERS = {"1": ",", "2": ";", "3": "\t", "4": "|"}
EXPORT_DELIMITER_NAMES = {"1": "逗号", "2": "分号", "3": "Tab", "4": "竖线 |"}


def _fmt(value) -> str:
    if value is None:
        return "无"
    if isinstance(value, float):
        return f"{value:.4f}"
    return str(value)


def _print_stats(stats: dict) -> None:
    for key, value in stats.items():
        if isinstance(value, dict):
            print(f"{key}:")
            for sub_key, sub_val in value.items():
                print(f"    {sub_key}: {_fmt(sub_val)}")
        else:
            print(f"{key}: {_fmt(value)}")


class App:
    """命令行应用主体。"""

    def __init__(self, output_dir: str = DEFAULT_OUTPUT_DIR):
        self.session = Session(output_dir)
        self.main_handlers = {
            "1": self.data_import_menu,
            "2": self.format_menu,
            "3": self.cleaning_menu,
            "4": self.stats_menu,
            "5": self.export_menu,
            "6": self.history_menu,
        }

    # ------------------------------------------------------------------ 框架
    def run(self) -> None:
        print("欢迎使用命令行数据预处理与分析工具")
        print("提示：任意输入处可输入 /m 返回主菜单，/h 查看操作历史，/1~/6 直接切换功能，/q 退出程序。")
        pending = None
        while True:
            try:
                if pending is not None:
                    handler = self.main_handlers[pending]
                    pending = None
                    self._run_handler(handler)
                self.main_menu()
            except v.SwitchModule as exc:
                pending = exc.target
            except v.BackToMain:
                print("已返回主菜单。")
            except v.ShowHistory:
                self.show_history()
            except (v.QuitApp, EOFError, KeyboardInterrupt):
                print("程序已退出，再见！")
                break

    def _run_handler(self, handler) -> None:
        try:
            handler()
        except CONTROL_EXCEPTIONS:
            raise
        except Exception as exc:  # 统一捕获并以中文提示用户
            print(f"操作失败：{exc}")

    def _status_line(self) -> str:
        if not self.session.has_data:
            return "当前数据：未导入"
        df = self.session.df
        return f"当前数据：工作表「{self.session.current_sheet}」 {df.shape[0]} 行 × {df.shape[1]} 列"

    def main_menu(self) -> None:
        while True:
            print("\n==================== 主菜单 ====================")
            for key, label in MAIN_LABELS.items():
                print(f"{key}. {label}")
            print("0. 退出程序")
            print(self._status_line())
            choice = v.ask_choice("请选择功能编号：", ["0"] + list(MAIN_LABELS))
            if choice == "0":
                raise v.QuitApp()
            self._run_handler(self.main_handlers[choice])

    def _menu(self, title: str, options: dict) -> None:
        """通用子菜单。options: {编号: (名称, 处理函数)}。输入 0 返回主菜单。"""
        while True:
            print(f"\n---------- {title} ----------")
            for key, (label, _) in options.items():
                print(f"{key}. {label}")
            print("0. 返回主菜单")
            choice = v.ask_choice("请选择操作编号：", ["0"] + list(options))
            if choice == "0":
                return
            self._run_handler(options[choice][1])

    def _require_df(self) -> pd.DataFrame:
        if not self.session.has_data:
            raise ValueError("尚未导入数据，请先在“数据导入”中导入 Excel 文件。")
        return self.session.df

    def _show_df(self, df: pd.DataFrame, limit: int = 50) -> None:
        if len(df) > limit:
            print(df.head(limit).to_string(index=False))
            print(f"（仅显示前 {limit} 行，共 {len(df)} 行）")
        else:
            print(df.to_string(index=False))

    def _set_result(self, obj, label: str) -> None:
        self.session.last_result = obj
        self.session.last_result_label = label
        self.session.record(label)

    def _offer_replace(self, new_df: pd.DataFrame, desc: str) -> None:
        self.session.last_result = new_df
        self.session.last_result_label = desc
        self._show_df(new_df, 20)
        if v.ask_yes_no("是否用该结果替换当前工作数据？", default=True):
            self.session.set_dataframe(new_df, desc)
            print("已替换当前工作数据。")
        else:
            self.session.record(desc, "结果未替换当前数据")
            print("已保留原数据；结果已暂存，可在“历史记录与结果管理”中保存。")

    def _add_format_rule(self, rule: dict, desc: str) -> None:
        df = self._require_df()
        preview = formatter.apply_format_rules(df, [rule])
        print("格式化预览（前 10 行）：")
        self._show_df(preview[[rule["column"]]].head(10), 10)
        if v.ask_yes_no("是否立即应用到当前数据？（否则仅保存为导出时可选应用的规则）", default=False):
            self.session.set_dataframe(preview, desc)
            print("已应用到当前数据。")
        else:
            self.session.format_rules.append(rule)
            self.session.record(desc, "已添加为导出格式化规则")
            print("已添加为导出格式化规则，导出时可选择应用。")

    # ------------------------------------------------------------ 1. 数据导入
    def data_import_menu(self) -> None:
        self._menu("数据导入", {
            "1": ("导入 Excel 文件（选择工作表）", self.import_file),
            "2": ("查看当前数据元数据（字段/类型/缺失比例）", self.show_metadata),
            "3": ("数据预览", self.preview_data),
            "4": ("切换当前工作表", self.switch_sheet),
        })

    def import_file(self) -> None:
        path = v.ask_path("请输入 Excel 文件路径（.xlsx/.xls）：", exts=(".xlsx", ".xls"))
        names = data_io.list_sheet_names(path)
        print(f"共检测到 {len(names)} 个工作表：")
        for i, name in enumerate(names, 1):
            print(f"  {i}. {name}")
        mode = v.ask_choice("导入方式：1 单个工作表  2 多个工作表  3 批量导入全部\n请选择：", ["1", "2", "3"])
        if mode == "1":
            selected = [names[v.ask_index("请输入工作表编号：", len(names))]]
        elif mode == "2":
            selected = [names[i] for i in v.ask_index_list("请输入工作表编号（逗号分隔）：", len(names))]
        else:
            selected = list(names)
        frames = data_io.read_sheets(path, selected)
        self.session.datasets.update(frames)
        self.session.current_sheet = selected[0]
        self.session.source_path = path
        self.session.record("导入数据", f"{path}；工作表：{', '.join(selected)}")
        print(f"已导入 {len(selected)} 个工作表，当前工作表：「{selected[0]}」")
        self.show_metadata()

    def show_metadata(self) -> None:
        df = self._require_df()
        print(data_io.get_metadata(df).to_string(index=False))

    def preview_data(self) -> None:
        df = self._require_df()
        n = v.ask_int("请输入预览行数（默认 10）：", 1, 1000, default=10)
        self._show_df(data_io.preview(df, n), n)

    def switch_sheet(self) -> None:
        if not self.session.datasets:
            raise ValueError("尚未导入任何工作表。")
        names = list(self.session.datasets)
        for i, name in enumerate(names, 1):
            print(f"  {i}. {name}")
        idx = v.ask_index("请输入要切换的工作表编号：", len(names))
        self.session.current_sheet = names[idx]
        print(f"当前工作表已切换为「{names[idx]}」")

    # ------------------------------------------------------------ 2. 格式操作
    def format_menu(self) -> None:
        self._menu("数据格式操作", {
            "1": ("行转列（按关键字段聚合值字段）", self.row_to_column_op),
            "2": ("列转行（按分隔符拆分为多行）", self.column_to_row_op),
            "3": ("枚举值替换（映射表）", self.mapping_op),
            "4": ("数值格式化（小数位/百分比/科学计数法）", self.numeric_format_op),
            "5": ("日期标准化（ISO 8601/自定义）", self.date_op),
            "6": ("字符串处理（大小写/去空格/过滤特殊字符）", self.string_op),
        })

    def _ask_affix(self) -> tuple[str, str]:
        prefix = v.ask_text("请输入前缀文本（直接回车跳过）：", allow_empty=True, default="")
        suffix = v.ask_text("请输入后缀文本（直接回车跳过）：", allow_empty=True, default="")
        return prefix, suffix

    def row_to_column_op(self) -> None:
        df = self._require_df()
        key_cols = v.ask_columns(df, "请选择聚合关键字段（可多选，逗号分隔）：")
        value_col = v.ask_column(df, "请选择值字段：")
        connector = v.ask_text("请输入中间连接符（默认“, ”，输入 (空) 表示无连接符）：", allow_empty=True, default=", ")
        if connector == "(空)":
            connector = ""
        prefix, suffix = self._ask_affix()
        result = transformer.row_to_column(df, key_cols, value_col, connector, prefix, suffix)
        self._offer_replace(result, "行转列")

    def column_to_row_op(self) -> None:
        df = self._require_df()
        col = v.ask_column(df, "请选择需要拆分的字段：")
        detected = transformer.detect_delimiter(df[col])
        print(f"自动识别的分隔符：{DELIMITER_NAMES.get(detected, detected)}")
        dchoice = v.ask_choice("分隔符：1 自动识别  2 逗号  3 分号  4 空格  5 Tab\n请选择：", ["1", "2", "3", "4", "5"])
        delimiter = None if dchoice == "1" else DELIMITER_CHOICES[dchoice]
        qchoice = v.ask_choice("文本标记：1 不加引号  2 单引号  3 双引号\n请选择：", ["1", "2", "3"])
        prefix, suffix = self._ask_affix()
        result = transformer.column_to_row(df, col, delimiter, QUOTE_CHOICES[qchoice], prefix, suffix)
        self._offer_replace(result, f"列转行（文本标记：{QUOTE_NAMES[QUOTE_CHOICES[qchoice]]}）")

    def mapping_op(self) -> None:
        df = self._require_df()
        path = v.ask_path(
            "请输入映射表文件路径（csv/xlsx 第一行为表头，第一列原值、第二列新值；或 json）：",
            exts=(".csv", ".xlsx", ".xls", ".json"),
        )
        mapping = formatter.load_mapping(path)
        col = v.ask_column(df, "请选择需要替换的字段：")
        print(f"已加载映射规则 {len(mapping)} 条。")
        rule = {"type": "mapping", "column": col, "mapping": mapping}
        self._add_format_rule(rule, f"枚举值替换：{col}")

    def numeric_format_op(self) -> None:
        df = self._require_df()
        col = v.ask_column(df, "请选择数值字段：", numeric=True)
        decimals = v.ask_int("请输入保留小数位数（0-10，默认 2）：", 0, 10, default=2)
        mchoice = v.ask_choice("数值格式：1 固定小数  2 百分比  3 科学计数法\n请选择：", ["1", "2", "3"])
        rule = {"type": "numeric", "column": col, "decimals": decimals, "mode": NUMERIC_MODE_CHOICES[mchoice]}
        self._add_format_rule(rule, f"数值格式化：{col}")

    def date_op(self) -> None:
        df = self._require_df()
        col = v.ask_column(df, "请选择日期字段：")
        dchoice = v.ask_choice(
            "日期格式：1 ISO 8601 日期(YYYY-MM-DD)  2 ISO 8601 日期时间  3 自定义\n请选择：",
            ["1", "2", "3"],
        )
        if dchoice in DATE_CHOICES:
            fmt = DATE_CHOICES[dchoice]
        else:
            fmt = v.ask_text("请输入自定义日期格式（如 %Y/%m/%d）：")
            try:
                dt.datetime(2000, 1, 2, 3, 4, 5).strftime(fmt)
            except ValueError as exc:
                raise ValueError("无效的日期格式。") from exc
        rule = {"type": "date", "column": col, "format": fmt}
        self._add_format_rule(rule, f"日期标准化：{col}")

    def string_op(self) -> None:
        df = self._require_df()
        col = v.ask_column(df, "请选择文本字段：")
        schoice = v.ask_choice(
            "字符串处理：1 转大写  2 转小写  3 首字母大写  4 去除首尾空格  5 去除所有空格  6 过滤特殊字符\n请选择：",
            list(STRING_MODE_CHOICES),
        )
        rule = {"type": "string", "column": col, "mode": STRING_MODE_CHOICES[schoice]}
        self._add_format_rule(rule, f"字符串处理：{col}")

    # ------------------------------------------------------------ 3. 数据清洗
    def cleaning_menu(self) -> None:
        self._menu("数据内容清洗", {
            "1": ("缺失值统计（字段/记录维度）", self.missing_stats_op),
            "2": ("删除缺失值记录", self.drop_missing_op),
            "3": ("缺失值填充（均值/中位数/众数/自定义）", self.fill_missing_op),
            "4": ("IQR 异常值检测", self.iqr_detect_op),
            "5": ("Z-score 标准化", self.zscore_op),
            "6": ("异常值处理（标记/截断/中位数替换/删除）", self.outlier_handle_op),
        })

    def missing_stats_op(self) -> None:
        df = self._require_df()
        field_df, record_df = data_processor.missing_statistics(df)
        print("字段维度缺失统计：")
        print(field_df.to_string(index=False))
        print("记录维度缺失统计：")
        print(record_df.to_string(index=False))
        self._set_result(field_df, "缺失值统计（字段维度）")

    def drop_missing_op(self) -> None:
        df = self._require_df()
        cols = v.ask_columns(df, "请选择检查缺失值的字段（逗号分隔，直接回车表示全部字段）：", allow_empty=True)
        new_df = data_processor.drop_missing(df, cols or None)
        removed = len(df) - len(new_df)
        print(f"删除前 {len(df)} 行，删除后 {len(new_df)} 行，共删除 {removed} 行。")
        if removed == 0:
            self.session.record("删除缺失值", "无需删除的记录")
            return
        self._offer_replace(new_df, "删除缺失值")

    def fill_missing_op(self) -> None:
        df = self._require_df()
        col = v.ask_column(df, "请选择需要填充的字段：")
        choice = v.ask_choice(
            "填充方式：1 均值（仅数值）  2 中位数（仅数值）  3 众数  4 自定义值\n请选择：",
            ["1", "2", "3", "4"],
        )
        method = {"1": "mean", "2": "median", "3": "mode"}.get(choice)
        if method is None:
            value = v.ask_text("请输入自定义填充值：")
            method = "custom:" + value
        new_df = data_processor.handle_missing_values_fill(df, col, method)
        remaining = int(new_df[col].isna().sum())
        print(f"填充完成，该字段剩余缺失值 {remaining} 个。")
        self._offer_replace(new_df, f"缺失值填充：{col}（{method}）")

    def iqr_detect_op(self) -> None:
        df = self._require_df()
        col = v.ask_column(df, "请选择数值字段：", numeric=True)
        q1, q3, low, high = analysis.iqr_bounds(df[col])
        outliers = analysis.detect_outliers_iqr(df, col)
        print(f"Q1={q1:.4f}，Q3={q3:.4f}，下界={low:.4f}，上界={high:.4f}")
        ratio = len(outliers) / len(df) * 100 if len(df) else 0.0
        print(f"检测到异常值 {len(outliers)} 条（占比 {ratio:.2f}%）。")
        if not outliers.empty:
            self._show_df(outliers, 50)
        self._set_result(outliers, f"IQR异常值检测-{col}")

    def zscore_op(self) -> None:
        df = self._require_df()
        col = v.ask_column(df, "请选择数值字段：", numeric=True)
        new_df = data_processor.zscore_transform(df, col)
        print(new_df[[col, f"{col}_zscore"]].head(10).to_string(index=False))
        self._offer_replace(new_df, f"Z-score标准化：{col}")

    def outlier_handle_op(self) -> None:
        df = self._require_df()
        col = v.ask_column(df, "请选择数值字段：", numeric=True)
        mchoice = v.ask_choice("异常检测方法：1 IQR  2 Z-score\n请选择：", ["1", "2"])
        method = "iqr" if mchoice == "1" else "zscore"
        threshold = 3.0
        if method == "zscore":
            threshold = v.ask_float("请输入 Z-score 阈值（默认 3.0，必须大于 0）：", min_value=0.0, default=3.0)
            if threshold <= 0:
                raise ValueError("Z-score 阈值必须大于 0。")
        achoice = v.ask_choice(
            "处理方式：1 标记异常值（新增标记列）  2 截断为边界值  3 替换为中位数  4 删除异常记录\n请选择：",
            ["1", "2", "3", "4"],
        )
        action = {"1": "mark", "2": "clip", "3": "median", "4": "delete"}[achoice]
        count = int(data_processor.outlier_mask(df[col], method, threshold).sum())
        print(f"按当前方法检测到异常值 {count} 个。")
        new_df = data_processor.handle_outliers(df, col, method, action, threshold)
        self._offer_replace(new_df, f"异常值处理：{col}（{method}, {action}）")

    # ------------------------------------------------------------ 4. 统计分析
    def stats_menu(self) -> None:
        self._menu("统计分析", {
            "1": ("描述性统计", self.descriptive_op),
            "2": ("数值字段频数分布（等宽/等频分箱）", self.frequency_op),
            "3": ("字段间相关系数（Pearson/Spearman）", self.correlation_op),
        })

    def descriptive_op(self) -> None:
        df = self._require_df()
        col = v.ask_column(df, "请选择需要统计的字段：")
        stats = analysis.get_descriptive_stats(df, col)
        _print_stats(stats)
        self._set_result(stats, f"描述性统计-{col}")

    def frequency_op(self) -> None:
        df = self._require_df()
        col = v.ask_column(df, "请选择数值字段：", numeric=True)
        mchoice = v.ask_choice("分箱方式：1 等宽分箱  2 等频分箱\n请选择：", ["1", "2"])
        method = "width" if mchoice == "1" else "frequency"
        bins = v.ask_int("请输入分箱数（2-100，默认 10）：", 2, 100, default=10)
        table = analysis.frequency_distribution(df, col, bins, method)
        self._show_df(table, 100)
        self._set_result(table, f"频数分布-{col}")

    def correlation_op(self) -> None:
        df = self._require_df()
        numeric_cols = [c for c in df.columns if analysis.is_numeric_column(df[c])]
        if len(numeric_cols) < 2:
            raise ValueError("数据中至少需要两个数值字段才能计算相关系数。")
        mchoice = v.ask_choice("相关系数方法：1 Pearson  2 Spearman\n请选择：", ["1", "2"])
        method = "pearson" if mchoice == "1" else "spearman"
        cols = v.ask_columns(df, "请选择参与计算的数值字段（逗号分隔，直接回车表示全部数值字段）：", numeric=True, allow_empty=True)
        corr = analysis.correlation_matrix(df, cols or None, method)
        print(corr.round(4).to_string())
        self._set_result(corr.reset_index().rename(columns={"index": "字段"}), f"相关系数-{method}")
        self.session.last_result = corr.round(4).reset_index().rename(columns={"index": "字段"})

    # ------------------------------------------------------------ 5. 拆分与导出
    def export_menu(self) -> None:
        self._menu("数据拆分与导出", {
            "1": ("按分类字段拆分并导出为 Excel（每组一个工作表）", self.split_excel_op),
            "2": ("导出当前数据为 Excel", self.export_current_op),
            "3": ("批量导出 CSV（按分类字段拆分或全部工作表）", self.export_csv_op),
        })

    def _default_output(self, name: str) -> str:
        return os.path.join(self.session.output_dir, name)

    def split_excel_op(self) -> None:
        df = self._require_df()
        col = v.ask_column(df, "请选择拆分字段（分类字段）：")
        groups = exporter.split_by_column(df, col)
        print(f"共拆分为 {len(groups)} 组：")
        for name, sub in groups.items():
            print(f"  工作表「{name}」：{len(sub)} 行")
        apply_rules = v.ask_yes_no("导出时是否应用已配置的格式化规则？", default=True)
        path = v.ask_output_path(
            "请输入输出 Excel 路径（直接回车使用默认路径）：",
            default=self._default_output("split_result.xlsx"),
            ext=".xlsx",
        )
        rules = self.session.format_rules if apply_rules else None
        saved = exporter.export_excel(groups, path, rules)
        print(f"已导出：{saved}")
        self.session.record("拆分导出Excel", f"字段:{col}，组数:{len(groups)}，文件:{saved}")

    def export_current_op(self) -> None:
        df = self._require_df()
        apply_rules = v.ask_yes_no("导出时是否应用已配置的格式化规则？", default=True)
        path = v.ask_output_path(
            "请输入输出 Excel 路径（直接回车使用默认路径）：",
            default=self._default_output("current_data.xlsx"),
            ext=".xlsx",
        )
        rules = self.session.format_rules if apply_rules else None
        saved = exporter.export_excel({self.session.current_sheet: df}, path, rules)
        print(f"已导出：{saved}")
        self.session.record("导出Excel", f"文件:{saved}")

    def export_csv_op(self) -> None:
        mchoice = v.ask_choice("导出范围：1 按分类字段拆分后逐组导出  2 导出全部已导入工作表\n请选择：", ["1", "2"])
        if mchoice == "1":
            df = self._require_df()
            col = v.ask_column(df, "请选择拆分字段（分类字段）：")
            sheets = exporter.split_by_column(df, col)
        else:
            if not self.session.datasets:
                raise ValueError("尚未导入任何工作表。")
            sheets = dict(self.session.datasets)
        dchoice = v.ask_choice("分隔符：1 逗号  2 分号  3 Tab  4 竖线 |\n请选择：", ["1", "2", "3", "4"])
        delimiter = EXPORT_DELIMITERS[dchoice]
        encoding = v.ask_encoding("请输入文件编码（默认 utf-8-sig，如 utf-8、gbk）：", default="utf-8-sig")
        apply_rules = v.ask_yes_no("导出时是否应用已配置的格式化规则？", default=True)
        out_dir = v.ask_text(
            "请输入输出目录（直接回车使用默认目录）：",
            default=os.path.join(self.session.output_dir, "csv"),
        )
        rules = self.session.format_rules if apply_rules else None
        paths = exporter.export_csv_batch(sheets, out_dir, delimiter, encoding, rules)
        print(f"共导出 {len(paths)} 个 CSV 文件（分隔符：{EXPORT_DELIMITER_NAMES[dchoice]}，编码：{encoding}）：")
        for p in paths:
            print(f"  {p}")
        self.session.record("批量导出CSV", f"文件数:{len(paths)}，目录:{os.path.abspath(out_dir)}")

    # ------------------------------------------------------------ 6. 历史与结果
    def history_menu(self) -> None:
        self._menu("历史记录与结果管理", {
            "1": ("查看操作历史", self.show_history),
            "2": ("保存最近一次结果", self.save_last_result),
            "3": ("查看已保存结果列表", self.list_results),
            "4": ("加载并显示已保存结果", self.load_saved_result),
        })

    def show_history(self) -> None:
        if not self.session.history:
            print("暂无操作历史。")
            return
        print("操作历史：")
        for i, entry in enumerate(self.session.history, 1):
            detail = f" | {entry['详情']}" if entry["详情"] else ""
            print(f"{i}. [{entry['时间']}] {entry['操作']}{detail}")

    def save_last_result(self) -> None:
        if self.session.last_result is None:
            raise ValueError("暂无可保存的结果，请先执行分析或变换操作。")
        path = self.session.save_result(self.session.last_result, self.session.last_result_label or "result")
        print(f"结果已保存：{path}")

    def list_results(self) -> None:
        files = self.session.list_saved_results()
        if not files:
            print("暂无已保存的结果。")
            return
        print("已保存的结果：")
        for i, path in enumerate(files, 1):
            print(f"{i}. {path}")

    def load_saved_result(self) -> None:
        path = v.ask_path("请输入已保存结果文件路径（.csv/.json）：", exts=(".csv", ".json"))
        obj = self.session.load_result(path)
        if isinstance(obj, pd.DataFrame):
            self._show_df(obj, 100)
        else:
            _print_stats(obj)
