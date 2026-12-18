"""交互式命令行界面：菜单调度、各功能流程、状态管理与快捷跳转。"""
import os

import analysis
import data_io
import data_processor as dp
import exporter
from history import HistoryManager
from prompts import (
    SwitchRequest,
    ask_choice,
    ask_columns,
    ask_float,
    ask_int,
    ask_text,
    ask_yes_no,
    print_menu,
)

MAIN_MENU = {
    "1": "数据导入",
    "2": "数据格式操作",
    "3": "数据内容清洗",
    "4": "统计分析",
    "5": "数据拆分与导出",
    "6": "操作历史",
    "0": "退出程序",
}

DELIMITER_OPTIONS = {
    "1": ("逗号 ,", ","),
    "2": ("分号 ;", ";"),
    "3": ("制表符 \\t", "\t"),
    "4": ("空格", " "),
    "5": ("竖线 |", "|"),
}
QUOTE_OPTIONS = {
    "1": ("单引号 '", "single"),
    "2": ('双引号 "', "double"),
    "3": ("不加标记", "none"),
}
NUMBER_OPTIONS = {
    "1": ("小数位保留", "decimal"),
    "2": ("百分比", "percent"),
    "3": ("科学计数法", "scientific"),
}
DATE_OPTIONS = {
    "1": ("日期格式 YYYY-MM-DD", "date"),
    "2": ("日期时间格式 YYYY-MM-DDTHH:MM:SS", "datetime"),
}
STRING_OPTIONS = {
    "1": ("转为大写", "upper"),
    "2": ("转为小写", "lower"),
    "3": ("首字母大写", "capitalize"),
    "4": ("去除首尾空格", "strip"),
    "5": ("去除所有空格", "remove_spaces"),
    "6": ("过滤特殊字符", "filter_special"),
}
FILL_OPTIONS = {
    "1": ("均值", "mean"),
    "2": ("中位数", "median"),
    "3": ("众数", "mode"),
    "4": ("自定义数值", "custom"),
}
OUTLIER_OPTIONS = {
    "1": ("标记异常值（新增标记列）", "mark"),
    "2": ("用中位数替换", "median"),
    "3": ("截断至IQR边界", "clip"),
    "4": ("替换为缺失值", "missing"),
}
RULE_MODE_OPTIONS = {
    "1": ("加入格式化规则列表（导出时应用，不改动当前数据）", "store"),
    "2": ("立即应用到当前数据", "apply"),
    "0": ("取消", "cancel"),
}
FREQ_METHOD_OPTIONS = {
    "1": ("等宽分箱", "width"),
    "2": ("等频分箱", "frequency"),
}
CORR_METHOD_OPTIONS = {
    "1": ("Pearson 相关系数", "pearson"),
    "2": ("Spearman 秩相关系数", "spearman"),
}
SPLIT_WARN_THRESHOLD = 50


def _choose(title, options):
    """展示菜单并返回所选项的值。options: {编号: (名称, 值)}。"""
    labels = {k: v[0] for k, v in options.items()}
    print_menu(title, labels)
    key = ask_choice("请输入编号：", labels)
    return options[key][1]


def _ask_encoding():
    while True:
        raw = ask_text("请输入文件编码（直接回车默认 utf-8-sig）：", allow_empty=True, default="utf-8-sig")
        try:
            return exporter.validate_encoding(raw)
        except ValueError as exc:
            print(f"输入无效：{exc}")


class App:
    """命令行应用：维护会话状态（当前数据、历史记录、格式化规则）并调度各功能菜单。"""

    def __init__(self):
        self.file_path = None
        self.sheets = {}
        self.active_sheet = None
        self.df = None
        self.format_rules = []
        self.history = HistoryManager()
        self.preview_rows = data_io.DEFAULT_PREVIEW_ROWS
        self.handlers = {
            "1": self.menu_import,
            "2": self.menu_format,
            "3": self.menu_cleaning,
            "4": self.menu_analysis,
            "5": self.menu_export,
            "6": self.menu_history,
        }

    # ------------------------------------------------------------ 调度

    def run(self):
        print("欢迎使用命令行数据预处理与分析工具。")
        print("提示：在任意输入位置输入 #1~#6 可直接跳转到对应功能，输入 #0 退出程序。")
        target = None
        while True:
            try:
                if target is None:
                    print_menu("主菜单", MAIN_MENU)
                    target = ask_choice("请输入功能编号：", MAIN_MENU)
                if target == "0":
                    if ask_yes_no("确认退出程序吗？", default=False):
                        print("程序已退出，再见！")
                        return
                    target = None
                    continue
                handler = self.handlers[target]
                target = None
                handler()
            except SwitchRequest as req:
                target = req.target
            except (EOFError, KeyboardInterrupt):
                print("\n程序已退出。")
                return
            except Exception as exc:
                print(f"操作失败：{exc}")
                target = None

    def _submenu(self, title, options):
        """通用子菜单循环。options: {编号: (名称, 回调)}，编号 0 为返回。"""
        labels = {k: v[0] for k, v in options.items()}
        while True:
            print_menu(title, labels)
            choice = ask_choice("请输入编号：", labels)
            if choice == "0":
                return
            try:
                options[choice][1]()
            except (SwitchRequest, EOFError, KeyboardInterrupt):
                raise
            except Exception as exc:
                print(f"操作失败：{exc}")

    def _require_data(self):
        if self.df is None:
            print("尚未导入数据，请先执行【数据导入】。")
            return False
        return True

    def _show_result(self, title, df):
        print(f"\n【{title}】共 {len(df)} 行，预览前 {min(len(df), self.preview_rows)} 行：")
        print(df.head(self.preview_rows).to_string(index=False))

    # ------------------------------------------------------------ 数据导入

    def menu_import(self):
        self._submenu("数据导入", {
            "1": ("导入Excel文件（选择单个工作表）", lambda: self.import_file(False)),
            "2": ("批量导入全部工作表", lambda: self.import_file(True)),
            "3": ("切换当前工作表", self.switch_sheet),
            "4": ("查看数据元数据", self.show_metadata),
            "5": ("数据预览（设置行数）", self.preview_data),
            "0": ("返回主菜单", None),
        })

    def import_file(self, batch):
        path = data_io.validate_file_path(ask_text("请输入 Excel 文件路径（.xlsx / .xls）："))
        names = data_io.list_sheets(path)
        if not names:
            raise ValueError("该文件不包含任何工作表。")
        print(f"共识别到 {len(names)} 个工作表：")
        for i, name in enumerate(names, 1):
            print(f"  {i}. {name}")
        if batch:
            selected = names
        else:
            idx = ask_int("请输入要导入的工作表序号：", 1, len(names))
            selected = [names[idx - 1]]
        sheets = data_io.load_sheets(path, selected)
        self.file_path = path
        self.sheets = sheets
        self.active_sheet = selected[0]
        self.df = sheets[selected[0]].copy()
        self.format_rules = []
        self.history.add("数据导入", f"文件={path}, 工作表={selected}", f"导入 {len(selected)} 个工作表")
        print(f"导入成功：共导入 {len(sheets)} 个工作表，当前工作表“{self.active_sheet}”，"
              f"{self.df.shape[0]} 行 × {self.df.shape[1]} 列。")
        print("数据元信息：")
        print(data_io.get_metadata(self.df).to_string(index=False))

    def switch_sheet(self):
        if not self.sheets:
            raise ValueError("当前没有已导入的工作表，请先导入数据。")
        names = list(self.sheets)
        if len(names) == 1:
            print("当前仅导入了一个工作表。")
            return
        for i, name in enumerate(names, 1):
            print(f"  {i}. {name}" + ("（当前）" if name == self.active_sheet else ""))
        idx = ask_int("请输入要切换的工作表序号：", 1, len(names))
        name = names[idx - 1]
        if name == self.active_sheet:
            print("该工作表已是当前工作表。")
            return
        if not ask_yes_no("切换工作表将放弃当前工作表上的未保存修改，是否继续？", default=False):
            return
        self.active_sheet = name
        self.df = self.sheets[name].copy()
        print(f"已切换到工作表“{name}”。")

    def show_metadata(self):
        if not self._require_data():
            return
        print(f"数据规模：{self.df.shape[0]} 行 × {self.df.shape[1]} 列")
        print(data_io.get_metadata(self.df).to_string(index=False))

    def preview_data(self):
        if not self._require_data():
            return
        n = ask_int(f"请输入预览行数（1-10000，直接回车默认 {self.preview_rows}）：", 1, 10000,
                    default=self.preview_rows)
        self.preview_rows = n
        print(data_io.preview_data(self.df, n).to_string())

    # ------------------------------------------------------------ 数据格式操作

    def menu_format(self):
        self._submenu("数据格式操作", {
            "1": ("行列转换", self.menu_transform),
            "2": ("枚举值替换", self.enum_flow),
            "3": ("数值格式化", self.number_flow),
            "4": ("日期标准化（ISO 8601）", self.date_flow),
            "5": ("字符串处理", self.string_flow),
            "6": ("查看已配置的格式化规则", self.show_rules),
            "7": ("清空格式化规则", self.clear_rules),
            "8": ("将已配置的规则应用到当前数据", self.apply_rules_now),
            "0": ("返回主菜单", None),
        })

    def menu_transform(self):
        self._submenu("行列转换", {
            "1": ("行转列（分组聚合）", self.row_to_column_flow),
            "2": ("列转行（逐行模式，逗号分隔）", self.column_to_row_flow),
            "0": ("返回上级菜单", None),
        })

    def row_to_column_flow(self):
        if not self._require_data():
            return
        keys = ask_columns(self.df, "请选择聚合关键字段（分组依据）")
        values = ask_columns(self.df, "请选择需要合并的值字段")
        if set(keys) & set(values):
            raise ValueError("关键字段与值字段不能重复选择。")
        delimiter = _choose("请选择分隔符（同组不同记录之间）", DELIMITER_OPTIONS)
        connector = ask_text("请输入同一记录多个值字段之间的连接符（直接回车默认为空格）：",
                             allow_empty=True, default=" ")
        prefix = ask_text("请输入值的前缀文本（可留空）：", allow_empty=True, default="")
        suffix = ask_text("请输入值的后缀文本（可留空）：", allow_empty=True, default="")
        result = dp.row_to_column(self.df, keys, values, delimiter, connector, prefix, suffix)
        self._show_result("行转列结果", result)
        self.history.add("行转列", f"关键字段={keys}, 值字段={values}, 分隔符={delimiter!r}", result)
        if ask_yes_no("是否将该结果设为当前数据？", default=False):
            self.df = result.copy()
            print("已设为当前数据。")

    def column_to_row_flow(self):
        if not self._require_data():
            return
        cols = ask_columns(self.df, "请选择需要逐行合并的字段")
        quote = _choose("请选择文本标记方式", QUOTE_OPTIONS)
        prefix = ask_text("请输入值的前缀文本（可留空）：", allow_empty=True, default="")
        suffix = ask_text("请输入值的后缀文本（可留空）：", allow_empty=True, default="")
        result = dp.column_to_row(self.df, cols, quote, prefix, suffix)
        self._show_result("列转行结果", result)
        self.history.add("列转行", f"字段={cols}, 标记={quote}", result)
        if ask_yes_no("是否将该结果设为当前数据？", default=False):
            self.df = result.copy()
            print("已设为当前数据。")

    def _handle_rule(self, rule):
        preview = dp.apply_format_rule(self.df.head(self.preview_rows), rule)
        print(f"\n规则：{dp.describe_rule(rule)}")
        print("预览（前若干行）：")
        print(preview.head(self.preview_rows).to_string(index=False))
        mode = _choose("请选择规则的作用方式", RULE_MODE_OPTIONS)
        if mode == "store":
            self.format_rules.append(rule)
            print(f"已加入格式化规则列表，当前共 {len(self.format_rules)} 条规则（导出时可选择应用）。")
        elif mode == "apply":
            self.df = dp.apply_format_rule(self.df, rule)
            self.history.add("格式化", dp.describe_rule(rule), self.df)
            print("已立即应用到当前数据。")
        else:
            print("已取消。")

    def enum_flow(self):
        if not self._require_data():
            return
        col = ask_columns(self.df, "请选择需要替换的枚举字段", multi=False)[0]
        samples = self.df[col].dropna().unique()[:20]
        print("部分取值示例：", "、".join(str(s) for s in samples))
        print("请输入映射关系，格式为 原值=新值，多组之间用分号分隔，例如：男=M;女=F")
        mapping = dp.parse_mapping_text(ask_text("映射关系：") )
        self._handle_rule({"type": "enum", "column": col, "mapping": mapping})

    def number_flow(self):
        if not self._require_data():
            return
        cols = ask_columns(self.df, "请选择数值型字段", numeric_only=True)
        mode = _choose("请选择数值格式化方式", NUMBER_OPTIONS)
        decimals = ask_int("请输入小数位数（0-10，直接回车默认 2）：", 0, 10, default=2)
        self._handle_rule({"type": "number", "columns": cols, "mode": mode, "decimals": decimals})

    def date_flow(self):
        if not self._require_data():
            return
        col = ask_columns(self.df, "请选择日期字段", multi=False)[0]
        precision = _choose("请选择输出的日期格式（ISO 8601）", DATE_OPTIONS)
        self._handle_rule({"type": "date", "column": col, "precision": precision})

    def string_flow(self):
        if not self._require_data():
            return
        cols = ask_columns(self.df, "请选择需要处理的文本字段")
        mode = _choose("请选择字符串处理方式", STRING_OPTIONS)
        self._handle_rule({"type": "string", "columns": cols, "mode": mode})

    def show_rules(self):
        if not self.format_rules:
            print("当前没有已配置的格式化规则。")
            return
        print("已配置的格式化规则：")
        for i, rule in enumerate(self.format_rules, 1):
            print(f"  {i}. {dp.describe_rule(rule)}")

    def clear_rules(self):
        if not self.format_rules:
            print("当前没有已配置的格式化规则。")
            return
        if ask_yes_no("确认清空全部格式化规则？", default=False):
            self.format_rules = []
            print("已清空格式化规则。")

    def apply_rules_now(self):
        if not self._require_data():
            return
        if not self.format_rules:
            print("当前没有已配置的格式化规则。")
            return
        if not ask_yes_no(f"将对当前数据应用 {len(self.format_rules)} 条规则，是否继续？", default=True):
            return
        self.df = dp.apply_format_rules(self.df, self.format_rules)
        self.history.add("格式化", f"应用 {len(self.format_rules)} 条规则", self.df)
        self.format_rules = []
        print("格式化规则已应用到当前数据，规则列表已清空。")

    # ------------------------------------------------------------ 数据内容清洗

    def menu_cleaning(self):
        self._submenu("数据内容清洗", {
            "1": ("缺失值统计（按记录维度）", self.missing_stats_flow),
            "2": ("删除含缺失值的记录", self.drop_missing_flow),
            "3": ("缺失值填充（仅数值字段）", self.fill_missing_flow),
            "4": ("IQR 异常值检测", self.iqr_flow),
            "5": ("异常值处理（标记/替换/截断）", self.outlier_handle_flow),
            "6": ("Z-score 标准化并标记异常值", self.zscore_flow),
            "0": ("返回主菜单", None),
        })

    def missing_stats_flow(self):
        if not self._require_data():
            return
        stats = dp.missing_record_stats(self.df)
        print("缺失值统计（按记录维度）：")
        for key, value in stats.items():
            if isinstance(value, dict):
                print(f"  {key}：")
                for k, v in value.items():
                    print(f"      {k} -> {v}")
            else:
                print(f"  {key}：{value}")
        self.history.add("缺失值统计", f"记录数={stats['总记录数']}", stats)

    def drop_missing_flow(self):
        if not self._require_data():
            return
        stats = dp.missing_record_stats(self.df)
        with_missing = stats["含缺失值记录数"]
        if with_missing == 0:
            print("数据中不存在含缺失值的记录。")
            return
        if not ask_yes_no(f"将删除 {with_missing} 条含缺失值的记录，是否继续？", default=False):
            return
        before = len(self.df)
        self.df = dp.drop_missing(self.df)
        msg = f"删除含缺失值记录：{before} -> {len(self.df)} 行"
        print(msg)
        self.history.add("删除缺失记录", msg, msg)

    def fill_missing_flow(self):
        if not self._require_data():
            return
        col = ask_columns(self.df, "请选择需要填充的数值字段", numeric_only=True, multi=False)[0]
        missing = int(self.df[col].isna().sum())
        if missing == 0:
            print(f"字段“{col}”不存在缺失值。")
            return
        method = _choose("请选择填充方式", FILL_OPTIONS)
        if method == "custom":
            method = str(ask_float("请输入自定义填充值："))
        self.df = dp.handle_missing_values_fill(self.df, col, method)
        msg = f"字段={col}, 填充方式={method}, 填充数量={missing}"
        print(f"已填充 {missing} 个缺失值。")
        self.history.add("缺失值填充", msg, msg)

    def iqr_flow(self):
        if not self._require_data():
            return
        col = ask_columns(self.df, "请选择需要检测异常值的数值字段", numeric_only=True, multi=False)[0]
        lower, upper, q1, q3, iqr = analysis.iqr_bounds(self.df[col])
        outliers = analysis.detect_outliers_iqr(self.df, col)
        print(f"字段“{col}”IQR 检测：Q1={q1:.4f}，Q3={q3:.4f}，IQR={iqr:.4f}")
        print(f"异常值下界={lower:.4f}，上界={upper:.4f}")
        print(f"检测到异常值 {len(outliers)} 条（占比 {len(outliers) / len(self.df) * 100:.2f}%）")
        if len(outliers):
            print(outliers.head(self.preview_rows).to_string())
        self.history.add("IQR异常值检测", f"字段={col}, 异常值数量={len(outliers)}", outliers)

    def outlier_handle_flow(self):
        if not self._require_data():
            return
        col = ask_columns(self.df, "请选择需要处理异常值的数值字段", numeric_only=True, multi=False)[0]
        action = _choose("请选择异常值处理方式", OUTLIER_OPTIONS)
        count = len(analysis.detect_outliers_iqr(self.df, col))
        self.df = dp.handle_outliers(self.df, col, action)
        msg = f"字段={col}, 处理方式={dp.OUTLIER_ACTION_LABELS[action]}, 异常值数量={count}"
        print(msg)
        self.history.add("异常值处理", msg, msg)

    def zscore_flow(self):
        if not self._require_data():
            return
        col = ask_columns(self.df, "请选择数值型字段", numeric_only=True, multi=False)[0]
        threshold = ask_float("请输入 Z-score 阈值（大于 0，常用 2 或 3）：", min_value=0, exclusive_min=True)
        self.df = dp.zscore_transform(self.df, col, threshold)
        flagged = int(self.df[f"{col}_Z异常标记"].sum())
        msg = f"字段={col}, 阈值={threshold}, 超出阈值记录数={flagged}"
        print(f"已新增列“{col}_Z分数”与“{col}_Z异常标记”。{msg}")
        self.history.add("Z-score标准化", msg, msg)

    # ------------------------------------------------------------ 统计分析

    def menu_analysis(self):
        self._submenu("统计分析", {
            "1": ("描述性统计", self.descriptive_flow),
            "2": ("频数分布（等宽/等频分箱）", self.frequency_flow),
            "3": ("字段相关系数矩阵", self.correlation_flow),
            "0": ("返回主菜单", None),
        })

    def _print_stats(self, col, stats):
        if "quartiles" in stats:
            print(f"\n字段“{col}”（数值型）：")
            print(f"  均值：{stats['mean']:.4f}")
            print(f"  中位数：{stats['median']:.4f}")
            print(f"  标准差：{stats['std']:.4f}")
            print(f"  极差：{stats['range']:.4f}")
            print(f"  25%分位数：{stats['quartiles']['25%']:.4f}")
            print(f"  75%分位数：{stats['quartiles']['75%']:.4f}")
        else:
            print(f"\n字段“{col}”（分类型）：")
            print(f"  唯一值数量：{stats['unique_count']}")
            print(f"  众数：{stats['mode']}")
            print("  取值\t频数\t频率")
            for value, count in list(stats["counts"].items())[:30]:
                freq = stats["frequencies"][value]
                print(f"  {value}\t{count}\t{freq * 100:.2f}%")
            if len(stats["counts"]) > 30:
                print(f"  ... 其余 {len(stats['counts']) - 30} 个取值未显示")

    def descriptive_flow(self):
        if not self._require_data():
            return
        if ask_yes_no("是否统计全部字段？", default=True):
            cols = list(self.df.columns)
        else:
            cols = ask_columns(self.df, "请选择需要统计的字段")
        results = {}
        for col in cols:
            try:
                stats = analysis.get_descriptive_stats(self.df, col)
            except ValueError as exc:
                print(f"字段“{col}”无法统计：{exc}")
                continue
            results[str(col)] = stats
            self._print_stats(col, stats)
        if results:
            self.history.add("描述性统计", f"字段数={len(results)}", results)

    def frequency_flow(self):
        if not self._require_data():
            return
        col = ask_columns(self.df, "请选择数值型字段", numeric_only=True, multi=False)[0]
        bins = ask_int("请输入分箱数量（2-100，直接回车默认 10）：", 2, 100, default=10)
        method = _choose("请选择分箱方式", FREQ_METHOD_OPTIONS)
        table = analysis.frequency_distribution(self.df, col, bins, method)
        print(f"\n字段“{col}”频数分布：")
        print(table.to_string(index=False))
        self.history.add("频数分布", f"字段={col}, 分箱数={bins}, 方式={method}", table)

    def correlation_flow(self):
        if not self._require_data():
            return
        cols = ask_columns(self.df, "请选择数值型字段（至少两个）", numeric_only=True)
        if len(cols) < 2:
            raise ValueError("相关性分析至少需要选择两个数值字段。")
        method = _choose("请选择相关系数方法", CORR_METHOD_OPTIONS)
        corr = analysis.correlation(self.df, cols, method)
        print(f"\n相关系数矩阵（{method}）：")
        print(corr.round(4).to_string())
        self.history.add("相关系数分析", f"字段={cols}, 方法={method}", corr)

    # ------------------------------------------------------------ 数据拆分与导出

    def menu_export(self):
        self._submenu("数据拆分与导出", {
            "1": ("按分类字段拆分并导出为 Excel（每个取值一个工作表）", self.split_excel_flow),
            "2": ("按分类字段拆分并批量导出 CSV", self.split_csv_flow),
            "3": ("导出当前数据为 Excel", self.export_excel_flow),
            "4": ("导出当前数据为 CSV", self.export_csv_flow),
            "0": ("返回主菜单", None),
        })

    def _export_formatter(self):
        if not self.format_rules:
            return None
        if ask_yes_no(f"是否应用已配置的 {len(self.format_rules)} 条格式化规则？", default=True):
            rules = list(self.format_rules)
            return lambda d: dp.apply_format_rules(d, rules)
        return None

    def _ask_split(self):
        field = ask_columns(self.df, "请选择用于拆分的分类字段", multi=False)[0]
        distinct = int(self.df[field].nunique(dropna=False))
        if distinct > SPLIT_WARN_THRESHOLD and not ask_yes_no(
                f"该字段有 {distinct} 个不同取值，将生成大量工作表/文件，是否继续？", default=False):
            return field, None
        groups = exporter.split_by_column(self.df, field)
        print(f"按字段“{field}”共拆分为 {len(groups)} 组。")
        return field, groups

    def split_excel_flow(self):
        if not self._require_data():
            return
        field, groups = self._ask_split()
        if not groups:
            return
        path = exporter.ensure_extension(ask_text("请输入导出 Excel 文件路径（如 output.xlsx）："), ".xlsx")
        formatter = self._export_formatter()
        names = exporter.export_split_excel(groups, path, formatter)
        for key, sheet in names.items():
            note = "（名称已修正）" if sheet != key else ""
            print(f"  {key} -> 工作表“{sheet}”{note}")
        print(f"已导出到：{path}")
        self.history.add("拆分导出Excel", f"字段={field}, 文件={path}, 工作表数={len(names)}", f"导出 {path}")

    def split_csv_flow(self):
        if not self._require_data():
            return
        field, groups = self._ask_split()
        if not groups:
            return
        directory = ask_text("请输入导出目录：")
        delimiter = _choose("请选择 CSV 分隔符", DELIMITER_OPTIONS)
        encoding = _ask_encoding()
        formatter = self._export_formatter()
        paths = exporter.export_split_csv(groups, directory, delimiter, encoding, formatter)
        for p in paths:
            print(f"  {p}")
        print(f"已批量导出 {len(paths)} 个 CSV 文件。")
        self.history.add("拆分导出CSV", f"字段={field}, 目录={directory}, 文件数={len(paths)}",
                         f"导出 {len(paths)} 个文件到 {directory}")

    def export_excel_flow(self):
        if not self._require_data():
            return
        path = exporter.ensure_extension(ask_text("请输入导出 Excel 文件路径（如 output.xlsx）："), ".xlsx")
        formatter = self._export_formatter()
        exporter.export_excel(self.df, path, formatter)
        print(f"已导出到：{path}")
        self.history.add("导出Excel", f"文件={path}", f"导出 {path}")

    def export_csv_flow(self):
        if not self._require_data():
            return
        path = exporter.ensure_extension(ask_text("请输入导出 CSV 文件路径（如 output.csv）："), ".csv")
        delimiter = _choose("请选择 CSV 分隔符", DELIMITER_OPTIONS)
        encoding = _ask_encoding()
        formatter = self._export_formatter()
        exporter.export_csv(self.df, path, delimiter, encoding, formatter)
        print(f"已导出到：{path}")
        self.history.add("导出CSV", f"文件={path}", f"导出 {path}")

    # ------------------------------------------------------------ 操作历史

    def menu_history(self):
        self._submenu("操作历史", {
            "1": ("查看历史记录列表", self.history_list),
            "2": ("查看某条历史结果", self.history_show),
            "3": ("保存历史记录到文件（JSON）", self.history_save),
            "4": ("从文件加载历史记录", self.history_load),
            "0": ("返回主菜单", None),
        })

    def history_list(self):
        records = self.history.records()
        if not records:
            print("暂无历史记录。")
            return
        for rec in records:
            print(self.history.summary(rec))

    def history_show(self):
        if self.history.max_id() < 1:
            print("暂无历史记录。")
            return
        record_id = ask_int("请输入历史记录编号：", 1, self.history.max_id())
        rec = self.history.get(record_id)
        print(self.history.summary(rec))
        print(self.history.render(rec))

    def history_save(self):
        if not self.history.records():
            print("暂无历史记录可保存。")
            return
        path = exporter.ensure_extension(ask_text("请输入保存路径（如 history.json）："), ".json")
        count = self.history.save(path)
        print(f"已保存 {count} 条历史记录到：{path}")

    def history_load(self):
        path = ask_text("请输入历史记录文件路径（.json）：")
        path = os.path.abspath(path.strip().strip('"'))
        if not os.path.isfile(path):
            raise FileNotFoundError(f"文件不存在：{path}")
        replace = ask_yes_no("是否清空当前历史记录后再加载？（否则追加到末尾）", default=True)
        count = self.history.load(path, replace=replace)
        print(f"已加载 {count} 条历史记录。")
