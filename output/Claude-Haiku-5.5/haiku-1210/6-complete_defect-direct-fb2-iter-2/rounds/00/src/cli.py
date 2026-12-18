"""命令行交互界面：菜单系统、输入校验与各功能流程调度。"""
import os

import pandas as pd

from src.analysis import (
    correlation_matrix,
    describe_all,
    detect_outliers_iqr,
    frequency_distribution,
    get_descriptive_stats,
    is_numeric_column,
    iqr_bounds,
)
from src.data_processor import (
    apply_format_rules,
    column_to_row,
    drop_missing_values,
    export_split_files,
    format_numeric,
    get_metadata,
    handle_missing_values_fill,
    handle_outliers,
    list_sheet_names,
    load_mapping_file,
    missing_value_stats,
    preview_data,
    process_strings,
    read_sheets,
    replace_enum,
    row_to_column,
    split_by_column,
    standardize_dates,
    validate_excel_path,
    zscore_normalize,
)
from src.state import HistoryManager

MAIN_KEYS = {
    "1": "import",
    "2": "format",
    "3": "clean",
    "4": "stats",
    "5": "export",
    "6": "history",
    "0": "exit",
}
MAIN_TITLES = {
    "1": "数据导入",
    "2": "数据格式操作",
    "3": "数据内容清洗",
    "4": "统计分析",
    "5": "数据拆分与导出",
    "6": "历史记录与结果管理",
    "0": "退出程序",
}
DELIMITERS = {
    "1": (",", "逗号"),
    "2": (";", "分号"),
    "3": ("\t", "制表符"),
    "4": ("|", "竖线"),
    "5": (" ", "空格"),
    "6": ("\n", "换行"),
}
DATE_FORMATS = {
    "1": ("%Y-%m-%d", "2024-01-31 (%Y-%m-%d)"),
    "2": ("%Y/%m/%d", "2024/01/31 (%Y/%m/%d)"),
    "3": ("%Y年%m月%d日", "2024年01月31日 (%Y年%m月%d日)"),
    "4": ("%Y%m%d", "20240131 (%Y%m%d)"),
    "5": (None, "自定义格式"),
}
STRING_MODES = {
    "1": ("upper", "转大写"),
    "2": ("lower", "转小写"),
    "3": ("title", "首字母大写"),
    "4": ("trim", "去除首尾空格"),
    "5": ("remove_spaces", "去除所有空格"),
    "6": ("remove_special", "过滤特殊字符"),
}
NUMERIC_MODES = {"1": ("fixed", "保留小数位"), "2": ("percent", "百分比"), "3": ("scientific", "科学计数法")}
FILL_OPTIONS = {
    "1": ("mean", "均值填充"),
    "2": ("median", "中位数填充"),
    "3": ("mode", "众数填充"),
    "4": ("ffill", "前向填充"),
    "5": ("bfill", "后向填充"),
    "6": ("zero", "填充为0"),
}
OUTLIER_OPTIONS = {
    "1": ("mark", "标记异常值（新增标记列）"),
    "2": ("remove", "删除异常行"),
    "3": ("cap", "截断至上下界"),
    "4": ("missing", "替换为缺失值"),
    "5": ("median", "替换为中位数"),
}
QUOTE_OPTIONS = {
    "1": ("none", "不加标记"),
    "2": ("single", "单引号 '文本'"),
    "3": ("double", "双引号 \"文本\""),
}
RULE_LABELS = {
    "enum": "枚举值替换",
    "numeric": "数值格式化",
    "date": "日期标准化",
    "string": "字符串处理",
}


class JumpSignal(Exception):
    """用于在任意菜单中直接跳转到其他功能。"""

    def __init__(self, target):
        super().__init__(target)
        self.target = target


class App:
    """命令行应用主类。"""

    def __init__(self):
        self.sheets = {}
        self.current_sheet = None
        self.file_path = None
        self.history = HistoryManager()
        self.preview_rows = 5
        self.format_rules = {"enum": None, "numeric": None, "date": None, "string": None}
        self.menus = {
            "main": self.menu_main,
            "import": self.menu_import,
            "format": self.menu_format,
            "clean": self.menu_clean,
            "stats": self.menu_stats,
            "export": self.menu_export,
            "history": self.menu_history,
        }

    # ------------------------------------------------------------------
    # 基础输入与校验
    # ------------------------------------------------------------------
    def ask(self, prompt):
        """读取一行输入。以 / 开头的为快捷指令：/1~/6 直接跳转，/0 退出，/m 返回主菜单。"""
        while True:
            raw = input(prompt).strip()
            if raw.startswith("/"):
                cmd = raw[1:].strip()
                if cmd.lower() == "m":
                    raise JumpSignal("main")
                if cmd in MAIN_KEYS:
                    raise JumpSignal(MAIN_KEYS[cmd])
                print("无效的快捷指令。可用：/1~/6 直接进入对应功能，/0 退出程序，/m 返回主菜单。")
                continue
            return raw

    def choose(self, prompt, options):
        """显示选项并返回用户选择的编号（options: {编号: 说明}）。"""
        for key, label in options.items():
            print(f"  {key}. {label}")
        while True:
            raw = self.ask(prompt)
            if raw in options:
                return raw
            print("输入无效：请输入上方列出的编号。")

    def ask_int(self, prompt, min_value=None, max_value=None, default=None):
        while True:
            raw = self.ask(prompt)
            if raw == "" and default is not None:
                return default
            try:
                value = int(raw)
            except ValueError:
                print("输入无效：请输入整数。")
                continue
            if (min_value is not None and value < min_value) or (max_value is not None and value > max_value):
                print(f"输入无效：数值超出允许范围（{min_value}~{max_value}）。")
                continue
            return value

    def ask_yes_no(self, prompt):
        while True:
            raw = self.ask(f"{prompt} (y/n)：").lower()
            if raw in ("y", "yes", "是"):
                return True
            if raw in ("n", "no", "否"):
                return False
            print("输入无效：请输入 y 或 n。")

    def ask_text(self, prompt, default=""):
        raw = self.ask(prompt)
        return raw if raw else default

    def ask_path(self, prompt, must_exist=True):
        while True:
            raw = self.ask(prompt).strip().strip('"').strip("'")
            if not raw:
                print("输入不能为空，请重新输入。")
                continue
            if must_exist and not os.path.exists(raw):
                print("输入无效：文件不存在，请重新输入。")
                continue
            return raw

    @staticmethod
    def _candidate_columns(df, numeric=False):
        return [c for c in df.columns if (not numeric or is_numeric_column(df[c]))]

    @staticmethod
    def _show_columns(cols):
        print("可选字段：")
        for i, c in enumerate(cols, 1):
            print(f"  {i}. {c}")

    @staticmethod
    def _resolve_column(raw, cols):
        for c in cols:
            if str(c) == raw:
                return c
        if raw.isdigit():
            idx = int(raw)
            if 1 <= idx <= len(cols):
                return cols[idx - 1]
        return None

    def ask_column(self, df, prompt, numeric=False):
        cols = self._candidate_columns(df, numeric)
        if not cols:
            raise ValueError("当前数据中没有符合条件的字段。")
        self._show_columns(cols)
        while True:
            raw = self.ask(prompt)
            col = self._resolve_column(raw, cols)
            if col is not None:
                return col
            print("输入无效：请输入上方列出的字段编号或字段名。")

    def ask_columns(self, df, prompt, numeric=False, allow_empty=False):
        cols = self._candidate_columns(df, numeric)
        if not cols:
            raise ValueError("当前数据中没有符合条件的字段。")
        self._show_columns(cols)
        while True:
            raw = self.ask(prompt)
            if not raw and allow_empty:
                return []
            parts = [p.strip() for p in raw.replace("，", ",").split(",") if p.strip()]
            if not parts:
                print("输入不能为空，请重新输入。")
                continue
            chosen = []
            valid = True
            for part in parts:
                col = self._resolve_column(part, cols)
                if col is None:
                    print(f"输入无效：未找到字段“{part}”，请重新输入。")
                    valid = False
                    break
                if col not in chosen:
                    chosen.append(col)
            if valid:
                return chosen

    def ask_index_list(self, prompt, count):
        """读取逗号分隔的编号列表，返回从 0 开始的索引列表。"""
        while True:
            raw = self.ask(prompt)
            parts = [p.strip() for p in raw.replace("，", ",").split(",") if p.strip()]
            try:
                nums = [int(p) for p in parts]
            except ValueError:
                print("输入无效：请输入以逗号分隔的编号。")
                continue
            if not nums or any(n < 1 or n > count for n in nums):
                print(f"输入无效：编号必须在 1~{count} 之间。")
                continue
            result = []
            for n in nums:
                if n - 1 not in result:
                    result.append(n - 1)
            return result

    def ask_delimiter_settings(self, need_delimiter=True):
        delimiter = ","
        if need_delimiter:
            key = self.choose("请选择分隔符：", {k: label for k, (_, label) in DELIMITERS.items()})
            delimiter = DELIMITERS[key][0]
        connector = self.ask("请输入连接符（可留空，插入在分隔符两侧）：")
        prefix = self.ask("请输入前缀文本（可留空）：")
        suffix = self.ask("请输入后缀文本（可留空）：")
        return delimiter, connector, prefix, suffix

    # ------------------------------------------------------------------
    # 状态管理
    # ------------------------------------------------------------------
    def current_df(self):
        if self.current_sheet is None:
            return None
        return self.sheets.get(self.current_sheet)

    def require_data(self):
        df = self.current_df()
        if df is None:
            print("尚未导入数据，请先进入【数据导入】功能。")
        return df

    def _unique_name(self, base):
        name = base
        idx = 2
        while name in self.sheets:
            name = f"{base}_{idx}"
            idx += 1
        return name

    def set_working_dataset(self, df, label):
        name = self._unique_name(label)
        self.sheets[name] = df
        self.current_sheet = name
        print(f"已生成并切换为当前数据集：{name}（{len(df)} 行 × {df.shape[1]} 列）")

    def finish_transform(self, operation, df, label, summary):
        print(f"\n【{operation}】结果预览（共 {len(df)} 行 × {df.shape[1]} 列）：")
        print(df.head(self.preview_rows).to_string(index=False))
        self.history.add(operation, summary, df)
        if self.ask_yes_no("是否将该结果设为新的当前数据集"):
            self.set_working_dataset(df, label)
        else:
            print("结果已保存至历史记录，可在【历史记录与结果管理】中查看或导出。")

    def apply_format_op(self, rule_key, rule, label, transform, operation):
        df = self.require_data()
        if df is None:
            return
        choice = self.choose("请选择应用方式：", {
            "1": "立即应用到当前数据（生成新数据集）",
            "2": "仅保存为导出规则（导出时自动应用）",
            "3": "两者都执行",
            "0": "取消",
        })
        if choice == "0":
            print("已取消操作。")
            return
        if choice in ("1", "3"):
            new_df = transform(df)
            self.finish_transform(operation, new_df, label, f"{label}，共 {len(new_df)} 行")
        if choice in ("2", "3"):
            self.format_rules[rule_key] = rule
            print(f"已保存导出规则：{RULE_LABELS[rule_key]}（{label}）")

    def show_metadata(self):
        df = self.require_data()
        if df is None:
            return
        print(f"\n当前数据集：{self.current_sheet}，行数 {len(df)}，列数 {df.shape[1]}")
        print(get_metadata(df).to_string(index=False))

    # ------------------------------------------------------------------
    # 菜单框架
    # ------------------------------------------------------------------
    def run_menu(self, title, options):
        """通用子菜单循环。options: [(编号, 说明, 处理函数)]，编号 0 返回主菜单。"""
        while True:
            print(f"\n==== {title} ====")
            for key, label, _ in options:
                print(f"{key}. {label}")
            print("0. 返回主菜单")
            choice = self.ask("请选择功能编号：")
            if choice == "0":
                return "main"
            handler = next((h for k, _, h in options if k == choice), None)
            if handler is None:
                print("输入无效：请输入菜单中的编号。")
                continue
            try:
                handler()
            except JumpSignal:
                raise
            except (EOFError, KeyboardInterrupt):
                raise
            except (ValueError, KeyError, FileNotFoundError, ImportError, OSError) as exc:
                print(f"操作失败：{exc}")
            except Exception as exc:  # 兜底，保证程序不因单次操作崩溃
                print(f"发生未预期的错误：{exc}")

    def menu_main(self):
        print("\n==== 主菜单 ====")
        for key in ("1", "2", "3", "4", "5", "6", "0"):
            print(f"{key}. {MAIN_TITLES[key]}")
        while True:
            choice = self.ask("请选择功能编号：")
            if choice in MAIN_KEYS:
                return MAIN_KEYS[choice]
            print("输入无效：请输入主菜单中的编号。")

    def run(self):
        print("欢迎使用命令行数据预处理与分析工具。")
        print("提示：在任意菜单输入 /1~/6 可直接切换功能，/m 返回主菜单，/0 退出程序。")
        menu = "main"
        while menu != "exit":
            try:
                menu = self.menus[menu]()
            except JumpSignal as jump:
                menu = jump.target
            except (KeyboardInterrupt, EOFError):
                print("\n检测到退出操作，程序结束。")
                break
        print("程序已退出，再见！")

    # ------------------------------------------------------------------
    # 2.1 数据导入
    # ------------------------------------------------------------------
    def menu_import(self):
        return self.run_menu("数据导入", [
            ("1", "导入Excel文件（单个/多个/全部工作表）", self.import_file),
            ("2", "显示当前数据元信息", self.show_metadata),
            ("3", "数据预览", self.preview_data),
            ("4", "切换当前工作表/数据集", self.switch_sheet),
        ])

    def import_file(self):
        path = validate_excel_path(self.ask_path("请输入Excel文件路径（.xlsx/.xls）：", must_exist=True))
        names = list_sheet_names(path)
        print(f"该文件共包含 {len(names)} 个工作表：")
        for i, name in enumerate(names, 1):
            print(f"  {i}. {name}")
        mode = self.choose("请选择导入方式：", {
            "1": "导入单个工作表",
            "2": "导入多个工作表",
            "3": "批量导入全部工作表",
        })
        if mode == "1":
            idx = self.ask_int("请输入工作表编号：", 1, len(names)) - 1
            selected = [names[idx]]
        elif mode == "2":
            selected = [names[i] for i in self.ask_index_list("请输入工作表编号（逗号分隔，如 1,3）：", len(names))]
        else:
            selected = list(names)

        loaded = read_sheets(path, selected)
        self.sheets = dict(loaded)
        self.current_sheet = selected[0]
        self.file_path = path
        print(f"成功导入 {len(loaded)} 个工作表：{', '.join(map(str, selected))}")
        self.show_metadata()
        df = self.current_df()
        print(f"\n数据预览（前 {self.preview_rows} 行）：")
        print(preview_data(df, self.preview_rows).to_string(index=False))
        self.history.add("数据导入", f"文件 {os.path.basename(path)}，工作表 {', '.join(map(str, selected))}")

    def preview_data(self):
        df = self.require_data()
        if df is None:
            return
        n = self.ask_int("请输入预览行数（1-1000，默认5）：", 1, 1000, default=5)
        self.preview_rows = n
        print(preview_data(df, n).to_string(index=False))

    def switch_sheet(self):
        if len(self.sheets) < 2:
            print("当前只有一个数据集，无需切换。")
            return
        names = list(self.sheets.keys())
        print("可用数据集：")
        for i, name in enumerate(names, 1):
            marker = "（当前）" if name == self.current_sheet else ""
            print(f"  {i}. {name}{marker}")
        idx = self.ask_int("请输入要切换的数据集编号：", 1, len(names)) - 1
        self.current_sheet = names[idx]
        print(f"已切换到数据集：{self.current_sheet}")

    # ------------------------------------------------------------------
    # 2.2 数据格式操作
    # ------------------------------------------------------------------
    def menu_format(self):
        return self.run_menu("数据格式操作", [
            ("1", "枚举值替换（映射表）", self.config_enum),
            ("2", "数值格式化（小数位/百分比/科学计数法）", self.format_numbers),
            ("3", "日期标准化", self.standardize_dates_ui),
            ("4", "字符串处理（大小写/空格/特殊字符）", self.string_ui),
            ("5", "行转列（按聚合键合并）", self.row_to_col_ui),
            ("6", "列转行（逐列转行 / 按行模式）", self.col_to_row_ui),
        ])

    def input_mapping_pairs(self):
        mapping = {}
        print("请逐行输入映射，格式：原值=新值，直接回车结束。")
        while True:
            raw = self.ask("映射对：")
            if raw == "":
                break
            if "=" not in raw:
                print("输入无效：请使用“原值=新值”的格式。")
                continue
            old, new = raw.split("=", 1)
            old = old.strip()
            if not old:
                print("输入无效：原值不能为空。")
                continue
            mapping[old] = new.strip()
        return mapping

    def config_enum(self):
        df = self.require_data()
        if df is None:
            return
        col = self.ask_column(df, "请选择需要替换的字段（编号或名称）：")
        src = self.choose("请选择映射来源：", {"1": "手动输入映射对", "2": "从文件读取（.csv/.xlsx/.xls）"})
        if src == "1":
            mapping = self.input_mapping_pairs()
        else:
            path = self.ask_path("请输入映射文件路径：", must_exist=True)
            mapping = load_mapping_file(path)
        if not mapping:
            raise ValueError("映射表为空，已取消。")
        self.apply_format_op(
            "enum",
            {"column": col, "mapping": mapping},
            f"枚举替换({col})",
            lambda d: replace_enum(d, col, mapping),
            "枚举值替换",
        )

    def format_numbers(self):
        df = self.require_data()
        if df is None:
            return
        cols = self.ask_columns(df, "请选择数值字段（多个用逗号分隔）：", numeric=True)
        key = self.choose("请选择格式化方式：", {k: label for k, (_, label) in NUMERIC_MODES.items()})
        mode = NUMERIC_MODES[key][0]
        decimals = self.ask_int("请输入小数位数（0-10，默认2）：", 0, 10, default=2)
        self.apply_format_op(
            "numeric",
            {"columns": cols, "decimals": decimals, "mode": mode},
            f"数值格式化({NUMERIC_MODES[key][1]})",
            lambda d: format_numeric(d, cols, decimals, mode),
            "数值格式化",
        )

    def standardize_dates_ui(self):
        df = self.require_data()
        if df is None:
            return
        cols = self.ask_columns(df, "请选择日期字段（多个用逗号分隔）：")
        key = self.choose("请选择目标日期格式：", {k: label for k, (_, label) in DATE_FORMATS.items()})
        if key == "5":
            fmt = self.ask_text("请输入自定义日期格式（如 %Y.%m.%d）：")
            if not fmt:
                raise ValueError("日期格式不能为空。")
        else:
            fmt = DATE_FORMATS[key][0]
        self.apply_format_op(
            "date",
            {"columns": cols, "format": fmt},
            f"日期标准化({fmt})",
            lambda d: standardize_dates(d, cols, fmt),
            "日期标准化",
        )

    def string_ui(self):
        df = self.require_data()
        if df is None:
            return
        cols = self.ask_columns(df, "请选择需要处理的字段（多个用逗号分隔）：")
        key = self.choose("请选择字符串处理方式：", {k: label for k, (_, label) in STRING_MODES.items()})
        mode, label_text = STRING_MODES[key]
        self.apply_format_op(
            "string",
            {"columns": cols, "mode": mode},
            f"字符串处理({label_text})",
            lambda d: process_strings(d, cols, mode),
            "字符串处理",
        )

    def row_to_col_ui(self):
        df = self.require_data()
        if df is None:
            return
        keys = self.ask_columns(df, "请选择聚合键字段（逗号分隔，相同键值的记录将合并）：")
        value = self.ask_column(df, "请选择需要合并的值字段：")
        if value in keys:
            raise ValueError("值字段不能与聚合键字段相同。")
        delimiter, connector, prefix, suffix = self.ask_delimiter_settings()
        result = row_to_column(df, keys, value, delimiter=delimiter, connector=connector,
                               prefix=prefix, suffix=suffix)
        self.finish_transform(
            "行转列", result, f"行转列({value})",
            f"按 {', '.join(map(str, keys))} 聚合 {value}，共 {len(result)} 组",
        )

    def col_to_row_ui(self):
        df = self.require_data()
        if df is None:
            return
        mode_key = self.choose("请选择转换模式：", {
            "1": "逐列转行（每个字段一行，长表格式）",
            "2": "按行模式（每条记录合并为一个文本）",
        })
        values = self.ask_columns(df, "请选择需要转换的字段（逗号分隔）：")
        ids = self.ask_columns(df, "请选择保留的标识字段（可留空）：", allow_empty=True)
        if mode_key == "1":
            result = column_to_row(df, values, ids or None, mode="melt")
            mode_name = "逐列转行"
        else:
            delimiter, connector, prefix, suffix = self.ask_delimiter_settings()
            quote_key = self.choose("请选择文本标记方式：", {k: label for k, (_, label) in QUOTE_OPTIONS.items()})
            result = column_to_row(
                df, values, ids or None, mode="rowwise", delimiter=delimiter,
                connector=connector, prefix=prefix, suffix=suffix,
                quote=QUOTE_OPTIONS[quote_key][0],
            )
            mode_name = f"按行模式（文本标记：{QUOTE_OPTIONS[quote_key][1]}）"
        self.finish_transform("列转行", result, "列转行", f"{mode_name}，共 {len(result)} 行")

    # ------------------------------------------------------------------
    # 2.3 数据内容清洗
    # ------------------------------------------------------------------
    def menu_clean(self):
        return self.run_menu("数据内容清洗", [
            ("1", "缺失值统计（按字段/按记录）", self.missing_stats_ui),
            ("2", "删除缺失值", self.drop_missing_ui),
            ("3", "缺失值填充", self.fill_missing_ui),
            ("4", "IQR异常值检测", self.detect_outliers_ui),
            ("5", "异常值处理（标记/删除/替换）", self.handle_outliers_ui),
            ("6", "Z-score标准化", self.zscore_ui),
        ])

    def missing_stats_ui(self):
        df = self.require_data()
        if df is None:
            return
        stats = missing_value_stats(df)
        print(f"\n总行数：{stats['total_rows']}，缺失单元格：{stats['total_missing']}，"
              f"含缺失值的记录数：{stats['records_with_missing']}")
        print("【按字段统计】")
        print(stats["field_summary"].to_string(index=False))
        print("【按记录统计】（缺失字段数 -> 记录数）")
        print(stats["record_summary"].to_string(index=False))
        self.history.add("缺失值统计", f"缺失单元格 {stats['total_missing']} 个",
                         stats["field_summary"])

    def drop_missing_ui(self):
        df = self.require_data()
        if df is None:
            return
        how_key = self.choose("请选择删除规则：", {"1": "任一字段缺失即删除该记录", "2": "所有字段均缺失才删除该记录"})
        how = "any" if how_key == "1" else "all"
        subset = self.ask_columns(df, "请选择参与判断的字段（逗号分隔，留空表示全部字段）：", allow_empty=True)
        result = drop_missing_values(df, how, subset or None)
        removed = len(df) - len(result)
        self.finish_transform("删除缺失值", result, "删除缺失值", f"删除 {removed} 条记录")

    def fill_missing_ui(self):
        df = self.require_data()
        if df is None:
            return
        col = self.ask_column(df, "请选择需要填充的字段：")
        key = self.choose("请选择填充方式：", {k: label for k, (_, label) in FILL_OPTIONS.items()})
        method = FILL_OPTIONS[key][0]
        before = int(df[col].isna().sum())
        result = handle_missing_values_fill(df, col, method)
        after = int(result[col].isna().sum())
        self.finish_transform("缺失值填充", result, f"缺失值填充({col})",
                              f"字段 {col}：缺失 {before} -> {after}")

    def detect_outliers_ui(self):
        df = self.require_data()
        if df is None:
            return
        col = self.ask_column(df, "请选择数值字段：", numeric=True)
        q1, q3, lower, upper = iqr_bounds(df[col])
        outliers = detect_outliers_iqr(df, col)
        total = len(df)
        ratio = len(outliers) / total * 100 if total else 0.0
        print(f"\nQ1={q1:.4f}，Q3={q3:.4f}，IQR={q3 - q1:.4f}，下界={lower:.4f}，上界={upper:.4f}")
        print(f"检测到异常值 {len(outliers)} 条（占比 {ratio:.2f}%）")
        if len(outliers):
            print(outliers.head(self.preview_rows).to_string(index=False))
        self.history.add("IQR异常检测", f"字段 {col} 检测到 {len(outliers)} 条异常值", outliers)

    def handle_outliers_ui(self):
        df = self.require_data()
        if df is None:
            return
        col = self.ask_column(df, "请选择数值字段：", numeric=True)
        key = self.choose("请选择异常值处理方式：", {k: label for k, (_, label) in OUTLIER_OPTIONS.items()})
        action, label_text = OUTLIER_OPTIONS[key]
        result = handle_outliers(df, col, action)
        self.finish_transform("异常值处理", result, f"异常值处理({col})", f"字段 {col}，方式：{label_text}")

    def zscore_ui(self):
        df = self.require_data()
        if df is None:
            return
        col = self.ask_column(df, "请选择数值字段：", numeric=True)
        result = zscore_normalize(df, col)
        self.finish_transform("Z-score标准化", result, f"Z标准化({col})",
                              f"字段 {col}，新增列 {col}_zscore")

    # ------------------------------------------------------------------
    # 2.4 统计分析
    # ------------------------------------------------------------------
    def menu_stats(self):
        return self.run_menu("统计分析", [
            ("1", "单字段描述性统计", self.descriptive_ui),
            ("2", "全部字段统计概览", self.describe_all_ui),
            ("3", "频数分布（等宽/等频分箱）", self.distribution_ui),
            ("4", "相关系数矩阵（Pearson/Spearman）", self.correlation_ui),
        ])

    def descriptive_ui(self):
        df = self.require_data()
        if df is None:
            return
        col = self.ask_column(df, "请选择需要统计的字段：")
        stats = get_descriptive_stats(df, col)
        print(f"\n字段【{col}】描述性统计：")
        if "mean" in stats:
            items = [
                ("均值", stats["mean"]),
                ("中位数", stats["median"]),
                ("标准差", stats["std"]),
                ("极差", stats["range"]),
                ("25%分位数", stats["quartiles"]["25%"]),
                ("75%分位数", stats["quartiles"]["75%"]),
            ]
            for name, value in items:
                print(f"  {name}: {value:.4f}")
        else:
            print(f"  唯一值数量: {stats['unique_count']}")
            print(f"  众数: {stats['mode']}")
            keys = list(stats["counts"].keys())
            table = pd.DataFrame({
                "取值": keys,
                "频数": [stats["counts"][k] for k in keys],
                "频率": [round(stats["frequencies"][k], 4) for k in keys],
            })
            print(table.head(50).to_string(index=False))
            if len(table) > 50:
                print("（仅显示前 50 项）")
        self.history.add("描述性统计", f"字段 {col}", stats)

    def describe_all_ui(self):
        df = self.require_data()
        if df is None:
            return
        table = describe_all(df)
        print(table.round(4).to_string(index=False))
        self.history.add("全部字段统计概览", f"共 {len(table)} 个字段", table)

    def distribution_ui(self):
        df = self.require_data()
        if df is None:
            return
        col = self.ask_column(df, "请选择数值字段：", numeric=True)
        key = self.choose("请选择分箱方式：", {"1": "等宽分箱", "2": "等频分箱"})
        method = "width" if key == "1" else "frequency"
        bins = self.ask_int("请输入分箱数（2-100，默认10）：", 2, 100, default=10)
        table = frequency_distribution(df, col, bins, method)
        print(table.to_string(index=False))
        self.history.add("频数分布", f"字段 {col}，{'等宽' if method == 'width' else '等频'}分箱 {bins} 组", table)

    def correlation_ui(self):
        df = self.require_data()
        if df is None:
            return
        cols = self.ask_columns(df, "请选择数值字段（至少两个，逗号分隔；留空表示全部数值字段）：",
                                numeric=True, allow_empty=True)
        key = self.choose("请选择相关系数方法：", {"1": "Pearson", "2": "Spearman"})
        method = "pearson" if key == "1" else "spearman"
        corr = correlation_matrix(df, cols or None, method)
        print(corr.to_string())
        self.history.add("相关系数矩阵", f"方法 {method}，字段数 {corr.shape[0]}", corr)

    # ------------------------------------------------------------------
    # 2.5 数据拆分与导出
    # ------------------------------------------------------------------
    def menu_export(self):
        return self.run_menu("数据拆分与导出", [
            ("1", "按分类字段拆分并导出独立Excel文件", self.split_export_ui),
            ("2", "查看当前导出格式规则", self.show_rules),
            ("3", "清除导出格式规则", self.clear_rules),
        ])

    def show_rules(self):
        print("\n当前导出格式规则：")
        for key, label in RULE_LABELS.items():
            rule = self.format_rules.get(key)
            print(f"  {label}: {rule if rule else '未配置'}")

    def clear_rules(self):
        if self.ask_yes_no("确认清除所有导出格式规则"):
            self.format_rules = {"enum": None, "numeric": None, "date": None, "string": None}
            print("已清除所有导出格式规则。")

    def split_export_ui(self):
        df = self.require_data()
        if df is None:
            return
        col = self.ask_column(df, "请选择分类字段（按其取值拆分）：")
        groups = split_by_column(df, col)
        print(f"共拆分为 {len(groups)} 组：")
        for key, sub in groups.items():
            print(f"  {key}: {len(sub)} 行")
        out_dir = self.ask_path("请输入导出目录（不存在将自动创建）：", must_exist=False)
        default_base = self.current_sheet or "数据"
        base = self.ask_text(f"请输入文件名前缀（默认：{default_base}）：", default=default_base)

        formatter = None
        has_rules = any(self.format_rules.values())
        if has_rules and self.ask_yes_no("导出前是否应用已配置的格式规则"):
            rules = dict(self.format_rules)

            def formatter(sub_df):
                return apply_format_rules(sub_df, rules)

        paths = export_split_files(groups, out_dir, base, formatter)
        print("导出完成，生成文件：")
        for p in paths:
            print(f"  {os.path.abspath(p)}")
        self.history.add("数据拆分导出", f"字段 {col} 拆分为 {len(paths)} 个文件", None)

    # ------------------------------------------------------------------
    # 2.6 历史记录与结果管理
    # ------------------------------------------------------------------
    def menu_history(self):
        return self.run_menu("历史记录与结果管理", [
            ("1", "查看历史记录列表", self.history_list),
            ("2", "查看某条记录详情", self.history_detail),
            ("3", "保存某条记录结果到文件", self.history_save),
            ("4", "从文件加载结果", self.history_load),
            ("5", "保存历史摘要索引（JSON）", self.history_save_index),
            ("6", "加载历史摘要索引（JSON）并查看", self.history_load_index),
        ])

    def history_list(self):
        rows = self.history.rows()
        if not rows:
            print("暂无历史记录。")
            return
        print(pd.DataFrame(rows).to_string(index=False))

    def history_detail(self):
        if not self.history.entries():
            print("暂无历史记录。")
            return
        entry_id = self.ask_int("请输入要查看的记录编号：", 1)
        entry = self.history.get(entry_id)
        print(f"\n编号：{entry.entry_id}  时间：{entry.timestamp}  操作：{entry.operation}")
        print(f"摘要：{entry.summary}")
        data = entry.data
        if isinstance(data, pd.DataFrame):
            print(f"结果为表格（{len(data)} 行 × {data.shape[1]} 列），前 20 行：")
            print(data.head(20).to_string(index=False))
        elif isinstance(data, dict):
            for k, v in data.items():
                print(f"  {k}: {v}")
        elif data is None:
            print("（无结果数据）")
        else:
            print(data)

    def history_save(self):
        if not self.history.entries():
            print("暂无历史记录。")
            return
        entry_id = self.ask_int("请输入要保存的记录编号：", 1)
        path = self.ask_path("请输入保存路径（.xlsx/.csv/.json）：", must_exist=False)
        saved = self.history.save_entry(entry_id, path)
        print(f"结果已保存到：{os.path.abspath(saved)}")

    def history_load(self):
        path = self.ask_path("请输入要加载的结果文件路径（.xlsx/.xls/.csv/.json）：", must_exist=True)
        entry = self.history.load_result(path)
        print(f"已加载为历史记录 {entry.entry_id}：{entry.summary}")
        if isinstance(entry.data, pd.DataFrame) and self.ask_yes_no("是否将加载的数据设为当前数据集"):
            self.set_working_dataset(entry.data, "加载数据")

    def history_save_index(self):
        path = self.ask_path("请输入索引保存路径（.json）：", must_exist=False)
        saved = self.history.save_index(path)
        print(f"历史索引已保存到：{os.path.abspath(saved)}")

    def history_load_index(self):
        path = self.ask_path("请输入历史索引文件路径（.json）：", must_exist=True)
        rows = HistoryManager.load_index(path)
        if not rows:
            print("索引文件中没有记录。")
            return
        print(pd.DataFrame(rows).to_string(index=False))
