"""命令行交互界面：菜单系统、输入校验、功能调度与状态管理。"""

import functools
import math
import os
import re
from datetime import datetime

import pandas as pd

import analysis
import data_io
import data_processor as dp
import splitter
from history import HistoryManager

OUTPUT_DIR = "output"
PAGE_ROWS = 10

MAIN_MENU = [
    ("数据导入", "import"),
    ("数据格式操作", "format"),
    ("数据内容清洗", "clean"),
    ("统计分析", "stats"),
    ("数据拆分与导出", "export"),
    ("操作历史", "history"),
]
FEATURE_KEYS = [key for _, key in MAIN_MENU]
GLOBAL_JUMPS = {"m": "main", "h": "history", "q": "quit"}
GLOBAL_HELP = (
    "全局命令（任意输入提示处可用）：m=返回主菜单  h=操作历史  q=退出程序  "
    "@1~@6=直接跳转（@1数据导入 @2格式操作 @3内容清洗 @4统计分析 @5拆分导出 @6操作历史）"
)
DELIMITER_OPTIONS = [
    ("自动识别（逗号/分号/空格/Tab）", "auto"),
    ("逗号 ,", "comma"),
    ("分号 ;", "semicolon"),
    ("空格", "space"),
    ("Tab 制表符", "tab"),
]
QUOTE_OPTIONS = [(label, key) for key, label in dp.QUOTE_MODES.items()]
FILL_OPTIONS = [(label, key) for key, label in dp.FILL_METHODS.items()]
STRING_OPTIONS = [
    ("转为大写", "upper"),
    ("转为小写", "lower"),
    ("首字母大写", "title"),
    ("去除首尾空格", "strip"),
    ("去除所有空格", "remove_spaces"),
    ("过滤特殊字符（保留字母、数字、中文、空白）", "filter_special"),
]
DATE_OPTIONS = [
    ("ISO 8601 日期 (YYYY-MM-DD)", "%Y-%m-%d"),
    ("YYYY/MM/DD", "%Y/%m/%d"),
    ("DD/MM/YYYY", "%d/%m/%Y"),
    ("YYYY年MM月DD日", "%Y年%m月%d日"),
    ("自定义格式（strftime语法）", "custom"),
]


class Jump(Exception):
    """用于全局命令的界面跳转。"""

    def __init__(self, target):
        super().__init__(target)
        self.target = target


def guarded(method):
    """捕获操作过程中的业务异常并以中文提示，避免程序退出。"""

    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        try:
            return method(self, *args, **kwargs)
        except (Jump, EOFError, KeyboardInterrupt):
            raise
        except KeyError as exc:
            message = exc.args[0] if exc.args else str(exc)
            print(f"操作失败：{message}")
            return None
        except Exception as exc:
            print(f"操作失败：{exc}")
            return None

    return wrapper


class App:
    def __init__(self):
        self.datasets = {}
        self.source_file = ""
        self.active_sheet = None
        self.df = None
        self.source = ""
        self.preview_rows = 5
        self.format_rules = []
        self.last_result = None
        self.last_result_name = ""
        self.history = HistoryManager(os.path.join(OUTPUT_DIR, "history.json"))
        self.handlers = {
            "import": self.menu_import,
            "format": self.menu_format,
            "clean": self.menu_clean,
            "stats": self.menu_stats,
            "export": self.menu_export,
            "history": self.menu_history,
        }

    # ------------------------------------------------------------------
    # 输入与校验工具
    # ------------------------------------------------------------------
    def ask(self, prompt, allow_empty=False):
        while True:
            raw = input(prompt).strip()
            lowered = raw.lower()
            if lowered in GLOBAL_JUMPS:
                raise Jump(GLOBAL_JUMPS[lowered])
            if lowered.startswith("@"):
                suffix = lowered[1:]
                if suffix.isdigit() and 1 <= int(suffix) <= len(FEATURE_KEYS):
                    raise Jump(FEATURE_KEYS[int(suffix) - 1])
                print(f"无效的功能编号，请输入 @1 至 @{len(FEATURE_KEYS)}。")
                continue
            if raw == "" and not allow_empty:
                print("输入不能为空，请重新输入。")
                continue
            return raw

    def ask_int(self, prompt, default=None, min_value=None, max_value=None):
        while True:
            raw = self.ask(prompt, allow_empty=default is not None)
            if raw == "":
                return default
            try:
                value = int(raw)
            except ValueError:
                print("输入无效，请输入整数。")
                continue
            if min_value is not None and value < min_value:
                print(f"输入值不能小于 {min_value}，请重新输入。")
                continue
            if max_value is not None and value > max_value:
                print(f"输入值不能大于 {max_value}，请重新输入。")
                continue
            return value

    def ask_float(self, prompt, default=None, min_value=None):
        while True:
            raw = self.ask(prompt, allow_empty=default is not None)
            if raw == "":
                return default
            try:
                value = float(raw)
            except ValueError:
                print("输入无效，请输入数字。")
                continue
            if not math.isfinite(value):
                print("输入值必须为有限数字，请重新输入。")
                continue
            if min_value is not None and value < min_value:
                print(f"输入值不能小于 {min_value}，请重新输入。")
                continue
            return value

    def ask_choice(self, prompt, options):
        for i, (label, _) in enumerate(options, 1):
            print(f"  {i}. {label}")
        index = self.ask_int(prompt, min_value=1, max_value=len(options))
        return options[index - 1][1]

    def ask_yes_no(self, prompt):
        while True:
            raw = self.ask(f"{prompt} (y/n)：").lower()
            if raw in ("y", "yes", "是"):
                return True
            if raw in ("n", "no", "否"):
                return False
            print("请输入 y 或 n。")

    def ask_mapping(self):
        while True:
            raw = self.ask("请输入映射，格式：原值=新值；多组用分号隔开（例：男=M;女=F）：")
            mapping = {}
            valid = True
            for pair in raw.split(";"):
                if not pair.strip():
                    continue
                if "=" not in pair:
                    print(f"映射格式错误：“{pair}”，应为 原值=新值。")
                    valid = False
                    break
                old, new = [part.strip() for part in pair.split("=", 1)]
                if old == "":
                    print("原值不能为空。")
                    valid = False
                    break
                mapping[old] = new
            if valid and mapping:
                return mapping
            if valid:
                print("映射内容不能为空。")

    def status_text(self):
        if self.df is None:
            return "当前数据：未导入"
        return f"当前数据：{self.source}（{len(self.df)} 行 × {self.df.shape[1]} 列）"

    def require_data(self):
        if self.df is None:
            print("尚未导入数据，请先进行数据导入。")
            raise Jump("import")
        return self.df

    def show_columns(self, df):
        print("可选字段：")
        for i, column in enumerate(df.columns, 1):
            print(f"  {i}. {column} [{data_io.infer_column_type(df[column])}]")

    def resolve_column(self, df, token):
        for column in df.columns:
            if str(column) == token:
                return column
        if token.isdigit():
            index = int(token)
            if 1 <= index <= len(df.columns):
                return df.columns[index - 1]
        return None

    def pick_columns(self, prompt, multi=False, numeric=False, exclude=None):
        df = self.require_data()
        self.show_columns(df)
        exclude = list(exclude or [])
        while True:
            raw = self.ask(prompt)
            tokens = [t.strip() for t in re.split(r"[,，]", raw) if t.strip()]
            if not tokens:
                print("请输入字段名称或编号。")
                continue
            if not multi and len(tokens) > 1:
                print("此处只能选择一个字段，请重新输入。")
                continue
            chosen = []
            error = None
            for token in tokens:
                column = self.resolve_column(df, token)
                if column is None:
                    error = f"字段不存在：{token}"
                    break
                if column in chosen:
                    continue
                if column in exclude:
                    error = f"字段“{column}”已用于其他参数，请选择其他字段。"
                    break
                if numeric and data_io.infer_column_type(df[column]) != data_io.TYPE_NUMERIC:
                    error = f"字段“{column}”不是数值型字段。"
                    break
                chosen.append(column)
            if error:
                print(error)
                continue
            return chosen if multi else chosen[0]

    def run_submenu(self, title, options, back_label="返回主菜单"):
        while True:
            print(f"\n========== {title} ==========")
            print(self.status_text())
            for i, (label, _) in enumerate(options, 1):
                print(f"  {i}. {label}")
            print(f"  0. {back_label}")
            index = self.ask_int("请选择功能编号：", min_value=0, max_value=len(options))
            if index == 0:
                return
            options[index - 1][1]()

    # ------------------------------------------------------------------
    # 主循环
    # ------------------------------------------------------------------
    def main_menu(self):
        print("\n========== 主菜单 ==========")
        print(self.status_text())
        for i, (label, _) in enumerate(MAIN_MENU, 1):
            print(f"  {i}. {label}")
        print("  0. 退出程序")
        index = self.ask_int("请选择功能编号：", min_value=0, max_value=len(MAIN_MENU))
        if index == 0:
            return "quit"
        return MAIN_MENU[index - 1][1]

    def run(self):
        print("欢迎使用命令行数据预处理与分析工具")
        print(GLOBAL_HELP)
        target = None
        while True:
            try:
                if target is None:
                    target = self.main_menu()
                    if target == "quit":
                        break
                self.handlers[target]()
                target = None
            except Jump as jump:
                if jump.target == "quit":
                    break
                target = None if jump.target == "main" else jump.target
            except (EOFError, KeyboardInterrupt):
                print("\n程序已中断退出。")
                break
        print("感谢使用，再见！")

    # ------------------------------------------------------------------
    # 2.1 数据导入与元数据
    # ------------------------------------------------------------------
    def menu_import(self):
        self.run_submenu("数据导入", [
            ("导入Excel文件（可选择单个或多个工作表）", self.import_file),
            ("查看数据元数据", self.show_metadata),
            ("数据预览", self.show_preview),
            ("切换当前工作表", self.switch_sheet),
        ])

    @guarded
    def import_file(self):
        path = self.ask("请输入Excel文件路径(.xlsx/.xls)：").strip().strip('"').strip("'")
        sheets = data_io.list_sheets(path)
        print(f"该文件共包含 {len(sheets)} 个工作表：")
        for i, name in enumerate(sheets, 1):
            print(f"  {i}. {name}")
        chosen = self.select_sheets(sheets)
        loaded = data_io.load_sheets(path, chosen)
        active = chosen[0]
        if len(chosen) > 1:
            print("已选择多个工作表，请指定当前工作表：")
            active = self.ask_choice("请选择：", [(name, name) for name in chosen])
        self.datasets = loaded
        self.source_file = path
        self.activate_sheet(active)
        self.history.add("数据导入", f"文件：{path}；工作表：{', '.join(chosen)}")
        print(f"导入成功，当前工作表：{active}")
        self.show_metadata()

    def select_sheets(self, sheets):
        while True:
            raw = self.ask("请输入工作表编号或名称（多个用逗号分隔，输入 all 导入全部）：")
            if raw.lower() == "all":
                return list(sheets)
            chosen = []
            valid = True
            for token in re.split(r"[,，]", raw):
                token = token.strip()
                if not token:
                    continue
                if token.isdigit() and 1 <= int(token) <= len(sheets):
                    name = sheets[int(token) - 1]
                elif token in sheets:
                    name = token
                else:
                    print(f"工作表不存在：{token}")
                    valid = False
                    break
                if name not in chosen:
                    chosen.append(name)
            if valid and chosen:
                return chosen
            if valid:
                print("请至少选择一个工作表。")

    def activate_sheet(self, name):
        self.active_sheet = name
        self.df = self.datasets[name].copy()
        self.source = f"{os.path.basename(self.source_file)} / {name}"

    @guarded
    def switch_sheet(self):
        if not self.datasets:
            print("当前没有已导入的工作表，请先导入数据。")
            return
        name = self.ask_choice("请选择要设为当前数据的工作表：",
                               [(n, n) for n in self.datasets])
        self.activate_sheet(name)
        print(f"已切换到工作表：{name}")

    @guarded
    def show_metadata(self):
        df = self.require_data()
        meta = data_io.describe_metadata(df)
        print(f"\n字段数：{df.shape[1]}    记录数：{len(df)}")
        print(meta.to_string(index=False, formatters={"缺失比例": lambda x: f"{x:.2%}"}))

    @guarded
    def show_preview(self):
        df = self.require_data()
        rows = self.ask_int(f"请输入预览行数（默认 {self.preview_rows}，回车使用默认）：",
                            default=self.preview_rows, min_value=1, max_value=1000)
        self.preview_rows = rows
        print(df.head(rows).to_string(index=False))

    # ------------------------------------------------------------------
    # 2.2 数据格式操作
    # ------------------------------------------------------------------
    def menu_format(self):
        self.run_submenu("数据格式操作", [
            ("行列转换", self.menu_transform),
            ("枚举值替换", self.op_enum),
            ("数值格式化", self.op_number),
            ("日期标准化", self.op_date),
            ("字符串处理", self.op_string),
            ("查看/清空导出格式规则", self.manage_rules),
        ])

    def menu_transform(self):
        self.run_submenu("行列转换", [
            ("行转列（聚合键与值字段）", self.op_row_to_column),
            ("列转行（按分隔符逐行展开）", self.op_column_to_row),
        ], back_label="返回上一级")

    @guarded
    def op_row_to_column(self):
        df = self.require_data()
        keys = self.pick_columns("请输入聚合键字段（多个用逗号分隔）：", multi=True)
        value = self.pick_columns("请输入值字段：", exclude=keys)
        mode = self.ask_choice("转换方式：", [
            ("聚合合并（同一键的值用连接符合并为一个单元格）", "merge"),
            ("透视（以某字段取值作为新列名）", "pivot"),
        ])
        connector = self.ask("请输入中间连接符（默认逗号，回车使用默认）：", allow_empty=True) or ","
        prefix = self.ask("请输入前缀文本（可直接回车留空）：", allow_empty=True)
        suffix = self.ask("请输入后缀文本（可直接回车留空）：", allow_empty=True)
        pivot_column = None
        if mode == "pivot":
            pivot_column = self.pick_columns("请输入作为新列名来源的字段：",
                                             exclude=keys + [value])
        result = dp.rows_to_columns(df, keys, value, mode, connector, prefix, suffix, pivot_column)
        detail = f"聚合键={keys}，值字段={value}，方式={mode}，连接符={connector!r}"
        if pivot_column is not None:
            detail += f"，列名字段={pivot_column}"
        self.finish_operation("行转列", result, detail)

    @guarded
    def op_column_to_row(self):
        df = self.require_data()
        column = self.pick_columns("请输入要拆分的字段：")
        delimiter = self.ask_choice("分隔符选择：", DELIMITER_OPTIONS)
        quote = self.ask_choice("文本标记方式：", QUOTE_OPTIONS)
        prefix = self.ask("请输入前缀文本（可直接回车留空）：", allow_empty=True)
        suffix = self.ask("请输入后缀文本（可直接回车留空）：", allow_empty=True)
        result = dp.column_to_rows(df, column, delimiter, prefix, suffix, quote)
        detail = f"字段={column}，分隔符={delimiter}，文本标记={quote}"
        self.finish_operation("列转行", result, detail)

    @guarded
    def op_enum(self):
        df = self.require_data()
        column = self.pick_columns("请输入要替换的字段（名称或编号）：")
        source = self.ask_choice("映射来源：", [
            ("从映射文件读取（csv/xlsx/json）", "file"),
            ("手动输入映射", "manual"),
        ])
        if source == "file":
            path = self.ask("请输入映射文件路径：").strip().strip('"').strip("'")
            mapping = dp.load_mapping_file(path)
        else:
            mapping = self.ask_mapping()
        result = dp.apply_enum_mapping(df, column, mapping)
        rule = {"op": "enum", "column": column, "mapping": mapping}
        self.finish_operation("枚举值替换", result,
                              f"字段={column}，映射条数={len(mapping)}", rule)

    @guarded
    def op_number(self):
        df = self.require_data()
        column = self.pick_columns("请输入要格式化的数值字段：", numeric=True)
        mode = self.ask_choice("格式化方式：", [
            ("小数位保留（四舍五入）", "decimal"),
            ("百分比显示", "percent"),
            ("科学计数法", "scientific"),
        ])
        decimals = self.ask_int("请输入小数位数（0~10，默认2）：", default=2,
                                min_value=0, max_value=10)
        result = dp.format_numeric(df, column, decimals, mode)
        rule = {"op": "number", "column": column, "mode": mode, "decimals": decimals}
        self.finish_operation("数值格式化", result,
                              f"字段={column}，方式={mode}，小数位={decimals}", rule)

    @guarded
    def op_date(self):
        df = self.require_data()
        column = self.pick_columns("请输入日期字段：")
        choice = self.ask_choice("目标日期格式：", DATE_OPTIONS)
        if choice == "custom":
            date_format = self.ask("请输入自定义日期格式（如 %Y%m%d）：")
            try:
                datetime(2000, 1, 1).strftime(date_format)
            except ValueError:
                print("自定义格式无效，请使用合法的 strftime 格式符。")
                return
        else:
            date_format = choice
        result = dp.standardize_dates(df, column, date_format)
        new_missing = int(result[column].isna().sum()) - int(df[column].isna().sum())
        if new_missing > 0:
            print(f"提示：有 {new_missing} 个值无法识别为日期，已置为空值。")
        rule = {"op": "date", "column": column, "date_format": date_format}
        self.finish_operation("日期标准化", result,
                              f"字段={column}，格式={date_format}", rule)

    @guarded
    def op_string(self):
        df = self.require_data()
        column = self.pick_columns("请输入字符串字段：")
        mode = self.ask_choice("字符串处理方式：", STRING_OPTIONS)
        result = dp.process_strings(df, column, mode)
        rule = {"op": "string", "column": column, "mode": mode}
        self.finish_operation("字符串处理", result, f"字段={column}，方式={mode}", rule)

    @guarded
    def manage_rules(self):
        if not self.format_rules:
            print("当前没有已配置的导出格式规则。")
            return
        print("已配置的导出格式规则：")
        for i, rule in enumerate(self.format_rules, 1):
            print(f"  {i}. {dp.describe_rule(rule)}")
        if self.ask_yes_no("是否清空所有导出格式规则"):
            self.format_rules = []
            print("已清空导出格式规则。")

    # ------------------------------------------------------------------
    # 2.3 数据内容清洗
    # ------------------------------------------------------------------
    def menu_clean(self):
        self.run_submenu("数据内容清洗", [
            ("缺失值统计", self.op_missing_stats),
            ("删除缺失值", self.op_delete_missing),
            ("缺失值填充", self.op_fill_missing),
            ("异常值检测（IQR）", self.op_outlier_detect),
            ("异常值处理（标记/替换）", self.op_outlier_handle),
            ("Z-score标准化与异常标记", self.op_zscore),
        ])

    @guarded
    def op_missing_stats(self):
        df = self.require_data()
        field_table, record_table = dp.missing_statistics(df)
        print("\n按字段统计：")
        print(field_table.to_string(index=False,
                                    formatters={"缺失比例": lambda x: f"{x:.2%}"}))
        print("\n按记录统计（每条记录的缺失字段数）：")
        print(record_table.to_string(index=False))
        self.history.add("缺失值统计", f"记录数={len(df)}")

    @guarded
    def op_delete_missing(self):
        df = self.require_data()
        scope = self.ask_choice("删除范围：", [
            ("针对全部字段", "all_fields"),
            ("仅针对指定字段", "fields"),
        ])
        columns = None
        if scope == "fields":
            columns = self.pick_columns("请输入字段（多个用逗号分隔）：", multi=True)
        how = self.ask_choice("删除条件：", [
            ("任一（指定）字段缺失即删除整行", "any"),
            ("全部（指定）字段缺失才删除整行", "all"),
        ])
        result = dp.delete_missing_rows(df, columns, how)
        print(f"删除前 {len(df)} 行，删除后 {len(result)} 行，共删除 {len(df) - len(result)} 行。")
        detail = f"范围={columns or '全部字段'}，条件={how}"
        self.finish_operation("删除缺失值", result, detail)

    @guarded
    def op_fill_missing(self):
        df = self.require_data()
        column = self.pick_columns("请输入要填充的字段：")
        method = self.ask_choice("填充方法：", FILL_OPTIONS)
        before = int(df[column].isna().sum())
        result = dp.handle_missing_values_fill(df, column, method)
        filled = before - int(result[column].isna().sum())
        print(f"共填充 {filled} 个缺失值。")
        self.finish_operation("缺失值填充", result, f"字段={column}，方法={method}")

    @guarded
    def op_outlier_detect(self):
        df = self.require_data()
        column = self.pick_columns("请输入数值字段：", numeric=True)
        lower, upper = analysis.iqr_bounds(df[column])
        outliers = analysis.detect_outliers_iqr(df, column)
        print(f"IQR 正常范围：[{lower:.4f}, {upper:.4f}]")
        print(f"异常值数量：{len(outliers)}（占比 {len(outliers) / len(df):.2%}）" if len(df) else "数据为空")
        if len(outliers):
            print(outliers.head(PAGE_ROWS).to_string(index=False))
        self.finish_operation("异常值检测", outliers, f"字段={column}，异常值数={len(outliers)}",
                              can_replace=False)

    @guarded
    def op_outlier_handle(self):
        df = self.require_data()
        column = self.pick_columns("请输入数值字段：", numeric=True)
        action = self.ask_choice("异常值处理方式：", [
            ("标记异常值（新增异常标记列）", "mark"),
            ("替换异常值", "replace"),
        ])
        replace_method = "clip"
        if action == "replace":
            replace_method = self.ask_choice("替换方式：", [
                ("截断至IQR边界（Winsorize）", "clip"),
                ("替换为中位数", "median"),
                ("替换为空值", "nan"),
            ])
        result = dp.handle_outliers(df, column, action, replace_method)
        if action == "mark":
            flagged = int(result[f"{column}_异常标记"].sum())
            print(f"已标记异常值 {flagged} 条。")
        self.finish_operation("异常值处理", result,
                              f"字段={column}，方式={action}，替换方法={replace_method}")

    @guarded
    def op_zscore(self):
        df = self.require_data()
        column = self.pick_columns("请输入数值字段：", numeric=True)
        threshold = self.ask_float("请输入Z-score异常阈值（默认 3.0）：", default=3.0, min_value=0.1)
        result = dp.zscore_normalize(df, column, threshold)
        flagged = int(result[f"{column}_Z异常"].sum())
        print(f"Z-score 阈值 {threshold}，异常记录 {flagged} 条。")
        self.finish_operation("Z-score标准化", result,
                              f"字段={column}，阈值={threshold}", can_replace=True)

    # ------------------------------------------------------------------
    # 2.4 统计分析
    # ------------------------------------------------------------------
    def menu_stats(self):
        self.run_submenu("统计分析", [
            ("描述统计（数值/分类字段）", self.op_describe),
            ("数值字段频数分布", self.op_distribution),
            ("字段相关系数分析", self.op_correlation),
        ])

    @guarded
    def op_describe(self):
        df = self.require_data()
        column = self.pick_columns("请输入要分析的字段：")
        stats = analysis.get_descriptive_stats(df, column)
        print(f"\n字段“{column}”的描述统计：")
        if "mean" in stats:
            rows = [
                ("均值", stats["mean"]),
                ("中位数", stats["median"]),
                ("标准差（样本）", stats["std"]),
                ("极差", stats["range"]),
                ("25%分位数（Q1）", stats["quartiles"]["25%"]),
                ("75%分位数（Q3）", stats["quartiles"]["75%"]),
            ]
            for label, value in rows:
                print(f"  {label}：{value:.4f}")
        else:
            table = pd.DataFrame({
                "取值": list(stats["counts"].keys()),
                "频数": list(stats["counts"].values()),
                "频率": [stats["frequencies"][k] for k in stats["counts"].keys()],
            })
            print(table.head(50).to_string(index=False,
                                           formatters={"频率": lambda x: f"{x:.2%}"}))
            if len(table) > 50:
                print(f"  ……（共 {len(table)} 个取值，仅显示前 50 个）")
            print(f"  众数：{', '.join(stats['mode'])}")
            print(f"  唯一值个数：{stats['unique_count']}")
        self.history.add("描述统计", f"字段={column}")

    @guarded
    def op_distribution(self):
        df = self.require_data()
        column = self.pick_columns("请输入数值字段：", numeric=True)
        method = self.ask_choice("分箱方式：", [
            ("等宽分箱", "width"),
            ("等频分箱", "freq"),
        ])
        bins = self.ask_int("请输入分箱数（2~100，默认10）：", default=10, min_value=2, max_value=100)
        result = analysis.frequency_distribution(df, column, bins, method)
        print(result.to_string(index=False, formatters={"频率": lambda x: f"{x:.2%}"}))
        self.finish_operation("频数分布", result,
                              f"字段={column}，方式={method}，分箱数={bins}", can_replace=False)

    @guarded
    def op_correlation(self):
        df = self.require_data()
        numeric_columns = [c for c in df.columns
                           if data_io.infer_column_type(df[c]) == data_io.TYPE_NUMERIC]
        if len(numeric_columns) < 2:
            print("数值字段不足两个，无法计算相关系数。")
            return
        if self.ask_yes_no("是否使用全部数值字段进行分析"):
            columns = numeric_columns
        else:
            columns = self.pick_columns("请输入至少两个数值字段（逗号分隔）：",
                                        multi=True, numeric=True)
            if len(columns) < 2:
                print("请至少选择两个数值字段。")
                return
        method = self.ask_choice("相关系数方法：", [
            ("Pearson（皮尔逊）", "pearson"),
            ("Spearman（斯皮尔曼）", "spearman"),
        ])
        matrix = analysis.correlation_matrix(df, columns, method).round(4)
        matrix.index.name = "字段"
        table = matrix.reset_index()
        print(table.to_string(index=False))
        self.finish_operation("相关系数分析", table,
                              f"字段={columns}，方法={method}", can_replace=False)

    # ------------------------------------------------------------------
    # 2.5 数据拆分与导出
    # ------------------------------------------------------------------
    def menu_export(self):
        self.run_submenu("数据拆分与导出", [
            ("按分类字段拆分并导出", self.op_split_export),
            ("导出当前数据（整体导出）", self.op_export_current),
        ])

    @guarded
    def op_split_export(self):
        df = self.require_data()
        column = self.pick_columns("请输入用于拆分的分类字段：")
        groups = splitter.split_by_field(df, column)
        self.export_groups(groups, f"拆分_{column}", f"按字段“{column}”拆分")

    @guarded
    def op_export_current(self):
        df = self.require_data()
        name = str(self.active_sheet or "数据")
        self.export_groups({name: df}, "整体导出", "当前数据整体导出")

    @guarded
    def export_groups(self, groups, default_subdir, description):
        print(f"共 {len(groups)} 个分组：")
        for key, data in list(groups.items())[:30]:
            print(f"  {key}：{len(data)} 行")
        if len(groups) > 30:
            print(f"  ……（其余 {len(groups) - 30} 个分组略）")
        rules = None
        if self.format_rules and self.ask_yes_no(
                f"是否应用已配置的 {len(self.format_rules)} 条导出格式规则"):
            rules = list(self.format_rules)
        fmt = self.ask_choice("导出格式：", [
            ("Excel（每组一个独立文件，工作表名为合法字段值）", "excel"),
            ("CSV（每组一个独立文件）", "csv"),
        ])
        sep = ","
        encoding = "utf-8-sig"
        if fmt == "csv":
            sep = self.ask_choice("CSV分隔符：", [
                ("逗号 ,", ","),
                ("分号 ;", ";"),
                ("Tab 制表符", "\t"),
            ])
            encoding = self.ask_choice("文件编码：", [
                ("UTF-8（带BOM，Excel 友好）", "utf-8-sig"),
                ("GBK", "gbk"),
            ])
        default_dir = os.path.join(OUTPUT_DIR, default_subdir)
        raw = self.ask(f"请输入输出目录（回车使用 {default_dir}）：", allow_empty=True)
        out_dir = raw.strip('"') or default_dir
        if fmt == "excel":
            paths = splitter.export_split_excel(groups, out_dir, rules)
        else:
            paths = splitter.export_split_csv(groups, out_dir, rules, sep, encoding)
        print(f"导出完成，共 {len(paths)} 个文件，保存目录：{os.path.abspath(out_dir)}")
        self.history.add("数据拆分与导出",
                         f"{description}；格式={fmt}；文件数={len(paths)}；目录={out_dir}")

    # ------------------------------------------------------------------
    # 2.6 操作历史与结果管理
    # ------------------------------------------------------------------
    def menu_history(self):
        self.run_submenu("操作历史", [
            ("查看历史记录", self.show_history),
            ("查看最近一次操作结果", self.show_last_result),
            ("保存最近一次操作结果到文件", self.save_last_result),
            ("加载历史结果文件并查看", self.load_result_file),
        ])

    def show_history(self):
        if not self.history.records:
            print("暂无历史记录。")
            return
        table = pd.DataFrame(self.history.records)
        table.insert(0, "编号", range(1, len(table) + 1))
        print(table.to_string(index=False))

    def show_last_result(self):
        if self.last_result is None:
            print("暂无操作结果。")
            return
        print(f"最近结果：{self.last_result_name}（{len(self.last_result)} 行）")
        print(self.last_result.head(PAGE_ROWS).to_string(index=False))

    @guarded
    def save_last_result(self):
        if self.last_result is None:
            print("暂无可保存的操作结果。")
            return
        path = self.save_result(self.last_result, self.last_result_name or "结果")
        self.history.add("保存结果", f"结果={self.last_result_name}", path)

    @guarded
    def load_result_file(self):
        raw = self.ask("请输入历史编号（对应已保存的结果）或结果文件路径：").strip().strip('"')
        path = raw
        if raw.isdigit():
            record = self.history.get(int(raw))
            if record is None:
                print("历史编号不存在。")
                return
            path = record.get("结果文件", "")
            if not path:
                print("该历史记录没有保存结果文件。")
                return
        df = data_io.load_dataframe(path)
        self.last_result = df
        self.last_result_name = os.path.basename(path)
        print(f"已加载：{path}（{len(df)} 行 × {df.shape[1]} 列）")
        print(df.head(PAGE_ROWS).to_string(index=False))
        if self.ask_yes_no("是否将加载的数据设为当前数据"):
            self.df = df.copy()
            self.source = os.path.basename(path)
            self.active_sheet = None
            print("已设为当前数据。")
        self.history.add("加载结果", f"文件={path}", path)

    def save_result(self, result, name):
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_name = re.sub(r'[\\/:*?"<>|\s]+', "_", str(name))
        path = os.path.join(OUTPUT_DIR, "results", f"{safe_name}_{timestamp}.xlsx")
        data_io.save_dataframe(result, path)
        print(f"结果已保存：{os.path.abspath(path)}")
        return path

    def finish_operation(self, name, result, detail, rule=None, can_replace=True):
        """统一的操作收尾：预览、加入导出规则、替换当前数据、保存并记录历史。"""
        self.last_result = result
        self.last_result_name = name
        print(f"\n【{name}】结果预览（前 {PAGE_ROWS} 行，共 {len(result)} 行）：")
        print(result.head(PAGE_ROWS).to_string(index=False))
        if rule is not None and self.ask_yes_no("是否将该操作加入导出格式规则"):
            self.format_rules.append(rule)
            print("已加入导出格式规则。")
        if can_replace and self.ask_yes_no("是否将结果设为当前数据"):
            self.df = result.reset_index(drop=True)
            self.source = f"{name}（操作结果）"
            print("已将结果设为当前数据。")
        result_path = None
        if self.ask_yes_no("是否将结果保存为文件"):
            result_path = self.save_result(result, name)
        self.history.add(name, detail, result_path)
