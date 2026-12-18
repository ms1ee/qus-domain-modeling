"""命令行数据预处理与分析工具入口（交互式菜单）。"""

import datetime
import os
import sys
from typing import Any, Callable, Dict, List, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pandas as pd  # noqa: E402

import analysis  # noqa: E402
import data_io  # noqa: E402
import data_processor as dp  # noqa: E402
import exporter  # noqa: E402
from history import HistoryManager  # noqa: E402
from utils import (  # noqa: E402
    ask,
    ask_choice,
    ask_column,
    ask_columns,
    ask_float,
    ask_int,
    ask_text,
    ask_yes_no,
    clean_path,
    print_dataframe,
    print_error,
    print_info,
    print_title,
)

MAIN_ITEMS = [
    ("1", "数据导入"),
    ("2", "数据格式操作"),
    ("3", "数据内容清洗"),
    ("4", "统计分析"),
    ("5", "数据拆分与导出"),
    ("6", "操作历史"),
]
MAIN_KEYS = {key for key, _ in MAIN_ITEMS}

DELIMITER_OPTIONS = [
    ("逗号 (,)", ","),
    ("分号 (;)", ";"),
    ("Tab 制表符", "\t"),
    ("空格", " "),
]
QUOTE_OPTIONS = [
    ("不加文本标记", "none"),
    ("双引号 \"\"（所有值）", "double"),
    ("单引号 ''（所有值）", "single"),
    ("仅文本值加双引号", "non_numeric"),
]
STRING_OPTIONS = [
    ("转大写", "upper"),
    ("转小写", "lower"),
    ("首字母大写", "title"),
    ("去除首尾空格", "strip"),
    ("去除所有空白字符", "remove_spaces"),
    ("过滤特殊字符（保留字母、数字、中文、空格）", "filter_special"),
]
NUMERIC_FORMAT_OPTIONS = [
    ("固定小数位", "fixed"),
    ("百分比格式", "percent"),
    ("科学计数法", "scientific"),
]
FILL_OPTIONS = [
    ("均值填充 (mean)", "mean"),
    ("中位数填充 (median)", "median"),
    ("众数填充 (mode)", "mode"),
    ("前向填充 (ffill)", "ffill"),
    ("后向填充 (bfill)", "bfill"),
    ("填充 0 (zero)", "zero"),
]
NUMERIC_ONLY_FILLS = ("mean", "median", "zero")


class App:
    """命令行应用主类，维护当前数据集与操作历史状态。"""

    def __init__(self) -> None:
        self.workbook_path: Optional[str] = None
        self.datasets: Dict[str, pd.DataFrame] = {}
        self.active_sheet: Optional[str] = None
        self.format_rules: List[Dict[str, Any]] = []
        self.preview_rows = 10
        self.history = HistoryManager()
        self.handlers: Dict[str, Callable[[], Tuple[str, Optional[str]]]] = {
            "1": self.menu_import,
            "2": self.menu_format,
            "3": self.menu_clean,
            "4": self.menu_stats,
            "5": self.menu_export,
            "6": self.menu_history,
        }

    # ------------------------------------------------------------------
    # 状态与公共工具
    # ------------------------------------------------------------------
    @property
    def df(self) -> Optional[pd.DataFrame]:
        if self.active_sheet is None:
            return None
        return self.datasets.get(self.active_sheet)

    def _require_df(self) -> pd.DataFrame:
        if self.df is None:
            raise ValueError("尚未导入数据，请先执行『数据导入』。")
        return self.df

    def _numeric_columns(self) -> List[str]:
        if self.df is None:
            return []
        return [c for c in self.df.columns if analysis.is_numeric_series(self.df[c])]

    def _ask_numeric_column(self, prompt: str) -> str:
        self._require_df()
        cols = self._numeric_columns()
        if not cols:
            raise ValueError("当前数据中没有数值型字段。")
        return ask_column(prompt, cols)

    def _commit(self, result: pd.DataFrame, operation: str, description: str) -> None:
        """将操作结果写回当前工作表并记录历史。"""
        self.datasets[self.active_sheet] = result
        self.history.add(operation, description, result)
        print_info(f"操作完成：{description}。当前数据 {len(result)} 行 × {result.shape[1]} 列。")
        print_dataframe(result, self.preview_rows)

    def _offer_rule(self, rule: Dict[str, Any]) -> None:
        """询问是否将格式操作保存为导出规则。"""
        if ask_yes_no("是否将该格式操作保存为导出规则（导出时可选择应用）", default=False):
            self.format_rules.append(rule)
            print_info(f"已添加导出规则：{dp.describe_rule(rule)}")

    def _ask_formatter(self) -> Optional[Callable[[pd.DataFrame], pd.DataFrame]]:
        if not self.format_rules:
            return None
        if ask_yes_no("导出前是否应用已配置的格式规则", default=True):
            rules = list(self.format_rules)
            return lambda d: dp.apply_format_rules(d, rules)
        return None

    def _ask_delimiter(self, allow_auto: bool) -> str:
        options = list(DELIMITER_OPTIONS)
        if allow_auto:
            options.insert(0, ("自动识别（逗号/分号/Tab/空格）", "auto"))
        return ask_choice("请选择分隔符", options)

    def _ask_date_format(self) -> str:
        options = [(label, fmt) for label, fmt in dp.DATE_FORMATS.items()]
        options.append(("自定义格式（strftime 格式，如 %Y%m%d）", "__custom__"))
        fmt = ask_choice("请选择日期输出格式", options)
        if fmt != "__custom__":
            return fmt
        while True:
            custom = ask_text("请输入 strftime 格式字符串")
            try:
                datetime.datetime(2020, 1, 2, 3, 4, 5).strftime(custom)
                return custom
            except ValueError:
                print_error("格式字符串无效，请重新输入。")

    @staticmethod
    def _parse_sheet_selection(raw: str, sheets: List[str]) -> Optional[List[str]]:
        text = raw.strip()
        if text.lower() == "all":
            return list(sheets)
        parts = [p.strip() for p in text.replace("，", ",").split(",") if p.strip()]
        if not parts:
            return None
        chosen: List[str] = []
        for part in parts:
            if not part.isdigit():
                return None
            idx = int(part)
            if not 1 <= idx <= len(sheets):
                return None
            name = sheets[idx - 1]
            if name not in chosen:
                chosen.append(name)
        return chosen

    # ------------------------------------------------------------------
    # 菜单框架
    # ------------------------------------------------------------------
    def run(self) -> None:
        print_title("命令行数据预处理与分析工具")
        print_info("提示：在任一子菜单中输入 b 返回主菜单，输入 m+序号（如 m4）可直接切换到其他主功能。")
        pending: Optional[str] = None
        while True:
            if pending is None:
                key = self._ask_main_choice()
                if key == "0":
                    break
            else:
                key = pending
                pending = None
            kind, target = self.handlers[key]()
            if kind == "exit":
                break
            if kind == "jump":
                pending = target
        print_info("程序已退出，再见！")

    def _ask_main_choice(self) -> str:
        print_title("主菜单")
        for key, label in MAIN_ITEMS:
            print(f"  {key}. {label}")
        print("  0. 退出程序")
        while True:
            raw = ask("请选择主菜单功能: ")
            if raw == "0" or raw in MAIN_KEYS:
                return raw
            print_error("无效的菜单选项，请输入 0-6 之间的数字。")

    def _ask_menu(self, title: str, items: List[Tuple[str, str]]) -> Tuple[str, Optional[str]]:
        print_title(title)
        for key, label in items:
            print(f"  {key}. {label}")
        print("  b. 返回主菜单")
        print("  0. 退出程序")
        valid = {key for key, _ in items}
        while True:
            raw = ask("请选择操作: ").lower()
            if raw == "b":
                return ("back", None)
            if raw == "0":
                return ("exit", None)
            if len(raw) == 2 and raw[0] == "m" and raw[1] in MAIN_KEYS:
                return ("jump", raw[1])
            if raw in valid:
                return ("item", raw)
            print_error("无效的菜单选项，请重新输入。")

    def _run_menu(
        self, title: str, items: List[Tuple[str, str]], actions: Dict[str, Callable[[], None]]
    ) -> Tuple[str, Optional[str]]:
        while True:
            kind, key = self._ask_menu(title, items)
            if kind != "item":
                return (kind, key)
            try:
                actions[key]()
            except (EOFError, KeyboardInterrupt):
                raise
            except Exception as exc:  # 所有业务错误统一以中文提示反馈
                print_error(str(exc) or exc.__class__.__name__)

    # ------------------------------------------------------------------
    # 1. 数据导入
    # ------------------------------------------------------------------
    def menu_import(self) -> Tuple[str, Optional[str]]:
        items = [
            ("1", "选择Excel文件并导入工作表"),
            ("2", "查看当前数据元信息"),
            ("3", "数据预览"),
            ("4", "切换当前工作表"),
            ("5", "查看已导入的工作表概况"),
        ]
        actions = {
            "1": self.import_workbook,
            "2": self.show_metadata,
            "3": self.preview_data,
            "4": self.switch_sheet,
            "5": self.show_sheet_overview,
        }
        return self._run_menu("数据导入", items, actions)

    def import_workbook(self) -> None:
        path = clean_path(ask_text("请输入Excel文件路径（.xlsx 或 .xls）"))
        sheets = data_io.list_sheet_names(path)
        if not sheets:
            raise ValueError("该文件中没有工作表。")
        print_info(f"共发现 {len(sheets)} 个工作表：")
        for idx, name in enumerate(sheets, 1):
            print(f"  {idx}. {name}")
        while True:
            raw = ask_text(
                "请选择要导入的工作表序号（多个用逗号分隔，输入 all 表示全部）", default="1"
            )
            selected = self._parse_sheet_selection(raw, sheets)
            if selected:
                break
            print_error("工作表选择无效，请输入有效序号（如 1 或 1,2）或 all。")
        loaded = data_io.read_sheets(path, selected)
        self.workbook_path = path
        self.datasets = loaded
        self.active_sheet = selected[0]
        self.history.add(
            "数据导入",
            f"导入文件 {os.path.basename(path)} 的工作表：{', '.join(selected)}",
            self.df,
        )
        print_info(f"成功导入 {len(selected)} 个工作表，当前工作表：{self.active_sheet}")
        print_dataframe(data_io.preview_data(self.df, self.preview_rows))

    def show_metadata(self) -> None:
        df = self._require_df()
        print_info(f"当前工作表：{self.active_sheet}  记录数：{len(df)}  字段数：{df.shape[1]}")
        print_dataframe(data_io.get_metadata(df))

    def preview_data(self) -> None:
        df = self._require_df()
        n = ask_int("请输入预览行数", default=self.preview_rows, min_value=1, max_value=1000)
        self.preview_rows = n
        print_dataframe(data_io.preview_data(df, n))

    def switch_sheet(self) -> None:
        self._require_df()
        if len(self.datasets) <= 1:
            print_info("当前仅有一个工作表，无需切换。")
            return
        options = [(f"{name}（{len(d)} 行 × {d.shape[1]} 列）", name) for name, d in self.datasets.items()]
        self.active_sheet = ask_choice("请选择要切换的工作表", options)
        print_info(f"当前工作表已切换为：{self.active_sheet}")

    def show_sheet_overview(self) -> None:
        self._require_df()
        rows = []
        for name, d in self.datasets.items():
            rows.append(
                {
                    "工作表": name,
                    "记录数": len(d),
                    "字段数": d.shape[1],
                    "当前": "是" if name == self.active_sheet else "",
                }
            )
        print_dataframe(pd.DataFrame(rows, columns=["工作表", "记录数", "字段数", "当前"]))

    # ------------------------------------------------------------------
    # 2. 数据格式操作
    # ------------------------------------------------------------------
    def menu_format(self) -> Tuple[str, Optional[str]]:
        items = [
            ("1", "行列转换（行转列 / 列转行 / 行拼接文本）"),
            ("2", "枚举值替换（映射表）"),
            ("3", "数值格式化（小数位 / 百分比 / 科学计数法）"),
            ("4", "日期标准化（ISO 8601 / 自定义格式）"),
            ("5", "字符串处理（大小写 / 去空格 / 特殊字符过滤）"),
            ("6", "查看 / 清空已配置的导出格式规则"),
        ]
        actions = {
            "1": self.convert_rows_columns,
            "2": self.replace_enum_values,
            "3": self.format_numeric_values,
            "4": self.standardize_date_values,
            "5": self.process_string_values,
            "6": self.view_format_rules,
        }
        return self._run_menu("数据格式操作", items, actions)

    def convert_rows_columns(self) -> None:
        df = self._require_df()
        cols = list(df.columns)
        mode = ask_choice(
            "请选择转换方式",
            [
                ("行转列（按聚合键将多行值展开为多列）", "pivot"),
                ("列转行（按分隔符将单元格拆分为多行）", "split"),
                ("行拼接文本（逐行合并为带分隔符的文本，可加引号）", "join"),
            ],
        )
        if mode == "pivot":
            key = ask_column("请选择聚合键字段", cols)
            values = ask_columns("请选择值字段", [c for c in cols if c != key])
            result = dp.pivot_rows_to_columns(df, key, values)
            self._commit(result, "行转列", f"以 {key} 为键转换值字段：{', '.join(values)}")
        elif mode == "split":
            col = ask_column("请选择需要拆分的字段", cols)
            delim = self._ask_delimiter(allow_auto=True)
            prefix = ask_text("前缀文本（可留空）", allow_empty=True)
            suffix = ask_text("后缀文本（可留空）", allow_empty=True)
            result = dp.split_column_to_rows(df, col, delim, prefix, suffix)
            self._commit(result, "列转行", f"拆分字段 {col}，分隔符={repr(delim)}")
        else:
            columns = ask_columns("请选择需要拼接的字段", cols)
            delim = self._ask_delimiter(allow_auto=False)
            connector = ask_text("字段名与值之间的连接符（可留空）", allow_empty=True)
            prefix = ask_text("前缀文本（可留空）", allow_empty=True)
            suffix = ask_text("后缀文本（可留空）", allow_empty=True)
            quote = ask_choice("请选择文本标记方式", QUOTE_OPTIONS)
            result = dp.join_rows_to_text(
                df, columns, delim, connector, prefix, suffix, quote, "合并文本"
            )
            self._commit(result, "行拼接文本", f"拼接字段 {', '.join(columns)}，结果列：合并文本")

    def replace_enum_values(self) -> None:
        df = self._require_df()
        path = clean_path(
            ask_text("请输入映射表文件路径（.xlsx/.xls/.csv，第一列为原值，第二列为新值）")
        )
        mapping = dp.load_mapping_table(path)
        print_info(f"已读取映射关系 {len(mapping)} 条。")
        col = ask_column("请选择要替换的字段", list(df.columns))
        keep = ask_yes_no("未在映射表中的值是否保留原值", default=True)
        result = dp.replace_enum(df, col, mapping, keep)
        self._commit(result, "枚举值替换", f"字段 {col}，映射 {len(mapping)} 条")
        self._offer_rule({"type": "enum", "column": col, "mapping": mapping, "keep_unmapped": keep})

    def format_numeric_values(self) -> None:
        df = self._require_df()
        col = self._ask_numeric_column("请选择数值字段")
        mode = ask_choice("请选择数值格式", NUMERIC_FORMAT_OPTIONS)
        decimals = ask_int("小数位数", default=2, min_value=0, max_value=10)
        result = dp.format_numeric(df, col, decimals, mode)
        self._commit(result, "数值格式化", f"字段 {col}，模式={mode}，小数位={decimals}")
        self._offer_rule({"type": "numeric", "column": col, "decimals": decimals, "mode": mode})

    def standardize_date_values(self) -> None:
        df = self._require_df()
        col = ask_column("请选择日期字段", list(df.columns))
        date_format = self._ask_date_format()
        result = dp.standardize_dates(df, col, date_format)
        self._commit(result, "日期标准化", f"字段 {col}，格式={date_format}")
        self._offer_rule({"type": "date", "column": col, "date_format": date_format})

    def process_string_values(self) -> None:
        df = self._require_df()
        col = ask_column("请选择字符串字段", list(df.columns))
        mode = ask_choice("请选择字符串处理方式", STRING_OPTIONS)
        result = dp.process_strings(df, col, mode)
        self._commit(result, "字符串处理", f"字段 {col}，模式={mode}")
        self._offer_rule({"type": "string", "column": col, "mode": mode})

    def view_format_rules(self) -> None:
        if not self.format_rules:
            print_info("当前没有已配置的导出格式规则。")
            return
        for idx, rule in enumerate(self.format_rules, 1):
            print(f"  {idx}. {dp.describe_rule(rule)}")
        if ask_yes_no("是否清空所有导出格式规则", default=False):
            self.format_rules.clear()
            print_info("已清空所有导出格式规则。")

    # ------------------------------------------------------------------
    # 3. 数据内容清洗
    # ------------------------------------------------------------------
    def menu_clean(self) -> Tuple[str, Optional[str]]:
        items = [
            ("1", "缺失值统计（字段 / 记录维度）"),
            ("2", "删除缺失值"),
            ("3", "缺失值填充"),
            ("4", "IQR 异常值检测"),
            ("5", "Z-score 标准化"),
            ("6", "异常值处理（标记 / 截断 / 删除 / 中位数替换）"),
        ]
        actions = {
            "1": self.missing_statistics,
            "2": self.drop_missing_values,
            "3": self.fill_missing_values,
            "4": self.detect_iqr_outliers,
            "5": self.zscore_normalize_column,
            "6": self.handle_outlier_values,
        }
        return self._run_menu("数据内容清洗", items, actions)

    def missing_statistics(self) -> None:
        df = self._require_df()
        stats = dp.missing_statistics(df)
        complete = int(df.notna().all(axis=1).sum())
        with_missing = int(df.isna().any(axis=1).sum())
        print_info(f"总记录数：{len(df)}，含缺失值记录数：{with_missing}，完整记录数：{complete}")
        print_info("按字段统计：")
        print_dataframe(stats["fields"])
        print_info("按记录统计（缺失字段数分布）：")
        print_dataframe(stats["records"])
        self.history.add("缺失值统计", f"工作表 {self.active_sheet} 缺失值统计", stats["fields"])

    def drop_missing_values(self) -> None:
        df = self._require_df()
        how = ask_choice(
            "请选择删除规则",
            [("任一字段缺失即删除该记录", "any"), ("所有字段均缺失才删除该记录", "all")],
        )
        subset = None
        if ask_yes_no("是否仅考虑部分字段", default=False):
            subset = ask_columns("请选择参与判断的字段", list(df.columns))
        result = dp.drop_missing(df, how, subset)
        removed = len(df) - len(result)
        self._commit(result, "删除缺失值", f"删除 {removed} 条记录（规则={how}）")

    def fill_missing_values(self) -> None:
        df = self._require_df()
        col = ask_column("请选择需要填充的字段", list(df.columns))
        numeric = analysis.is_numeric_series(df[col])
        options = [(label, val) for label, val in FILL_OPTIONS if numeric or val not in NUMERIC_ONLY_FILLS]
        method = ask_choice("请选择填充方法", options)
        result = dp.handle_missing_values_fill(df, col, method)
        self._commit(result, "缺失值填充", f"字段 {col}，方法={method}")

    def detect_iqr_outliers(self) -> None:
        df = self._require_df()
        col = self._ask_numeric_column("请选择数值字段")
        lower, upper = analysis.iqr_bounds(df[col])
        outliers = analysis.detect_outliers_iqr(df, col)
        ratio = len(outliers) / len(df) if len(df) else 0.0
        print_info(f"IQR 正常范围：[{lower:.4f}, {upper:.4f}]")
        print_info(f"异常值数量：{len(outliers)}（占比 {ratio:.2%}）")
        if len(outliers):
            print_dataframe(outliers, max_rows=20)
        self.history.add("IQR异常检测", f"字段 {col}，异常值 {len(outliers)} 条", outliers)

    def zscore_normalize_column(self) -> None:
        df = self._require_df()
        col = self._ask_numeric_column("请选择数值字段")
        result = dp.zscore_normalize(df, col)
        self._commit(result, "Z-score标准化", f"字段 {col}，结果列：{col}_zscore")

    def handle_outlier_values(self) -> None:
        df = self._require_df()
        col = self._ask_numeric_column("请选择数值字段")
        method = ask_choice(
            "请选择异常值检测方法",
            [("IQR（四分位距）", "iqr"), ("Z-score（标准分数）", "zscore")],
        )
        default_threshold = 1.5 if method == "iqr" else 3.0
        threshold = ask_float(
            "阈值（IQR 为系数，Z-score 为标准差倍数）", default=default_threshold, min_value=0.1
        )
        action = ask_choice(
            "请选择异常值处理方式",
            [
                ("仅标记异常值（新增标记列）", "mark"),
                ("截断到边界值（clip）", "clip"),
                ("删除异常记录", "remove"),
                ("替换为非异常值的中位数", "median"),
            ],
        )
        result, count = dp.handle_outliers(df, col, action, method, threshold)
        self._commit(result, "异常值处理", f"字段 {col}，检出异常值 {count} 个，处理方式={action}")

    # ------------------------------------------------------------------
    # 4. 统计分析
    # ------------------------------------------------------------------
    def menu_stats(self) -> Tuple[str, Optional[str]]:
        items = [
            ("1", "描述性统计"),
            ("2", "数值字段频数分布（等宽 / 等频分箱）"),
            ("3", "字段间相关系数（Pearson / Spearman）"),
        ]
        actions = {
            "1": self.descriptive_statistics,
            "2": self.frequency_distribution,
            "3": self.correlation_analysis,
        }
        return self._run_menu("统计分析", items, actions)

    def descriptive_statistics(self) -> None:
        df = self._require_df()
        cols = ask_columns("请选择要统计的字段", list(df.columns))
        for col in cols:
            stats = analysis.get_descriptive_stats(df, col)
            self._print_stats(col, stats)
        self.history.add("描述性统计", f"字段：{', '.join(cols)}")

    @staticmethod
    def _print_stats(col: str, stats: Dict[str, Any]) -> None:
        print_title(f"字段：{col}")
        if "mean" in stats:
            rows = [
                ("均值", stats["mean"]),
                ("中位数", stats["median"]),
                ("标准差（样本，ddof=1）", stats["std"]),
                ("极差", stats["range"]),
                ("25% 分位数（Q1）", stats["quartiles"]["25%"]),
                ("75% 分位数（Q3）", stats["quartiles"]["75%"]),
            ]
            print(pd.DataFrame(rows, columns=["指标", "数值"]).to_string(index=False))
        else:
            counts = stats["counts"]
            freqs = stats["frequencies"]
            table = pd.DataFrame(
                {
                    "取值": list(counts.keys()),
                    "频数": list(counts.values()),
                    "频率": [f"{freqs[k]:.2%}" for k in counts],
                },
                columns=["取值", "频数", "频率"],
            )
            print_dataframe(table, max_rows=50)
            print(f"唯一值数量：{stats['unique_count']}")
            print(f"众数：{', '.join(stats['mode']) if stats['mode'] else '无'}")

    def frequency_distribution(self) -> None:
        df = self._require_df()
        col = self._ask_numeric_column("请选择数值字段")
        method = ask_choice(
            "请选择分箱方式",
            [("等宽分箱（按数值区间等宽划分）", "width"), ("等频分箱（每箱记录数大致相等）", "frequency")],
        )
        bins = ask_int("分箱数量", default=10, min_value=1, max_value=100)
        table = analysis.frequency_distribution(df, col, bins, method)
        print_dataframe(table)
        self.history.add("频数分布", f"字段 {col}，{method} 分箱 {bins} 箱", table)

    def correlation_analysis(self) -> None:
        df = self._require_df()
        numeric = self._numeric_columns()
        if len(numeric) < 2:
            raise ValueError("相关性分析至少需要 2 个数值型字段。")
        cols = ask_columns("请选择数值字段（至少 2 个）", numeric, min_count=2)
        method = ask_choice(
            "请选择相关系数方法",
            [("Pearson（线性相关）", "pearson"), ("Spearman（秩相关）", "spearman")],
        )
        corr = analysis.correlation_matrix(df, cols, method)
        print_dataframe(corr.round(4))
        self.history.add("相关系数", f"字段 {', '.join(cols)}，方法={method}", corr)

    # ------------------------------------------------------------------
    # 5. 数据拆分与导出
    # ------------------------------------------------------------------
    def menu_export(self) -> Tuple[str, Optional[str]]:
        items = [
            ("1", "按字段拆分并导出为Excel工作簿（每个取值一个工作表）"),
            ("2", "按字段拆分并导出为独立Excel文件"),
            ("3", "按字段拆分并批量导出为CSV文件"),
            ("4", "导出当前数据（.xlsx 或 .csv）"),
        ]
        actions = {
            "1": self.export_split_workbook,
            "2": self.export_split_excel_files,
            "3": self.export_split_csv,
            "4": self.export_current,
        }
        return self._run_menu("数据拆分与导出", items, actions)

    def _prepare_split(self) -> Tuple[Dict[str, pd.DataFrame], Optional[Callable[[pd.DataFrame], pd.DataFrame]]]:
        df = self._require_df()
        col = ask_column("请选择拆分字段（分类字段）", list(df.columns))
        groups = exporter.split_by_field(df, col)
        print_info(f"按字段 {col} 共拆分为 {len(groups)} 组：{', '.join(groups.keys())}")
        return groups, self._ask_formatter()

    def export_split_workbook(self) -> None:
        groups, fmt = self._prepare_split()
        path = clean_path(ask_text("请输入输出Excel文件路径", default="split_output.xlsx"))
        if not path.lower().endswith(".xlsx"):
            path += ".xlsx"
        mapping = exporter.export_to_excel_workbook(groups, path, fmt)
        for original, sheet in mapping.items():
            print(f"  {original} -> 工作表 {sheet}")
        abs_path = os.path.abspath(path)
        print_info(f"已导出到工作簿：{abs_path}")
        self.history.add("数据拆分导出", f"导出工作簿 {abs_path}，共 {len(groups)} 个工作表")

    def export_split_excel_files(self) -> None:
        groups, fmt = self._prepare_split()
        directory = clean_path(ask_text("请输入输出目录", default="output_excel"))
        paths = exporter.export_to_excel_files(groups, directory, fmt)
        for p in paths:
            print(f"  已生成：{p}")
        print_info(f"共导出 {len(paths)} 个 Excel 文件。")
        self.history.add("数据拆分导出", f"导出 {len(paths)} 个Excel文件到 {directory}")

    def export_split_csv(self) -> None:
        groups, fmt = self._prepare_split()
        directory = clean_path(ask_text("请输入输出目录", default="output_csv"))
        paths = exporter.export_to_csv_files(groups, directory, "utf-8-sig", fmt)
        for p in paths:
            print(f"  已生成：{p}")
        print_info(f"共导出 {len(paths)} 个 CSV 文件（编码 UTF-8 with BOM）。")
        self.history.add("数据拆分导出", f"导出 {len(paths)} 个CSV文件到 {directory}")

    def export_current(self) -> None:
        df = self._require_df()
        path = clean_path(ask_text("请输入输出文件路径（.xlsx 或 .csv）", default="output.xlsx"))
        fmt = self._ask_formatter()
        abs_path = exporter.export_dataframe(df, path, fmt)
        print_info(f"已导出到：{abs_path}")
        self.history.add("导出当前数据", f"导出到 {abs_path}")

    # ------------------------------------------------------------------
    # 6. 操作历史
    # ------------------------------------------------------------------
    def menu_history(self) -> Tuple[str, Optional[str]]:
        items = [
            ("1", "查看操作历史"),
            ("2", "查看某条历史结果"),
            ("3", "保存某条历史结果到文件"),
            ("4", "从文件加载结果到历史"),
            ("5", "保存操作日志（JSON）"),
            ("6", "加载操作日志（JSON）"),
        ]
        actions = {
            "1": self.show_history,
            "2": self.view_history_record,
            "3": self.save_history_record,
            "4": self.load_history_result,
            "5": self.save_history_log,
            "6": self.load_history_log,
        }
        return self._run_menu("操作历史", items, actions)

    def show_history(self) -> None:
        records = self.history.list_records()
        if not records:
            print_info("暂无操作历史记录。")
            return
        table = pd.DataFrame(records)
        table = table.rename(
            columns={
                "id": "编号",
                "time": "时间",
                "operation": "操作",
                "description": "说明",
                "has_result": "含结果数据",
            }
        )
        table["含结果数据"] = table["含结果数据"].map(lambda v: "是" if v else "否")
        print_dataframe(table[["编号", "时间", "操作", "说明", "含结果数据"]])

    def view_history_record(self) -> None:
        rid = ask_int("请输入历史编号", min_value=1)
        rec = self.history.get(rid)
        print_info(f"[{rec['id']}] {rec['time']}  {rec['operation']}：{rec['description']}")
        if rec["result"] is None:
            print_info("该记录没有结果数据。")
        else:
            print_dataframe(rec["result"], self.preview_rows)

    def save_history_record(self) -> None:
        rid = ask_int("请输入要保存的历史编号", min_value=1)
        path = clean_path(ask_text("请输入保存路径（.xlsx 或 .csv）", default=f"history_{rid}.xlsx"))
        saved = self.history.save_result(rid, path)
        print_info(f"历史结果已保存到：{saved}")

    def load_history_result(self) -> None:
        path = clean_path(ask_text("请输入结果文件路径（.xlsx 或 .csv）"))
        rid = self.history.load_result(path)
        print_info(f"结果已加载，新的历史编号为：{rid}")

    def save_history_log(self) -> None:
        path = clean_path(ask_text("请输入日志保存路径（.json）", default="history_log.json"))
        saved = self.history.save_log(path)
        print_info(f"操作日志已保存到：{saved}")

    def load_history_log(self) -> None:
        path = clean_path(ask_text("请输入日志文件路径（.json）"))
        count = self.history.load_log(path)
        print_info(f"已加载 {count} 条操作日志记录。")


def main() -> None:
    app = App()
    try:
        app.run()
    except (EOFError, KeyboardInterrupt):
        print()
        print_info("检测到输入中断，程序已退出。")


if __name__ == "__main__":
    main()
