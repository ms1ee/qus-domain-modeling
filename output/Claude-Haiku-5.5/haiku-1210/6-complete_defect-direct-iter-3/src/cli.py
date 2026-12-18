"""Interactive command-line interface with menus, validation and global navigation."""

from __future__ import annotations

import os
import re
from datetime import datetime

import pandas as pd

from src import analysis, data_import, data_processor, exporter
from src.state import Session, format_result

GLOBAL_HINT = "全局命令：:m 主菜单  :s 切换功能  :h 历史记录  :q 退出程序"

DELIMITERS = [
    ("逗号 ,", ","),
    ("分号 ;", ";"),
    ("竖线 |", "|"),
    ("空格", " "),
    ("换行", "\n"),
    ("制表符", "\t"),
]
QUOTE_OPTIONS = [("不加标记", "none"), ("单引号 '", "single"), ("双引号 \"", "double")]
DATE_FORMATS = ["%Y-%m-%d", "%Y/%m/%d", "%Y年%m月%d日", "%Y%m%d", "%Y-%m-%d %H:%M:%S"]
STRING_OPTIONS = [
    ("转大写", "upper"),
    ("转小写", "lower"),
    ("首字母大写", "title"),
    ("去除首尾空格", "trim"),
    ("去除所有空格", "remove_spaces"),
    ("过滤特殊字符", "remove_special"),
]
FILL_OPTIONS = [
    ("均值填充（数值）", "mean"),
    ("中位数填充（数值）", "median"),
    ("众数填充", "mode"),
    ("填充为0（数值）", "zero"),
    ("前向填充", "ffill"),
    ("后向填充", "bfill"),
]
OUTLIER_OPTIONS = [
    ("标记异常值（新增标记列）", "mark"),
    ("截尾替换为上下限", "clip"),
    ("替换为缺失值", "nan"),
]
NUMERIC_FORMAT_OPTIONS = [
    ("保留指定小数位数", "decimal"),
    ("百分比格式", "percent"),
    ("科学计数法", "scientific"),
]
BIN_OPTIONS = [("等宽分箱", "width"), ("等频分箱", "frequency")]
CORR_OPTIONS = [("Pearson 相关系数", "pearson"), ("Spearman 秩相关系数", "spearman")]
SPLIT_OPTIONS = [
    ("单个工作簿，每个分类一个工作表", "sheets"),
    ("每个分类输出一个独立Excel文件", "files"),
]


class NavigateTo(Exception):
    """Raised by global commands to switch menus."""

    def __init__(self, target: str):
        super().__init__(target)
        self.target = target


class Cancelled(Exception):
    """Raised when the user cancels the current operation."""


class CLI:
    CATEGORIES = [
        ("import", "数据导入"),
        ("format", "数据格式操作"),
        ("clean", "数据内容清洗"),
        ("analysis", "统计分析"),
        ("export", "数据拆分与导出"),
        ("history", "历史记录管理"),
    ]

    def __init__(self):
        self.session = Session()
        pd.set_option("display.width", 200)
        pd.set_option("display.max_columns", 30)
        pd.set_option("display.max_colwidth", 40)
        self.handlers = {
            "import": self.menu_import,
            "format": self.menu_format,
            "clean": self.menu_clean,
            "analysis": self.menu_analysis,
            "export": self.menu_export,
            "history": self.menu_history,
        }

    # ------------------------------------------------------------ core loop

    def run(self) -> None:
        print("=" * 60)
        print("命令行数据预处理与分析工具")
        print(GLOBAL_HINT)
        print("=" * 60)
        target = "main"
        while True:
            try:
                if target == "main":
                    target = self.main_menu()
                elif target == "switch":
                    target = self.pick_category()
                elif target == "quit":
                    break
                else:
                    self.handlers[target]()
                    target = "main"
            except NavigateTo as nav:
                target = nav.target
            except (EOFError, KeyboardInterrupt):
                print()
                break
        print("感谢使用，再见！")

    def main_menu(self) -> str:
        labels = [label for _, label in self.CATEGORIES]
        idx = self.choose("主菜单", labels, back_label="退出程序")
        if idx == 0:
            return "quit"
        return self.CATEGORIES[idx - 1][0]

    def pick_category(self) -> str:
        labels = [label for _, label in self.CATEGORIES]
        idx = self.choose("切换功能", labels, back_label="取消")
        if idx == 0:
            return "main"
        return self.CATEGORIES[idx - 1][0]

    def menu_loop(self, title: str, actions: list[tuple[str, callable]]) -> None:
        labels = [label for label, _ in actions]
        while True:
            idx = self.choose(title, labels)
            if idx == 0:
                return
            try:
                actions[idx - 1][1]()
            except Cancelled:
                print("已取消本次操作。")
            except (NavigateTo, EOFError, KeyboardInterrupt):
                raise
            except Exception as exc:  # noqa: BLE001 - report any error in Chinese
                print(f"操作失败：{exc}")

    # ------------------------------------------------------------ input helpers

    def ask(self, prompt: str, allow_empty: bool = False) -> str:
        while True:
            raw = input(prompt).strip()
            low = raw.lower()
            if low == ":m":
                raise NavigateTo("main")
            if low == ":s":
                raise NavigateTo("switch")
            if low == ":q":
                raise NavigateTo("quit")
            if low == ":h":
                self.menu_history()
                continue
            if raw == "" and not allow_empty:
                print("输入不能为空，请重新输入。")
                continue
            return raw

    def choose(self, title: str, labels: list[str], back_label: str = "返回上级") -> int:
        print(f"\n---- {title} ----")
        for i, label in enumerate(labels, 1):
            print(f"  {i}. {label}")
        print(f"  0. {back_label}")
        while True:
            raw = self.ask("请输入功能编号：")
            if raw.isdigit() and int(raw) <= len(labels):
                return int(raw)
            print(f"输入无效，请输入 0 至 {len(labels)} 之间的编号。")

    def pick(self, title: str, options: list[tuple[str, object]]):
        idx = self.choose(title, [label for label, _ in options], back_label="取消")
        if idx == 0:
            raise Cancelled()
        return options[idx - 1][1]

    def ask_int(self, prompt: str, min_v: int, max_v: int, default: int | None = None) -> int:
        hint = f"（默认 {default}）" if default is not None else ""
        while True:
            raw = self.ask(f"{prompt}{hint}：", allow_empty=default is not None)
            if raw == "" and default is not None:
                return default
            try:
                value = int(raw)
            except ValueError:
                print("输入无效，请输入整数。")
                continue
            if value < min_v or value > max_v:
                print(f"输入无效，请输入 {min_v} 至 {max_v} 之间的整数。")
                continue
            return value

    def ask_yes_no(self, prompt: str) -> bool:
        while True:
            raw = self.ask(f"{prompt} (y/n)：").lower()
            if raw in ("y", "yes", "是"):
                return True
            if raw in ("n", "no", "否"):
                return False
            print("输入无效，请输入 y 或 n。")

    def require_df(self) -> pd.DataFrame:
        df = self.session.df
        if df is None:
            raise ValueError("尚未加载数据，请先在“数据导入”中导入Excel文件。")
        return df

    @staticmethod
    def resolve_columns(df: pd.DataFrame, text: str, numeric: bool = False) -> list:
        cols = list(df.columns)
        result = []
        for token in re.split(r"[,，]", text):
            token = token.strip()
            if not token:
                continue
            named = [c for c in cols if str(c) == token]
            if named:
                col = named[0]
            elif token.isdigit():
                idx = int(token)
                if not 1 <= idx <= len(cols):
                    raise ValueError(f"编号 {idx} 超出范围。")
                col = cols[idx - 1]
            else:
                raise ValueError(f"字段“{token}”不存在。")
            if numeric and not analysis.is_numeric_series(df[col]):
                raise ValueError(f"字段“{col}”不是数值字段。")
            if col not in result:
                result.append(col)
        if not result:
            raise ValueError("未选择任何字段。")
        return result

    def pick_columns(self, df: pd.DataFrame, prompt: str, numeric: bool = False,
                     multi: bool = False):
        print("可选字段：")
        for i, col in enumerate(df.columns, 1):
            if numeric and not analysis.is_numeric_series(df[col]):
                continue
            type_label = data_import.TYPE_LABELS[data_import.infer_column_type(df[col])]
            print(f"  {i}. {col}  [{type_label}]")
        hint = "可输入编号或字段名，多个字段用逗号分隔" if multi else "可输入编号或字段名"
        while True:
            raw = self.ask(f"{prompt}（{hint}）：")
            try:
                cols = self.resolve_columns(df, raw, numeric)
            except ValueError as exc:
                print(f"输入无效：{exc}")
                continue
            if not multi and len(cols) != 1:
                print("只能选择一个字段。")
                continue
            return cols if multi else cols[0]

    def choose_date_format(self) -> str:
        options = [(f"{fmt}（示例：{datetime.now().strftime(fmt)}）", fmt) for fmt in DATE_FORMATS]
        options.append(("自定义格式", None))
        fmt = self.pick("请选择目标日期格式", options)
        if fmt is None:
            fmt = self.ask("请输入自定义日期格式（如 %Y-%m-%d）：")
        data_processor.validate_date_format(fmt)
        return fmt

    def record(self, operation: str, summary: str, result=None) -> None:
        self.session.add_history(operation, summary, format_result(result))

    @staticmethod
    def _fmt_value(value) -> str:
        if value is None:
            return "无"
        if isinstance(value, float):
            return f"{value:.4f}"
        return str(value)

    # ------------------------------------------------------------ 2.1 data import

    def menu_import(self) -> None:
        self.menu_loop("数据导入", [
            ("选择Excel文件并导入工作表（支持多选）", self.import_file),
            ("切换当前工作表", self.switch_sheet),
            ("查看数据元数据（字段、类型、缺失比例）", self.show_metadata),
            ("数据预览", self.preview),
            ("重新加载当前工作表的原始数据", self.reload_original),
        ])

    def import_file(self) -> None:
        path = data_import.validate_excel_path(self.ask("请输入Excel文件路径（.xlsx/.xls）："))
        names = data_import.list_sheet_names(path)
        print(f"共发现 {len(names)} 个工作表：")
        for i, name in enumerate(names, 1):
            print(f"  {i}. {name}")
        print("选择方式：输入编号或名称；多个用逗号分隔；输入 all 导入全部。")
        raw = self.ask("请选择要导入的工作表：")
        if raw.lower() == "all":
            selected = list(names)
        else:
            selected = []
            for token in re.split(r"[,，]", raw):
                token = token.strip()
                if not token:
                    continue
                if token in names:
                    name = token
                elif token.isdigit() and 1 <= int(token) <= len(names):
                    name = names[int(token) - 1]
                else:
                    raise ValueError(f"工作表“{token}”不存在。")
                if name not in selected:
                    selected.append(name)
            if not selected:
                raise ValueError("未选择任何工作表。")
        self.session.load_sheets(path, selected)
        summary_lines = []
        for name in selected:
            df = self.session.working[name]
            summary_lines.append(f"{name}: {len(df)} 行 × {len(df.columns)} 列")
        print("导入成功：")
        for line in summary_lines:
            print(f"  {line}")
        print(f"当前工作表：{self.session.current_sheet}")
        self.record("数据导入", f"文件 {os.path.basename(path)}，工作表 {', '.join(selected)}",
                    "\n".join(summary_lines))

    def switch_sheet(self) -> None:
        names = list(self.session.working.keys())
        if not names:
            raise ValueError("尚未导入任何工作表。")
        options = [(name, name) for name in names]
        self.session.current_sheet = self.pick("请选择当前工作表", options)
        print(f"已切换到工作表：{self.session.current_sheet}")

    def show_metadata(self) -> None:
        df = self.require_df()
        meta = data_import.get_metadata(df)
        print(f"工作表：{self.session.current_sheet}  （{len(df)} 行，{len(df.columns)} 列）")
        print(meta.to_string(index=False))
        self.record("元数据解析", f"工作表 {self.session.current_sheet}", meta)

    def preview(self) -> None:
        df = self.require_df()
        n = self.ask_int("请输入预览行数（1-1000）", 1, 1000, default=10)
        head = data_import.preview(df, n)
        print(head.to_string())
        self.record("数据预览", f"工作表 {self.session.current_sheet}，前 {n} 行", head)

    def reload_original(self) -> None:
        self.require_df()
        if self.ask_yes_no("确认将当前工作表恢复为原始数据（已做的修改将丢失）"):
            self.session.reload_current()
            print("已恢复原始数据。")

    # ------------------------------------------------------------ 2.2 format operations

    def menu_format(self) -> None:
        self.menu_loop("数据格式操作", [
            ("行转列（按关键字段聚合值）", self.action_row_to_column),
            ("列转行（逐行合并为文本，支持文本标记）", self.action_column_to_row),
            ("枚举值替换（使用映射表）", self.action_enum_replace),
            ("数值格式化（小数位/百分比/科学计数法）", self.action_numeric_format),
            ("日期标准化", self.action_date_standardize),
            ("字符串处理（大小写/空格/特殊字符）", self.action_string_process),
            ("配置导出时应用的格式化规则", self.action_format_config),
            ("查看当前格式化规则", self.show_format_config),
        ])

    def action_row_to_column(self) -> None:
        df = self.require_df()
        keys = self.pick_columns(df, "请选择聚合关键字段（分组依据）", multi=True)
        value_col = self.pick_columns(df, "请选择需要聚合的值字段")
        if value_col in keys:
            raise ValueError("值字段不能与关键字段相同。")
        delimiter = self.pick("请选择值之间的分隔符", DELIMITERS)
        prefix = self.ask("请输入前缀文本（可留空）：", allow_empty=True)
        suffix = self.ask("请输入后缀文本（可留空）：", allow_empty=True)
        quote = self.pick("请选择文本标记方式", QUOTE_OPTIONS)
        result = data_processor.row_to_column(df, keys, value_col, delimiter=delimiter,
                                              prefix=prefix, suffix=suffix, quote=quote)
        self.session.set_df(result)
        print(f"行转列完成：{len(df)} 行 → {len(result)} 行")
        print(result.head(20).to_string())
        self.record("行转列", f"关键字段 {keys}，值字段 {value_col}", result)

    def action_column_to_row(self) -> None:
        df = self.require_df()
        cols = self.pick_columns(df, "请选择需要转换的字段", multi=True)
        delimiter = self.pick("请选择字段之间的分隔符", DELIMITERS)
        connector = self.ask("请输入字段名与值之间的连接符（默认 :，直接回车使用默认）：",
                             allow_empty=True) or ":"
        include_names = self.ask_yes_no("是否在每个值前加入字段名")
        prefix = self.ask("请输入前缀文本（可留空）：", allow_empty=True)
        suffix = self.ask("请输入后缀文本（可留空）：", allow_empty=True)
        quote = self.pick("请选择文本标记方式", QUOTE_OPTIONS)
        result = data_processor.column_to_row(
            df, cols, delimiter=delimiter, connector=connector, prefix=prefix,
            suffix=suffix, quote=quote, include_field_names=include_names)
        self.session.set_df(result)
        print(f"列转行（逐行合并）完成，共 {len(result)} 行。")
        print(result.head(20).to_string())
        self.record("列转行", f"字段 {cols}", result)

    def action_enum_replace(self) -> None:
        df = self.require_df()
        col = self.pick_columns(df, "请选择需要替换枚举值的字段")
        path = self.ask("请输入映射表文件路径（.xlsx/.xls/.csv，前两列为 原值、新值）：").strip('"')
        if not os.path.isfile(path):
            raise ValueError(f"映射表文件不存在：{path}")
        mapping = data_processor.load_mapping_file(path)
        if not mapping:
            raise ValueError("映射表中没有有效的映射规则。")
        result = data_processor.replace_enum_values(df, col, mapping)
        changed = int((df[col].astype(str) != result[col].astype(str)).sum())
        self.session.set_df(result)
        print(f"枚举值替换完成：映射规则 {len(mapping)} 条，共替换 {changed} 个值。")
        self.record("枚举值替换", f"字段 {col}，映射规则 {len(mapping)} 条，替换 {changed} 个值")

    def action_numeric_format(self) -> None:
        df = self.require_df()
        col = self.pick_columns(df, "请选择数值字段", numeric=True)
        mode = self.pick("请选择数值格式类型", NUMERIC_FORMAT_OPTIONS)
        decimals = self.ask_int("请输入小数位数（0-10）", 0, 10, default=2)
        result = data_processor.format_numeric(df, col, decimals, mode)
        self.session.set_df(result)
        print("数值格式化完成：")
        print(result[[col]].head(20).to_string())
        self.record("数值格式化", f"字段 {col}，模式 {mode}，小数位 {decimals}", result[[col]].head(20))

    def action_date_standardize(self) -> None:
        df = self.require_df()
        col = self.pick_columns(df, "请选择日期字段")
        fmt = self.choose_date_format()
        result = data_processor.standardize_dates(df, col, fmt)
        invalid = int(df[col].notna().sum() - result[col].notna().sum())
        self.session.set_df(result)
        message = f"日期标准化完成（格式 {fmt}）"
        if invalid > 0:
            message += f"，{invalid} 个无法识别的日期已置为缺失"
        print(message)
        print(result[[col]].head(20).to_string())
        self.record("日期标准化", f"字段 {col}，格式 {fmt}", result[[col]].head(20))

    def action_string_process(self) -> None:
        df = self.require_df()
        col = self.pick_columns(df, "请选择需要处理的字段")
        mode = self.pick("请选择字符串处理方式", STRING_OPTIONS)
        result = data_processor.process_strings(df, col, mode)
        self.session.set_df(result)
        print("字符串处理完成：")
        print(result[[col]].head(20).to_string())
        self.record("字符串处理", f"字段 {col}，模式 {mode}", result[[col]].head(20))

    def action_format_config(self) -> None:
        df = self.require_df()
        config: dict = {}
        if self.ask_yes_no("是否设置数值统一保留的小数位数"):
            config["decimals"] = self.ask_int("请输入小数位数（0-10）", 0, 10, default=2)
        if self.ask_yes_no("是否设置日期字段标准化"):
            config["date_columns"] = self.pick_columns(df, "请选择日期字段（可多选）", multi=True)
            config["date_format"] = self.choose_date_format()
        if self.ask_yes_no("是否设置字符串处理方式"):
            config["string_mode"] = self.pick("请选择字符串处理方式", STRING_OPTIONS)
        self.session.format_config = config
        print("格式化规则已保存，导出时可选择应用。")
        self.show_format_config()

    def show_format_config(self) -> None:
        cfg = self.session.format_config
        if not cfg:
            print("尚未配置格式化规则。")
            return
        print("当前格式化规则：")
        if cfg.get("decimals") is not None:
            print(f"  数值小数位数：{cfg['decimals']}")
        if cfg.get("date_columns"):
            print(f"  日期字段：{', '.join(map(str, cfg['date_columns']))}；格式：{cfg.get('date_format')}")
        if cfg.get("string_mode"):
            labels = {value: label for label, value in STRING_OPTIONS}
            print(f"  字符串处理：{labels.get(cfg['string_mode'], cfg['string_mode'])}")

    # ------------------------------------------------------------ 2.3 cleaning

    def menu_clean(self) -> None:
        self.menu_loop("数据内容清洗", [
            ("缺失值统计（按字段 / 按记录）", self.action_missing_stats),
            ("删除缺失值", self.action_drop_missing),
            ("缺失值填充", self.action_fill_missing),
            ("IQR异常值检测", self.action_detect_outliers),
            ("异常值处理（标记 / 截尾 / 置为缺失）", self.action_handle_outliers),
            ("Z-score标准化", self.action_zscore),
        ])

    def action_missing_stats(self) -> None:
        df = self.require_df()
        field_table, record_table = analysis.missing_statistics(df)
        print("按字段统计：")
        print(field_table.to_string(index=False))
        print("\n按记录统计：")
        print(record_table.to_string(index=False))
        self.record("缺失值统计", f"工作表 {self.session.current_sheet}", field_table)

    def action_drop_missing(self) -> None:
        df = self.require_df()
        scope = self.pick("请选择删除范围", [("任一字段存在缺失的记录", "all"),
                                             ("仅针对指定字段", "some")])
        cols = None if scope == "all" else self.pick_columns(df, "请选择字段（可多选）", multi=True)
        result = data_processor.drop_missing_rows(df, cols)
        removed = len(df) - len(result)
        self.session.set_df(result)
        print(f"删除完成：删除 {removed} 条记录，剩余 {len(result)} 条。")
        self.record("删除缺失值", f"范围 {cols or '所有字段'}，删除 {removed} 条")

    def action_fill_missing(self) -> None:
        df = self.require_df()
        col = self.pick_columns(df, "请选择需要填充的字段")
        before = int(df[col].isna().sum())
        if before == 0:
            print("该字段没有缺失值，无需填充。")
            return
        method = self.pick("请选择填充方式", FILL_OPTIONS)
        result = data_processor.handle_missing_values_fill(df, col, method)
        after = int(result[col].isna().sum())
        self.session.set_df(result)
        print(f"填充完成：缺失值由 {before} 个减少为 {after} 个。")
        self.record("缺失值填充", f"字段 {col}，方式 {method}，填充 {before - after} 个")

    def action_detect_outliers(self) -> None:
        df = self.require_df()
        col = self.pick_columns(df, "请选择数值字段", numeric=True)
        summary = analysis.iqr_summary(df, col)
        outliers = analysis.detect_outliers_iqr(df, col)
        print(f"Q1={summary['q1']:.4f}  Q3={summary['q3']:.4f}  IQR={summary['iqr']:.4f}")
        print(f"异常值下界={summary['lower']:.4f}  上界={summary['upper']:.4f}")
        ratio = len(outliers) / len(df) * 100 if len(df) else 0.0
        print(f"检测到异常值 {len(outliers)} 条（占比 {ratio:.2f}%）")
        if not outliers.empty:
            print(outliers.head(50).to_string())
        self.record("IQR异常值检测", f"字段 {col}，异常值 {len(outliers)} 条", outliers)

    def action_handle_outliers(self) -> None:
        df = self.require_df()
        col = self.pick_columns(df, "请选择数值字段", numeric=True)
        action = self.pick("请选择异常值处理方式", OUTLIER_OPTIONS)
        count = len(analysis.detect_outliers_iqr(df, col))
        result = data_processor.handle_outliers(df, col, action)
        self.session.set_df(result)
        print(f"异常值处理完成：共 {count} 个异常值，处理方式 {action}。")
        print(result.head(20).to_string())
        self.record("异常值处理", f"字段 {col}，方式 {action}，异常值 {count} 个")

    def action_zscore(self) -> None:
        df = self.require_df()
        col = self.pick_columns(df, "请选择数值字段", numeric=True)
        default_name = f"{col}_zscore"
        name = self.ask(f"请输入Z-score新字段名（默认 {default_name}）：", allow_empty=True) or default_name
        result = data_processor.zscore_normalize(df, col, name)
        self.session.set_df(result)
        print(f"Z-score标准化完成，新增字段：{name}")
        print(result[[col, name]].head(20).to_string())
        self.record("Z-score标准化", f"字段 {col}，新字段 {name}", result[[col, name]].head(20))

    # ------------------------------------------------------------ 2.4 statistics

    def menu_analysis(self) -> None:
        self.menu_loop("统计分析", [
            ("描述性统计（数值 / 分类字段）", self.action_descriptive),
            ("频数分布（等宽 / 等频分箱）", self.action_distribution),
            ("相关系数矩阵（Pearson / Spearman）", self.action_correlation),
        ])

    def action_descriptive(self) -> None:
        df = self.require_df()
        col = self.pick_columns(df, "请选择需要统计的字段")
        stats = analysis.get_descriptive_stats(df, col)
        print(f"字段：{col}")
        if "counts" in stats:
            print(f"唯一值数量：{stats['unique_count']}")
            print(f"众数：{self._fmt_value(stats['mode'])}")
            table = pd.DataFrame({
                "取值": [str(k) for k in stats["counts"].keys()],
                "频数": list(stats["counts"].values()),
                "频率(%)": [round(v * 100, 2) for v in stats["frequencies"].values()],
            })
            print(table.to_string(index=False))
        else:
            print(f"均值：{self._fmt_value(stats['mean'])}")
            print(f"中位数：{self._fmt_value(stats['median'])}")
            print(f"标准差：{self._fmt_value(stats['std'])}")
            print(f"极差：{self._fmt_value(stats['range'])}")
            print(f"25%分位数：{self._fmt_value(stats['quartiles']['25%'])}")
            print(f"75%分位数：{self._fmt_value(stats['quartiles']['75%'])}")
        self.record("描述性统计", f"字段 {col}", stats)

    def action_distribution(self) -> None:
        df = self.require_df()
        col = self.pick_columns(df, "请选择数值字段", numeric=True)
        method = self.pick("请选择分箱方式", BIN_OPTIONS)
        bins = self.ask_int("请输入分箱数量（2-100）", 2, 100, default=10)
        table = analysis.frequency_distribution(df, col, bins=bins, method=method)
        print(table.to_string(index=False))
        self.record("频数分布", f"字段 {col}，方式 {method}，分箱 {bins}", table)

    def action_correlation(self) -> None:
        df = self.require_df()
        cols = self.pick_columns(df, "请选择至少两个数值字段", numeric=True, multi=True)
        if len(cols) < 2:
            raise ValueError("至少需要选择两个数值字段。")
        method = self.pick("请选择相关系数方法", CORR_OPTIONS)
        corr = analysis.correlation_matrix(df, cols, method)
        print(corr.to_string())
        self.record("相关系数矩阵", f"字段 {cols}，方法 {method}", corr)

    # ------------------------------------------------------------ 2.5 split & export

    def menu_export(self) -> None:
        self.menu_loop("数据拆分与导出", [
            ("按分类字段拆分并导出Excel", self.action_split_export),
            ("导出当前工作数据为Excel", self.action_save_current),
        ])

    def action_split_export(self) -> None:
        df = self.require_df()
        col = self.pick_columns(df, "请选择用于拆分的分类字段")
        mode = self.pick("请选择导出方式", SPLIT_OPTIONS)
        config = None
        if self.session.format_config and self.ask_yes_no("是否应用已配置的格式化规则"):
            config = self.session.format_config
        if mode == "sheets":
            path = self.ask("请输入输出Excel文件路径（默认 split_output.xlsx）：",
                            allow_empty=True) or "split_output.xlsx"
            if not path.lower().endswith(".xlsx"):
                path += ".xlsx"
            if os.path.exists(path) and not self.ask_yes_no(f"文件“{path}”已存在，是否覆盖"):
                raise Cancelled()
        else:
            path = self.ask("请输入输出目录（默认 split_output）：", allow_empty=True) or "split_output"
        results = exporter.export_split(df, col, path, mode=mode, format_config=config)
        print(f"拆分导出完成，共 {len(results)} 个分类：")
        for item in results:
            note = "（名称已按Excel规则调整）" if item["renamed"] else ""
            print(f"  {item['category']} -> {item['location']} {note}")
        self.record("数据拆分导出", f"字段 {col}，方式 {mode}，分类 {len(results)} 个",
                    pd.DataFrame(results)[["category", "location"]])

    def action_save_current(self) -> None:
        df = self.require_df()
        path = self.ask("请输入保存路径（默认 output.xlsx）：", allow_empty=True) or "output.xlsx"
        saved = exporter.save_dataframe(df, path, sheet_name=self.session.current_sheet or "数据")
        print(f"已保存到：{saved}")
        self.record("导出当前数据", f"保存到 {saved}")

    # ------------------------------------------------------------ 2.6 history

    def menu_history(self) -> None:
        self.menu_loop("历史记录管理", [
            ("查看历史记录列表（可查看详细结果）", self.action_show_history),
            ("保存历史记录到JSON文件", self.action_save_history),
            ("加载历史记录（JSON文件，追加到当前列表）", self.action_load_history),
            ("清空历史记录", self.action_clear_history),
        ])

    def action_show_history(self) -> None:
        entries = self.session.history
        if not entries:
            print("暂无历史记录。")
            return
        table = pd.DataFrame([
            {"编号": e["id"], "时间": e["time"], "操作": e["operation"], "摘要": e["summary"]}
            for e in entries
        ])
        print(table.to_string(index=False))
        raw = self.ask("输入编号查看详细结果（直接回车跳过）：", allow_empty=True)
        if not raw:
            return
        if not raw.isdigit():
            raise ValueError("请输入有效的记录编号。")
        match = [e for e in entries if e["id"] == int(raw)]
        if not match:
            raise ValueError("未找到该编号的历史记录。")
        entry = match[0]
        print(f"--- 记录 {entry['id']}：{entry['operation']}（{entry['time']}）---")
        print(entry["result"] or "（无结果内容）")

    def action_save_history(self) -> None:
        if not self.session.history:
            raise ValueError("当前没有可保存的历史记录。")
        path = self.ask("请输入保存路径（默认 history.json）：", allow_empty=True) or "history.json"
        saved = self.session.save_history(path)
        print(f"已保存 {len(self.session.history)} 条历史记录到：{os.path.abspath(saved)}")

    def action_load_history(self) -> None:
        path = self.ask("请输入历史记录文件路径（JSON）：").strip('"')
        if not os.path.isfile(path):
            raise ValueError(f"文件不存在：{path}")
        count = self.session.load_history(path)
        print(f"已加载 {count} 条历史记录，当前共 {len(self.session.history)} 条。")

    def action_clear_history(self) -> None:
        if not self.session.history:
            print("历史记录已为空。")
            return
        if self.ask_yes_no("确认清空全部历史记录"):
            self.session.clear_history()
            print("历史记录已清空。")
