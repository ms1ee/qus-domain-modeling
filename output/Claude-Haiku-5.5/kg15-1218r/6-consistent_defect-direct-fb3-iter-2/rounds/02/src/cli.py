"""命令行交互界面：菜单系统、输入校验与各功能流程。"""

import os
import re

import pandas as pd

import analysis
import data_loader
import data_processor as dp
import exporter
from history import HistoryManager
from utils import (ask, ask_float, ask_int, ask_text, ask_yes_no, parse_mapping,
                   print_error, print_info, print_title)

MAIN_MENU_KEYS = ["import", "format", "clean", "stats", "export", "history"]
MAIN_MENU_LABELS = {
    "import": "数据导入",
    "format": "数据格式操作",
    "clean": "数据内容清洗",
    "stats": "统计分析",
    "export": "数据拆分与导出",
    "history": "历史记录",
}
DELIMITERS = [(",", "逗号 ,"), (";", "分号 ;"), (" ", "空格"), ("\t", "制表符"), ("|", "竖线 |")]
TEXT_MARK_OPTIONS = [("none", "不加标记"), ("single", "单引号 '"), ("double", "双引号 \"")]
NUMBER_MODE_OPTIONS = [("decimal", "小数位格式化"), ("percent", "百分比格式"), ("scientific", "科学计数法")]
STRING_MODE_OPTIONS = [
    ("upper", "转为大写"), ("lower", "转为小写"), ("title", "首字母大写"),
    ("trim", "去除首尾空格"), ("remove_spaces", "去除所有空格"), ("filter_special", "过滤特殊字符"),
]
FILL_OPTIONS = [("mean", "均值"), ("median", "中位数"), ("mode", "众数"), ("custom", "自定义值")]
OUTLIER_STRATEGY_OPTIONS = [
    ("median", "用非异常值中位数替换"), ("mean", "用非异常值均值替换"), ("clip", "截断到边界值"),
]
BIN_METHOD_OPTIONS = [("width", "等宽分箱"), ("frequency", "等频分箱")]
CORR_METHOD_OPTIONS = [("pearson", "Pearson"), ("spearman", "Spearman")]
DATE_LABEL = "日期标准化（统一为 ISO 8601 格式 YYYY-MM-DD）"


class JumpRequest(Exception):
    """用户输入 g+编号 时抛出，用于直接切换到其他功能。"""

    def __init__(self, target):
        super().__init__(target)
        self.target = target


class App:
    def __init__(self):
        self.workbook = {}
        self.source_path = None
        self.active_sheet = None
        self.df = None
        self.format_rules = []
        self.preview_rows = 10
        self.history = HistoryManager()
        self.submenus = {
            "import": self.menu_import,
            "format": self.menu_format,
            "clean": self.menu_clean,
            "stats": self.menu_stats,
            "export": self.menu_export,
            "history": self.menu_history,
        }

    # ------------------------------------------------------------------
    # 菜单框架
    # ------------------------------------------------------------------
    def run(self):
        print_title("命令行数据预处理与分析工具")
        print_info("提示：在任意菜单中输入 g+编号（如 g4）可直接切换到对应功能。")
        pending = None
        while True:
            try:
                if pending is None:
                    options = [(MAIN_MENU_LABELS[key], self.submenus[key]) for key in MAIN_MENU_KEYS]
                    self._menu("主菜单", options, back_label="退出程序")
                    break
                self.submenus[pending]()
                pending = None
            except JumpRequest as jump:
                pending = jump.target
        print_info("感谢使用，再见！")

    def _menu(self, title, options, back_label="返回上级菜单"):
        while True:
            print_title(title)
            for index, (label, _) in enumerate(options, start=1):
                print(f"{index}. {label}")
            print(f"0. {back_label}")
            print("（输入 g+编号 可直接切换功能，例如 g3 进入数据内容清洗）")
            raw = ask("请输入功能编号: ").lower()
            if raw == "0":
                return
            match = re.fullmatch(r"g([1-6])", raw)
            if match:
                raise JumpRequest(MAIN_MENU_KEYS[int(match.group(1)) - 1])
            if raw.isdigit() and 1 <= int(raw) <= len(options):
                self._run_action(options[int(raw) - 1][1])
                continue
            print_error("无效的功能编号，请重新输入。")

    def _run_action(self, handler):
        try:
            handler()
        except JumpRequest:
            raise
        except SystemExit:
            raise
        except Exception as exc:  # 将业务异常转换为中文提示，不中断程序
            print_error(str(exc))

    # ------------------------------------------------------------------
    # 通用交互辅助
    # ------------------------------------------------------------------
    def _require_data(self):
        if self.df is None:
            raise ValueError("当前没有可用数据，请先执行【数据导入】。")

    def _show_df(self, df, title=None, max_rows=50):
        if title:
            print_info(title)
        print_info(df.head(max_rows).to_string())
        if len(df) > max_rows:
            print_info(f"（共 {len(df)} 行，仅显示前 {max_rows} 行）")

    def _choose(self, title, options):
        print_info(title)
        for index, (_, label) in enumerate(options, start=1):
            print_info(f"  {index}. {label}")
        while True:
            raw = ask_text(f"请输入编号 (1-{len(options)}): ")
            if raw.isdigit() and 1 <= int(raw) <= len(options):
                return options[int(raw) - 1][0]
            print_error("无效的选项编号，请重新输入。")

    @staticmethod
    def _candidate_columns(df, numeric_only=False):
        if numeric_only:
            return [col for col in df.columns if dp.is_numeric_series(df[col])]
        return list(df.columns)

    @staticmethod
    def _resolve_column(token, candidates):
        for column in candidates:
            if str(column) == token:
                return column
        if token.isdigit():
            index = int(token)
            if 1 <= index <= len(candidates):
                return candidates[index - 1]
        raise ValueError(f"无效的字段: {token}，请输入字段编号或字段名。")

    def _print_columns(self, candidates):
        print_info("可选字段：")
        for index, column in enumerate(candidates, start=1):
            print_info(f"  {index}. {column}")

    def _ask_column(self, df, prompt, numeric_only=False):
        candidates = self._candidate_columns(df, numeric_only)
        if not candidates:
            raise ValueError("没有符合条件的可选字段。")
        self._print_columns(candidates)
        while True:
            raw = ask_text(prompt)
            try:
                return self._resolve_column(raw, candidates)
            except ValueError as exc:
                print_error(str(exc))

    def _ask_columns(self, df, prompt, numeric_only=False):
        candidates = self._candidate_columns(df, numeric_only)
        if not candidates:
            raise ValueError("没有符合条件的可选字段。")
        self._print_columns(candidates)
        while True:
            raw = ask_text(prompt)
            if raw.lower() in ("all", "全部"):
                return list(candidates)
            selected = []
            try:
                for token in re.split(r"[,，]+", raw):
                    token = token.strip()
                    if not token:
                        continue
                    column = self._resolve_column(token, candidates)
                    if column not in selected:
                        selected.append(column)
            except ValueError as exc:
                print_error(str(exc))
                continue
            if selected:
                return selected
            print_error("至少需要选择一个字段。")

    def _ask_excel_path(self):
        while True:
            raw = ask_text("请输入 Excel 文件路径（.xlsx/.xls）: ").strip('"')
            if not os.path.isfile(raw):
                print_error("文件不存在，请重新输入。")
                continue
            if os.path.splitext(raw)[1].lower() not in data_loader.SUPPORTED_EXTENSIONS:
                print_error("仅支持 .xlsx 或 .xls 格式文件，请重新输入。")
                continue
            return raw

    def _print_stats(self, column, stats):
        print_info(f"\n字段：{column}")
        if "mean" in stats:
            print_info(f"  均值：{stats['mean']:.4f}")
            print_info(f"  中位数：{stats['median']:.4f}")
            print_info(f"  标准差：{stats['std']:.4f}")
            print_info(f"  极差：{stats['range']:.4f}")
            print_info(f"  25% 分位数：{stats['quartiles']['25%']:.4f}")
            print_info(f"  75% 分位数：{stats['quartiles']['75%']:.4f}")
            return
        print_info(f"  唯一值数量：{stats['unique_count']}")
        print_info(f"  众数：{stats['mode']}")
        for value, count in stats["counts"].items():
            frequency = stats["frequencies"][value]
            print_info(f"    {value}: 频数 {count}，频率 {frequency:.2%}")

    # ------------------------------------------------------------------
    # 1. 数据导入
    # ------------------------------------------------------------------
    def menu_import(self):
        self._menu("数据导入", [
            ("导入 Excel 文件（选择工作表或批量导入）", self.import_excel),
            ("查看数据元数据", self.show_metadata),
            ("数据预览", self.preview_data),
            ("切换当前工作表", self.switch_sheet),
        ])

    def import_excel(self):
        path = self._ask_excel_path()
        names = data_loader.list_sheet_names(path)
        print_info(f"文件共包含 {len(names)} 个工作表：")
        for index, name in enumerate(names, start=1):
            print_info(f"  {index}. {name}")
        raw = ask_text("请输入要导入的工作表编号（多个用逗号分隔，如 1,3；输入 all 批量导入全部）: ")
        chosen = data_loader.parse_sheet_selection(raw, names)
        workbook = data_loader.load_sheets(path, chosen)
        self.workbook = workbook
        self.source_path = path
        self.active_sheet = chosen[0]
        self.df = workbook[chosen[0]].copy()
        self.format_rules = []
        print_info(f"已导入 {len(chosen)} 个工作表：{', '.join(chosen)}")
        print_info(f"当前工作表：{chosen[0]}（{len(self.df)} 行 × {len(self.df.columns)} 列）")

    def show_metadata(self):
        self._require_data()
        print_info(f"当前工作表：{self.active_sheet}（{len(self.df)} 行 × {len(self.df.columns)} 列）")
        print_info(data_loader.get_metadata(self.df).to_string(index=False))
        print_info("说明：唯一值不超过 10 个的数值字段视为分类字段；文本字段不作为分类字段。")

    def preview_data(self):
        self._require_data()
        rows = ask_int(f"请输入预览行数（默认 {self.preview_rows}）: ", 1, 100000,
                       default=self.preview_rows)
        self.preview_rows = rows
        self._show_df(self.df, f"数据预览（前 {rows} 行）：", max_rows=rows)

    def switch_sheet(self):
        if not self.workbook:
            raise ValueError("尚未导入任何工作表。")
        names = list(self.workbook.keys())
        print_info("已导入的工作表：")
        for index, name in enumerate(names, start=1):
            print_info(f"  {index}. {name}")
        raw = ask_text("请输入要切换的工作表编号: ")
        if not (raw.isdigit() and 1 <= int(raw) <= len(names)):
            raise ValueError("工作表编号无效。")
        name = names[int(raw) - 1]
        if name == self.active_sheet:
            print_info("该工作表已是当前工作表。")
            return
        if not ask_yes_no("切换工作表将丢弃当前工作数据中的修改，是否继续？"):
            return
        self.active_sheet = name
        self.df = self.workbook[name].copy()
        self.format_rules = []
        print_info(f"已切换到工作表：{name}")

    # ------------------------------------------------------------------
    # 2. 数据格式操作
    # ------------------------------------------------------------------
    def menu_format(self):
        self._menu("数据格式操作", [
            ("行列转换（行转列 / 列转行）", self.menu_transform),
            ("数据格式化（枚举替换、数值、日期、字符串）", self.menu_formatting),
        ])

    def menu_transform(self):
        self._menu("行列转换", [
            ("行转列（按关键字段聚合值字段）", self.rows_to_columns_flow),
            ("列转行（逐行输出，固定使用逗号分隔）", self.columns_to_rows_flow),
        ])

    def rows_to_columns_flow(self):
        self._require_data()
        key = self._ask_column(self.df, "请选择聚合关键字段（编号或字段名）: ")
        value = self._ask_column(self.df, "请选择需要合并的值字段（编号或字段名）: ")
        delimiter = self._choose("请选择值之间的分隔符:", DELIMITERS)
        connector = ask_text("请输入中间连接符（直接回车留空）: ", allow_empty=True)
        prefix = ask_text("请输入每个值的前缀（直接回车留空）: ", allow_empty=True)
        suffix = ask_text("请输入每个值的后缀（直接回车留空）: ", allow_empty=True)
        result = dp.rows_to_columns(self.df, key, value, delimiter, connector, prefix, suffix)
        self._show_df(result, "行转列结果：")
        self.history.add("行转列", f"关键字段={key}, 值字段={value}, 分隔符={delimiter!r}", result)

    def columns_to_rows_flow(self):
        self._require_data()
        columns = self._ask_columns(self.df, "请选择要转换的字段（编号或字段名，多个用逗号分隔，输入 all 选择全部）: ")
        mark = self._choose("请选择文本标记方式:", TEXT_MARK_OPTIONS)
        connector = ask_text("请输入中间连接符（直接回车留空）: ", allow_empty=True)
        prefix = ask_text("请输入每个值的前缀（直接回车留空）: ", allow_empty=True)
        suffix = ask_text("请输入每个值的后缀（直接回车留空）: ", allow_empty=True)
        result = dp.columns_to_rows(self.df, columns, mark, prefix, suffix, connector)
        self._show_df(result, "列转行结果（逗号分隔）：")
        self.history.add("列转行", f"字段={', '.join(map(str, columns))}, 文本标记={mark}", result)

    def menu_formatting(self):
        self._menu("数据格式化", [
            ("枚举值替换（输入 原值=新值 映射）", self.enum_rule_flow),
            ("数值格式化（小数位 / 百分比 / 科学计数法）", self.number_rule_flow),
            (DATE_LABEL, self.date_rule_flow),
            ("字符串处理（大小写、空格、特殊字符）", self.string_rule_flow),
            ("查看待应用的格式规则", self.show_rules),
            ("将待应用规则应用到当前数据", self.apply_rules),
            ("清空待应用规则", self.clear_rules),
        ])

    def _add_rule(self, rule):
        self._require_data()
        preview_source = self.df.head(self.preview_rows)
        preview = dp.apply_format_rules(preview_source, self.format_rules + [rule])
        self.format_rules.append(rule)
        print_info(f"已添加规则：{dp.describe_format_rule(rule)}")
        self._show_df(preview, "规则预览（当前数据前若干行）：", max_rows=self.preview_rows)

    def enum_rule_flow(self):
        self._require_data()
        column = self._ask_column(self.df, "请选择要替换的字段（编号或字段名）: ")
        text = ask_text("请输入映射关系（格式：原值=新值，多组之间用分号或逗号分隔）: ")
        mapping = parse_mapping(text)
        self._add_rule({"op": "enum", "column": column, "mapping": mapping})

    def number_rule_flow(self):
        self._require_data()
        columns = self._ask_columns(self.df, "请选择数值字段（编号或字段名，多个用逗号分隔）: ", numeric_only=True)
        decimals = ask_int("请输入小数位数（0-10，默认 2）: ", 0, 10, default=2)
        mode = self._choose("请选择数值格式:", NUMBER_MODE_OPTIONS)
        self._add_rule({"op": "number", "columns": columns, "decimals": decimals, "mode": mode})

    def date_rule_flow(self):
        self._require_data()
        column = self._ask_column(self.df, "请选择日期字段（编号或字段名）: ")
        print_info("日期将统一输出为 ISO 8601 格式（YYYY-MM-DD），无法解析的值保持原样。")
        self._add_rule({"op": "date", "column": column})

    def string_rule_flow(self):
        self._require_data()
        column = self._ask_column(self.df, "请选择文本字段（编号或字段名）: ")
        mode = self._choose("请选择字符串处理方式:", STRING_MODE_OPTIONS)
        self._add_rule({"op": "string", "column": column, "mode": mode})

    def show_rules(self):
        if not self.format_rules:
            print_info("当前没有待应用的格式规则。")
            return
        print_info("待应用的格式规则：")
        for index, rule in enumerate(self.format_rules, start=1):
            print_info(f"  {index}. {dp.describe_format_rule(rule)}")

    def apply_rules(self):
        self._require_data()
        if not self.format_rules:
            raise ValueError("当前没有待应用的格式规则。")
        result = dp.apply_format_rules(self.df, self.format_rules)
        summary = "; ".join(dp.describe_format_rule(rule) for rule in self.format_rules)
        self.df = result
        self.format_rules = []
        print_info("格式规则已应用到当前数据。")
        self.history.add("应用格式规则", summary, result)

    def clear_rules(self):
        if not self.format_rules:
            print_info("当前没有待应用的格式规则。")
            return
        if ask_yes_no("确认清空全部待应用的格式规则？"):
            self.format_rules = []
            print_info("已清空格式规则。")

    # ------------------------------------------------------------------
    # 3. 数据内容清洗
    # ------------------------------------------------------------------
    def menu_clean(self):
        self._menu("数据内容清洗", [
            ("缺失值统计（按记录维度）", self.missing_stats_flow),
            ("删除缺失记录", self.delete_missing_flow),
            ("缺失值填充（仅数值字段）", self.fill_missing_flow),
            ("IQR 异常值检测与处理", self.iqr_outlier_flow),
            ("Z-score 标准化与异常值处理", self.zscore_flow),
        ])

    def missing_stats_flow(self):
        self._require_data()
        summary = dp.missing_record_summary(self.df)
        print_info("缺失值统计（按记录维度）：")
        print_info(f"  总记录数：{summary['total_records']}")
        print_info(f"  含缺失值的记录数：{summary['records_with_missing']}")
        print_info(f"  完整记录数：{summary['complete_records']}")
        print_info(f"  含缺失值记录占比：{summary['missing_record_ratio']:.2%}")
        self.history.add("缺失值统计", f"总记录数={summary['total_records']}, "
                         f"含缺失记录={summary['records_with_missing']}", summary)

    def delete_missing_flow(self):
        self._require_data()
        how = self._choose("请选择删除方式:", [
            ("any", "删除含任意缺失值的记录"),
            ("all", "仅删除全部字段均缺失的记录"),
        ])
        result = dp.delete_missing_records(self.df, how)
        removed = len(self.df) - len(result)
        print_info(f"将删除 {removed} 条记录，剩余 {len(result)} 条。")
        if removed == 0:
            return
        if not ask_yes_no("是否确认删除？"):
            return
        self.df = result
        self.history.add("删除缺失记录", f"删除方式={how}, 删除记录数={removed}", result)

    def fill_missing_flow(self):
        self._require_data()
        column = self._ask_column(self.df, "请选择要填充的数值字段（编号或字段名）: ", numeric_only=True)
        method = self._choose("请选择填充方式:", FILL_OPTIONS)
        if method == "custom":
            value = ask_float("请输入自定义填充值: ")
            method_arg = f"custom:{value}"
        else:
            method_arg = method
        result = dp.handle_missing_values_fill(self.df, column, method_arg)
        filled = int(self.df[column].isna().sum())
        self.df = result
        print_info(f"字段 {column} 已完成填充，共填充 {filled} 个缺失值。")
        self.history.add("缺失值填充", f"字段={column}, 方法={method_arg}, 填充数={filled}", result)

    def iqr_outlier_flow(self):
        self._require_data()
        column = self._ask_column(self.df, "请选择要检测的数值字段（编号或字段名）: ", numeric_only=True)
        lower, upper = dp.iqr_bounds(self.df[column])
        outliers = analysis.detect_outliers_iqr(self.df, column)
        ratio = len(outliers) / len(self.df) if len(self.df) else 0.0
        print_info(f"IQR 边界：下界 {lower:.4f}，上界 {upper:.4f}")
        print_info(f"异常值数量：{len(outliers)}（占比 {ratio:.2%}）")
        if len(outliers):
            self._show_df(outliers, "异常值记录：")
        action = self._choose("请选择异常值处理方式:", [
            ("none", "不处理"),
            ("mark", "标记（新增 字段_outlier 标记列）"),
            ("replace", "替换异常值"),
        ])
        if action == "mark":
            self.df = dp.mark_outliers(self.df, column, "iqr")
            print_info("异常值已标记。")
        elif action == "replace":
            strategy = self._choose("请选择替换策略:", OUTLIER_STRATEGY_OPTIONS)
            self.df = dp.replace_outliers(self.df, column, "iqr", strategy)
            print_info("异常值已替换。")
        self.history.add("IQR异常值检测", f"字段={column}, 异常值数={len(outliers)}, 处理={action}", outliers)

    def zscore_flow(self):
        self._require_data()
        column = self._ask_column(self.df, "请选择数值字段（编号或字段名）: ", numeric_only=True)
        threshold = ask_float("请输入 Z-score 阈值（如 3，必须大于 0）: ", positive=True)
        in_place = ask_yes_no("是否用标准化值覆盖原字段？（否则新增 字段_zscore 列）")
        result = dp.zscore_normalize(self.df, column, threshold, in_place)
        flag_column = f"{column}_zscore_outlier"
        count = int(result[flag_column].sum())
        self.df = result
        print_info(f"Z-score 标准化完成，阈值 {threshold}，异常值数量：{count}。")
        if not in_place and ask_yes_no("是否基于 Z-score 异常值进行替换处理？"):
            strategy = self._choose("请选择替换策略:", OUTLIER_STRATEGY_OPTIONS)
            self.df = dp.replace_outliers(self.df, column, "zscore", strategy, threshold)
            print_info("异常值已替换。")
        self.history.add("Z-score标准化", f"字段={column}, 阈值={threshold}, 异常值数={count}, 覆盖原字段={in_place}",
                         result[[column, flag_column]])

    # ------------------------------------------------------------------
    # 4. 统计分析
    # ------------------------------------------------------------------
    def menu_stats(self):
        self._menu("统计分析", [
            ("描述性统计", self.descriptive_flow),
            ("数据分布分析（频数分布表）", self.distribution_flow),
            ("字段相关系数（Pearson / Spearman）", self.correlation_flow),
        ])

    def descriptive_flow(self):
        self._require_data()
        columns = self._ask_columns(self.df, "请选择要统计的字段（编号或字段名，多个用逗号分隔，输入 all 统计全部）: ")
        results = {}
        for column in columns:
            data_type = dp.field_data_type(self.df[column])
            if data_type in ("text", "date"):
                unique_count = int(self.df[column].nunique(dropna=True))
                label = "文本字段" if data_type == "text" else "日期字段"
                print_info(f"\n字段：{column}（{label}，不作为分类字段统计）")
                print_info(f"  唯一值数量：{unique_count}")
                results[str(column)] = {"unique_count": unique_count}
                continue
            stats = analysis.get_descriptive_stats(self.df, column)
            self._print_stats(column, stats)
            results[str(column)] = stats
        self.history.add("描述性统计", f"字段={', '.join(map(str, columns))}", results)

    def distribution_flow(self):
        self._require_data()
        column = self._ask_column(self.df, "请选择数值字段（编号或字段名）: ", numeric_only=True)
        bins = ask_int("请输入分箱数量（2-100，默认 10）: ", 2, 100, default=10)
        method = self._choose("请选择分箱方式:", BIN_METHOD_OPTIONS)
        table = analysis.frequency_distribution(self.df, column, bins, method)
        self._show_df(table, "频数分布表：", max_rows=100)
        self.history.add("频数分布", f"字段={column}, 分箱数={bins}, 方式={method}", table)

    def correlation_flow(self):
        self._require_data()
        columns = self._ask_columns(self.df, "请选择参与分析的数值字段（至少 2 个，多个用逗号分隔）: ", numeric_only=True)
        method = self._choose("请选择相关系数方法:", CORR_METHOD_OPTIONS)
        matrix = analysis.correlation_matrix(self.df, columns, method)
        rounded = matrix.round(4)
        self._show_df(rounded.reset_index().rename(columns={"index": "字段"}), f"{method} 相关系数矩阵：")
        self.history.add("相关系数", f"方法={method}, 字段={', '.join(map(str, columns))}",
                         rounded.reset_index().rename(columns={"index": "字段"}))

    # ------------------------------------------------------------------
    # 5. 数据拆分与导出
    # ------------------------------------------------------------------
    def menu_export(self):
        self._menu("数据拆分与导出", [
            ("查看按分类字段拆分的分布", self.split_preview_flow),
            ("按分类字段拆分并导出为 Excel 文件", self.split_excel_flow),
            ("按分类字段拆分并批量导出为 CSV", self.split_csv_flow),
            ("导出当前数据", self.export_current_flow),
        ])

    def _ask_split_groups(self):
        self._require_data()
        column = self._ask_column(self.df, "请选择拆分字段（分类字段，编号或字段名）: ")
        if dp.is_numerical_stat_field(self.df[column]):
            if not ask_yes_no("该字段为数值字段（唯一值超过 10 个），通常不适合作为拆分字段，是否继续？"):
                print_info("已取消拆分操作。")
                return None, None
        groups = exporter.split_by_field(self.df, column)
        if len(groups) > exporter.MAX_SPLIT_GROUPS:
            raise ValueError(f"拆分组数为 {len(groups)}，超过上限 {exporter.MAX_SPLIT_GROUPS}，请选择取值更少的字段。")
        return column, groups

    def split_preview_flow(self):
        column, groups = self._ask_split_groups()
        if groups is None:
            return
        print_info(f"按字段 {column} 拆分，共 {len(groups)} 组：")
        for category, group in groups.items():
            print_info(f"  {category}: {len(group)} 行")

    def _ask_formatter(self):
        if self.format_rules and ask_yes_no("是否在导出时应用已配置的格式化规则？"):
            rules = list(self.format_rules)
            return lambda frame: dp.apply_format_rules(frame, rules)
        return None

    def split_excel_flow(self):
        column, groups = self._ask_split_groups()
        if groups is None:
            return
        directory = ask_text("请输入导出目录: ")
        formatter = self._ask_formatter()
        results = exporter.export_split_excel(groups, directory, formatter)
        print_info("导出完成，分类取值与工作表名称对应关系如下：")
        for item in results:
            print_info(f"  分类 [{item['category']}] -> 工作表 [{item['sheet']}] -> 文件 {item['file']}")
        self.history.add("拆分导出Excel", f"字段={column}, 文件数={len(results)}, 目录={directory}",
                         pd.DataFrame(results))

    def split_csv_flow(self):
        column, groups = self._ask_split_groups()
        if groups is None:
            return
        directory = ask_text("请输入导出目录: ")
        delimiter = self._choose("请选择 CSV 分隔符:", DELIMITERS)
        encoding = ask_text("请输入编码格式（默认 utf-8-sig）: ", default="utf-8-sig")
        exporter.validate_encoding(encoding)
        formatter = self._ask_formatter()
        if formatter:
            groups = {key: formatter(value) for key, value in groups.items()}
        paths = exporter.export_split_csv(groups, directory, delimiter, encoding)
        for path in paths:
            print_info(f"  已导出: {path}")
        self.history.add("拆分导出CSV", f"字段={column}, 文件数={len(paths)}, 目录={directory}",
                         "\n".join(paths))

    def export_current_flow(self):
        self._require_data()
        fmt = self._choose("请选择导出格式:", [("excel", "Excel (.xlsx)"), ("csv", "CSV")])
        path = ask_text("请输入导出文件路径（如 result 或 D:/out/result.xlsx）: ")
        ext = ".xlsx" if fmt == "excel" else ".csv"
        if not path.lower().endswith(ext):
            path += ext
        data = self.df
        formatter = self._ask_formatter()
        if formatter:
            data = formatter(data)
        if fmt == "excel":
            exporter.export_dataframe_excel(data, path)
        else:
            delimiter = self._choose("请选择 CSV 分隔符:", DELIMITERS)
            encoding = ask_text("请输入编码格式（默认 utf-8-sig）: ", default="utf-8-sig")
            exporter.export_dataframe_csv(data, path, delimiter, encoding)
        print_info(f"已导出到：{path}")
        self.history.add("导出当前数据", f"格式={fmt}, 路径={path}", data.head(self.preview_rows))

    # ------------------------------------------------------------------
    # 6. 历史记录
    # ------------------------------------------------------------------
    def menu_history(self):
        self._menu("历史记录", [
            ("查看历史记录列表", self.history_list),
            ("查看某条历史结果", self.history_show),
            ("保存历史结果到目录", self.history_save),
            ("加载历史结果目录", self.history_load),
        ])

    def history_list(self):
        print_info(self.history.format_list())

    def history_show(self):
        if len(self.history) == 0:
            raise ValueError("暂无历史记录。")
        record_id = ask_int("请输入要查看的历史记录编号: ", 1)
        print_info(self.history.format_record(record_id, max_rows=50))

    def history_save(self):
        if len(self.history) == 0:
            raise ValueError("暂无历史记录可保存。")
        directory = ask_text("请输入保存目录: ")
        count = self.history.save(directory)
        print_info(f"已保存 {count} 条历史记录到：{directory}")

    def history_load(self):
        directory = ask_text("请输入历史结果目录: ")
        count = self.history.load(directory)
        print_info(f"已加载 {count} 条历史记录。")
