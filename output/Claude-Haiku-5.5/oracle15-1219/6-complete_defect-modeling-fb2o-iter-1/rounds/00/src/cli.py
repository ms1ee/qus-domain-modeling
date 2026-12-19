"""Interactive command-line interface: menus, workflows and state management."""
import json
import os

import pandas as pd

from analysis import (
    BINNING_METHODS,
    CORRELATION_METHODS,
    OUTLIER_HANDLING_MODES,
    correlation,
    correlation_matrix,
    detect_outliers_iqr,
    frequency_distribution,
    get_descriptive_stats,
    get_iqr_bounds,
    handle_outliers,
    zscore_normalize,
)
from data_io import get_field_metadata, list_worksheets, preview_data, read_worksheets, worksheet_summary
from data_processor import (
    FILL_METHODS,
    STRING_MODES,
    column_to_row,
    drop_missing_fields,
    drop_missing_records,
    fill_missing_constant,
    format_numeric,
    handle_missing_values_fill,
    load_mapping_table,
    missing_statistics,
    process_strings,
    replace_enum_values,
    row_to_column,
    standardize_dates,
    validate_date_format,
)
from exporter import export_dataframe, export_split_workbooks
from history import HistoryManager
from models import FormattingRule, PreviewConfig, TransformationConfig
from prompts import (
    JumpRequest,
    ask_column,
    ask_columns,
    ask_float,
    ask_int,
    ask_nonempty,
    ask_option,
    ask_path,
    ask_text,
    ask_yes_no,
    parse_column_names,
    parse_index_selection,
    read_input,
)

TYPE_LABELS = {"numerical": "数值型", "categorical": "分类型", "date": "日期型"}
MARKING_KEYS = ["none", "single", "double"]
MARKING_LABELS = ["不加标记", "单引号 '", "双引号 \""]
DATE_CHOICES = [
    ("%Y-%m-%d", "格式 2024-01-31 (%Y-%m-%d)"),
    ("%Y/%m/%d", "格式 2024/01/31 (%Y/%m/%d)"),
    ("%Y年%m月%d日", "格式 2024年01月31日 (%Y年%m月%d日)"),
    ("%d/%m/%Y", "格式 31/01/2024 (%d/%m/%Y)"),
    (None, "自定义格式"),
]
FILL_CHOICES = list(FILL_METHODS) + ["constant"]
FILL_LABELS = {
    "mean": "均值填充",
    "median": "中位数填充",
    "mode": "众数填充",
    "ffill": "前向填充",
    "bfill": "后向填充",
    "constant": "常量填充",
}
OUTLIER_LABELS = {
    "mark": "标记异常值（新增标记列）",
    "clip": "截断到 IQR 边界",
    "nan": "替换为空值",
    "remove": "删除异常值所在记录",
}
BIN_LABELS = {"equal_width": "等宽分箱", "equal_frequency": "等频分箱"}
CORR_LABELS = {"pearson": "Pearson 相关系数", "spearman": "Spearman 等级相关系数"}


def _fmt_params(params):
    return "; ".join(f"{k}={v}" for k, v in params.items())


class Application:
    """Command-line application controller holding the session state."""

    def __init__(self):
        self.workbook = {}
        self.source_path = None
        self.current_sheet = None
        self.df = None
        self.preview = PreviewConfig()
        self.transform = TransformationConfig()
        self.rule = FormattingRule()
        self.history = HistoryManager()
        self.sections = {
            1: self.menu_import,
            2: self.menu_format,
            3: self.menu_cleaning,
            4: self.menu_statistics,
            5: self.menu_export,
            6: self.menu_history,
        }
        pd.set_option("display.max_columns", None)
        pd.set_option("display.width", 200)

    # ------------------------------------------------------------ navigation

    def run(self):
        print("欢迎使用命令行数据预处理与分析工具")
        pending = None
        while True:
            try:
                if pending in (None, 0):
                    choice = self._choose_main()
                else:
                    choice = pending
                pending = None
                if choice == 0:
                    print("感谢使用，再见！")
                    return 0
                self.sections[choice]()
            except JumpRequest as jump:
                pending = jump.target
            except (EOFError, KeyboardInterrupt):
                print("\n程序已退出。")
                return 0

    def _choose_main(self):
        print("\n==================== 主菜单 ====================")
        print("1. 数据导入")
        print("2. 数据格式操作")
        print("3. 数据内容清洗")
        print("4. 统计分析")
        print("5. 数据拆分与导出")
        print("6. 历史记录")
        print("0. 退出程序")
        print("提示：在任意输入处输入 /编号（如 /4）可直接切换到对应功能，/0 返回主菜单。")
        while True:
            text = read_input("请输入功能编号: ")
            if text.isdigit() and 0 <= int(text) <= 6:
                return int(text)
            print("输入错误：请输入 0 至 6 之间的功能编号。")

    def _run_submenu(self, title, items):
        while True:
            print(f"\n----------- {title} -----------")
            for i, (label, _) in enumerate(items, 1):
                print(f"{i}. {label}")
            print("0. 返回主菜单")
            text = read_input("请选择操作编号: ")
            if text == "0":
                return
            if not (text.isdigit() and 1 <= int(text) <= len(items)):
                print("输入错误：请输入菜单中的有效编号。")
                continue
            self._execute(items[int(text) - 1][1])

    @staticmethod
    def _execute(action):
        try:
            action()
        except JumpRequest:
            raise
        except (EOFError, KeyboardInterrupt):
            raise
        except Exception as exc:
            print(f"操作失败：{exc}")

    def _require_data(self):
        if self.df is None:
            print("错误：尚未导入数据，请先执行“数据导入”功能。")
            return False
        return True

    def _finish(self, operation, params, result, allow_set=True):
        """Show a result, record history, and optionally set it as working data or export it."""
        n = min(self.preview.rowLimitN, len(result))
        print(f"\n【{operation}】结果：{len(result)} 行 × {len(result.columns)} 列，预览前 {n} 行：")
        print(result.head(n).to_string(index=False))
        record = self.history.add(operation, _fmt_params(params), result.head(200).to_string(index=False))
        if allow_set and ask_yes_no("是否将该结果设为当前工作数据", default=True):
            self.df = result
            print("已更新当前工作数据。")
        if ask_yes_no("是否将该结果导出为 Excel 文件", default=False):
            path = ask_nonempty("请输入导出文件路径（.xlsx）")
            record.savedPath = export_dataframe(result, path, self.current_sheet or "数据")
            print(f"已导出至：{record.savedPath}")

    # ------------------------------------------------------------ 1. data import

    def menu_import(self):
        self._run_submenu("数据导入", [
            ("导入 Excel 文件（.xlsx/.xls，可选择或批量导入工作表）", self.import_file),
            ("显示当前数据元信息（字段、类型、缺失比例）", self.show_metadata),
            ("数据预览", self.preview_data),
            ("切换当前工作表", self.switch_sheet),
        ])

    def import_file(self):
        path = ask_path("请输入 Excel 文件路径（.xlsx/.xls）")
        names = list_worksheets(path)
        print(f"该文件共包含 {len(names)} 个工作表：")
        for i, name in enumerate(names, 1):
            print(f"  {i}. {name}")
        text = ask_nonempty("请输入要导入的工作表编号（多个用逗号分隔，输入 all 导入全部）")
        selected = [names[i] for i in parse_index_selection(text, len(names))]
        data = read_worksheets(path, selected)
        self.workbook = data
        self.source_path = path
        self.current_sheet = selected[0]
        self.df = data[selected[0]]
        for name in selected:
            summary = worksheet_summary(name, data[name])
            print(f"  工作表“{name}”：{summary['rowCount']} 行，{summary['columnCount']} 列")
        print(f"导入完成，当前工作表为“{self.current_sheet}”。")
        self.history.add("数据导入", _fmt_params({"file": path, "sheets": ",".join(selected)}))

    def show_metadata(self):
        if not self._require_data():
            return
        print(f"当前工作表：{self.current_sheet}    行数：{len(self.df)}    列数：{len(self.df.columns)}")
        rows = [
            {
                "字段名": meta["name"],
                "数据类型": TYPE_LABELS.get(meta["dataType"], meta["dataType"]),
                "缺失比例": f"{meta['missingRatio']:.2%}",
            }
            for meta in get_field_metadata(self.df)
        ]
        print(pd.DataFrame(rows).to_string(index=False))

    def preview_data(self):
        if not self._require_data():
            return
        n = ask_int("请输入预览行数", 1, 1000, default=self.preview.rowLimitN)
        self.preview.rowLimitN = n
        print(preview_data(self.df, n).to_string(index=False))

    def switch_sheet(self):
        if not self.workbook:
            print("错误：尚未导入数据，请先导入 Excel 文件。")
            return
        names = list(self.workbook)
        index = ask_option("请选择要切换到的工作表", names)
        self.current_sheet = names[index]
        self.df = self.workbook[self.current_sheet]
        print(f"当前工作表已切换为“{self.current_sheet}”。")

    # ------------------------------------------------------------ 2. format operations

    def menu_format(self):
        self._run_submenu("数据格式操作", [
            ("行转列（按键聚合values）", self.op_row_to_column),
            ("列转行（逐行文本输出，可加文本标记）", self.op_column_to_row),
            ("枚举值替换（使用映射表）", self.op_enum_replace),
            ("数值格式化（小数位数 / 百分比 / 科学计数法）", self.op_number_format),
            ("日期标准化", self.op_date_standardize),
            ("字符串处理（大小写 / 去空格 / 过滤特殊字符）", self.op_string_process),
            ("设置导出时使用的格式化规则", self.op_set_rule),
        ])

    def op_row_to_column(self):
        if not self._require_data():
            return
        key = ask_column("请选择聚合键字段", self.df)
        value = ask_column("请选择要聚合的值字段", self.df)
        delimiter = ask_text("请输入值之间的分隔符", default=self.transform.delimiter)
        prefix = ask_text("请输入每个值的前缀（可留空）", default=self.transform.prefix)
        suffix = ask_text("请输入每个值的后缀（可留空）", default=self.transform.suffix)
        self.transform.delimiter = delimiter
        self.transform.prefix = prefix
        self.transform.suffix = suffix
        result = row_to_column(self.df, key, value, delimiter, prefix, suffix)
        self._finish("行转列", {"key": key, "value": value, "delimiter": delimiter,
                                "prefix": prefix, "suffix": suffix}, result)

    def op_column_to_row(self):
        if not self._require_data():
            return
        columns = ask_columns("请选择要转换的字段（多个字段用逗号分隔）", self.df)
        delimiter = ask_text("请输入字段内容之间的分隔符", default=self.transform.delimiter)
        connector = ask_text("请输入字段名与值之间的连接符（留空则仅输出值）", default=self.transform.connector)
        prefix = ask_text("请输入每个输出片段的前缀（可留空）", default=self.transform.prefix)
        suffix = ask_text("请输入每个输出片段的后缀（可留空）", default=self.transform.suffix)
        marking = MARKING_KEYS[ask_option("请选择文本标记方式", MARKING_LABELS)]
        self.transform.delimiter = delimiter
        self.transform.connector = connector
        self.transform.prefix = prefix
        self.transform.suffix = suffix
        self.transform.textMarkingMode = marking
        result = column_to_row(self.df, columns, delimiter, connector, prefix, suffix, marking)
        self._finish("列转行", {"fields": ",".join(map(str, columns)), "delimiter": delimiter,
                                "connector": connector, "prefix": prefix, "suffix": suffix,
                                "textMarking": marking}, result)

    def op_enum_replace(self):
        if not self._require_data():
            return
        path = ask_path("请输入映射表文件路径（前两列为：原值、替换值；支持 .xlsx/.xls/.csv）")
        mapping = load_mapping_table(path)
        print(f"映射表共加载 {len(mapping)} 条映射规则。")
        column = ask_column("请选择要替换的字段", self.df)
        result = replace_enum_values(self.df, column, mapping)
        self._finish("枚举值替换", {"mapping": path, "field": column}, result)

    def op_number_format(self):
        if not self._require_data():
            return
        column = ask_column("请选择数值字段", self.df, numeric_only=True)
        places = ask_int("请输入小数位数", 0, 10, default=2)
        percent = ask_yes_no("是否转换为百分比格式（如 0.1234 显示为 12.34%）", default=False)
        scientific = False if percent else ask_yes_no("是否使用科学计数法", default=False)
        result = format_numeric(self.df, column, places, percent, scientific)
        self._finish("数值格式化", {"field": column, "decimalPlaces": places,
                                    "percentage": percent, "scientific": scientific}, result)

    def op_date_standardize(self):
        if not self._require_data():
            return
        column = ask_column("请选择日期字段", self.df)
        index = ask_option("请选择目标日期格式", [label for _, label in DATE_CHOICES])
        fmt = DATE_CHOICES[index][0]
        if fmt is None:
            fmt = ask_nonempty("请输入自定义日期格式（如 %Y-%m-%d %H:%M）")
        fmt = validate_date_format(fmt)
        result = standardize_dates(self.df, column, fmt)
        self._finish("日期标准化", {"field": column, "dateFormat": fmt}, result)

    def op_string_process(self):
        if not self._require_data():
            return
        column = ask_column("请选择要处理的字段", self.df)
        keys = list(STRING_MODES)
        index = ask_option("请选择字符串处理方式", [STRING_MODES[k] for k in keys])
        mode = keys[index]
        result = process_strings(self.df, column, mode)
        self._finish("字符串处理", {"field": column, "mode": mode}, result)

    def _rule_text(self):
        r = self.rule
        places = r.decimalPlaces if r.decimalPlaces is not None else "未设置"
        return (
            f"小数位数={places}；"
            f"百分比={'是' if r.percentageFormat else '否'}；"
            f"科学计数法={'是' if r.scientificNotation else '否'}；"
            f"日期格式={r.dateFormat or '未设置'}；"
            f"字符串处理={STRING_MODES.get(r.stringProcessingMode, '未设置')}"
        )

    def op_set_rule(self):
        print(f"当前导出格式化规则：{self._rule_text()}")
        text = ask_text("请输入导出时数值保留的小数位数（0-10，输入 none 清除，留空保持不变）", default="")
        if text.lower() == "none":
            self.rule.decimalPlaces = None
        elif text:
            if not (text.isdigit() and 0 <= int(text) <= 10):
                raise ValueError("小数位数应为 0 至 10 之间的整数。")
            self.rule.decimalPlaces = int(text)
        self.rule.percentageFormat = ask_yes_no("导出时是否使用百分比格式", default=self.rule.percentageFormat)
        if self.rule.percentageFormat:
            self.rule.scientificNotation = False
        else:
            self.rule.scientificNotation = ask_yes_no("导出时是否使用科学计数法",
                                                      default=self.rule.scientificNotation)
        text = ask_text("请输入统一日期格式（如 %Y-%m-%d，输入 none 清除，留空保持不变）", default="")
        if text.lower() == "none":
            self.rule.dateFormat = None
        elif text:
            self.rule.dateFormat = validate_date_format(text)
        keys = list(STRING_MODES)
        index = ask_option("请选择字符串处理方式（导出时应用）",
                           ["保持不变", "清除设置"] + [STRING_MODES[k] for k in keys])
        if index == 1:
            self.rule.stringProcessingMode = None
        elif index >= 2:
            self.rule.stringProcessingMode = keys[index - 2]
        print(f"规则已更新：{self._rule_text()}")

    # ------------------------------------------------------------ 3. data cleaning

    def menu_cleaning(self):
        self._run_submenu("数据内容清洗", [
            ("缺失值统计（按字段与记录）", self.op_missing_stats),
            ("删除缺失值（记录或字段）", self.op_drop_missing),
            ("填充缺失值", self.op_fill_missing),
            ("IQR 异常值检测", self.op_outlier_detect),
            ("异常值处理（标记 / 替换 / 删除）", self.op_outlier_handle),
            ("Z-score 标准化转换", self.op_zscore),
        ])

    def op_missing_stats(self):
        if not self._require_data():
            return
        field_stats, record_stats = missing_statistics(self.df)
        print("字段维度缺失统计：")
        print(field_stats.to_string())
        print("\n记录维度缺失统计：")
        for key, value in record_stats.items():
            if isinstance(value, float):
                print(f"  {key}：{value:.2%}")
            else:
                print(f"  {key}：{value}")
        self.history.add("缺失值统计", _fmt_params({"sheet": self.current_sheet}),
                         field_stats.to_string() + "\n" + json.dumps(record_stats, ensure_ascii=False))

    def op_drop_missing(self):
        if not self._require_data():
            return
        index = ask_option("请选择删除方式", ["删除含缺失值的记录", "删除缺失率达到阈值的字段"])
        if index == 0:
            text = ask_text("请输入用于判断缺失的字段（多个用逗号分隔，留空表示全部字段）", default="")
            columns = parse_column_names(text, self.df) if text else None
            result = drop_missing_records(self.df, columns)
            params = {"mode": "records", "fields": ",".join(map(str, columns)) if columns else "全部字段"}
        else:
            threshold = ask_float("请输入缺失率阈值（0 < 阈值 <= 1）", 0.0, 1.0, default=1.0)
            result = drop_missing_fields(self.df, threshold)
            params = {"mode": "fields", "threshold": threshold}
        self._finish("删除缺失值", params, result)

    def op_fill_missing(self):
        if not self._require_data():
            return
        column = ask_column("请选择要填充的字段", self.df)
        index = ask_option("请选择填充方式", [FILL_LABELS[m] for m in FILL_CHOICES])
        method = FILL_CHOICES[index]
        if method == "constant":
            value = ask_nonempty("请输入填充常量")
            result = fill_missing_constant(self.df, column, value)
        else:
            result = handle_missing_values_fill(self.df, column, method)
        self._finish("填充缺失值", {"field": column, "method": method}, result)

    def op_outlier_detect(self):
        if not self._require_data():
            return
        column = ask_column("请选择数值字段", self.df, numeric_only=True)
        q1, q3, lower, upper = get_iqr_bounds(self.df, column)
        outliers = detect_outliers_iqr(self.df, column)
        total = len(self.df)
        print(f"Q1={q1:.4f}  Q3={q3:.4f}  下界={lower:.4f}  上界={upper:.4f}")
        ratio = len(outliers) / total if total else 0.0
        print(f"检测到异常值 {len(outliers)} 条（占比 {ratio:.2%}）")
        if len(outliers):
            print(outliers.head(self.preview.rowLimitN).to_string(index=False))
        self.history.add("IQR异常值检测", _fmt_params({"field": column, "lower": lower, "upper": upper}),
                         outliers.head(200).to_string(index=False))
        if len(outliers) and ask_yes_no("是否将异常值记录导出为 Excel 文件", default=False):
            path = ask_nonempty("请输入导出文件路径（.xlsx）")
            print(f"已导出至：{export_dataframe(outliers, path, self.current_sheet or '数据')}")

    def op_outlier_handle(self):
        if not self._require_data():
            return
        column = ask_column("请选择数值字段", self.df, numeric_only=True)
        index = ask_option("请选择异常值处理方式", [OUTLIER_LABELS[m] for m in OUTLIER_HANDLING_MODES])
        mode = OUTLIER_HANDLING_MODES[index]
        result = handle_outliers(self.df, column, mode)
        self._finish("异常值处理", {"field": column, "handling": mode}, result)

    def op_zscore(self):
        if not self._require_data():
            return
        column = ask_column("请选择数值字段", self.df, numeric_only=True)
        result = zscore_normalize(self.df, column)
        self._finish("Z-score标准化", {"field": column}, result)

    # ------------------------------------------------------------ 4. statistics

    def menu_statistics(self):
        self._run_submenu("统计分析", [
            ("描述性统计（数值字段 / 分类字段）", self.op_descriptive),
            ("频数分布（等宽 / 等频分箱）", self.op_distribution),
            ("字段间相关系数（Pearson / Spearman）", self.op_correlation),
        ])

    def op_descriptive(self):
        if not self._require_data():
            return
        column = ask_column("请选择要统计的字段", self.df)
        stats = get_descriptive_stats(self.df, column)
        if "mean" in stats:
            print(f"字段“{column}”（数值型）描述性统计：")
            print(f"  均值：{stats['mean']:.4f}")
            print(f"  中位数：{stats['median']:.4f}")
            print(f"  标准差：{stats['std']:.4f}")
            print(f"  极差：{stats['range']:.4f}")
            print(f"  下四分位数 Q1（25%）：{stats['quartiles']['25%']:.4f}")
            print(f"  上四分位数 Q3（75%）：{stats['quartiles']['75%']:.4f}")
        else:
            print(f"字段“{column}”（分类型）统计：唯一值数量 {stats['unique_count']}，众数：{stats['mode']}")
            table = pd.DataFrame({
                "频数": pd.Series(stats["counts"]),
                "频率": pd.Series(stats["frequencies"]),
            })
            print(table.to_string())
        self.history.add("描述性统计", _fmt_params({"field": column}),
                         json.dumps(stats, ensure_ascii=False, indent=2))

    def op_distribution(self):
        if not self._require_data():
            return
        column = ask_column("请选择数值字段", self.df, numeric_only=True)
        index = ask_option("请选择分箱方式", [BIN_LABELS[m] for m in BINNING_METHODS])
        method = BINNING_METHODS[index]
        bins = ask_int("请输入分箱数量", 1, 100, default=10)
        table = frequency_distribution(self.df, column, method, bins)
        self._finish("频数分布", {"field": column, "binningMethod": method, "binCount": bins},
                     table, allow_set=False)

    def op_correlation(self):
        if not self._require_data():
            return
        index = ask_option("请选择相关系数方法", [CORR_LABELS[m] for m in CORRELATION_METHODS])
        method = CORRELATION_METHODS[index]
        mode = ask_option("请选择计算方式", ["两个数值字段之间的相关系数", "全部数值字段的相关矩阵"])
        if mode == 0:
            x = ask_column("请选择第一个数值字段", self.df, numeric_only=True)
            y = ask_column("请选择第二个数值字段", self.df, numeric_only=True)
            value = correlation(self.df, x, y, method)
            text = f"{method} 相关系数（{x} 与 {y}）：{value:.4f}"
            print(text)
            self.history.add("相关系数", _fmt_params({"method": method, "x": x, "y": y}), text)
        else:
            matrix = correlation_matrix(self.df, method)
            print(matrix.round(4).to_string())
            self.history.add("相关矩阵", _fmt_params({"method": method}), matrix.round(4).to_string())

    # ------------------------------------------------------------ 5. split & export

    def menu_export(self):
        self._run_submenu("数据拆分与导出", [
            ("按分类字段拆分并导出为多个 Excel 文件", self.op_split_export),
            ("导出当前工作数据为 Excel 文件", self.op_export_current),
        ])

    def op_split_export(self):
        if not self._require_data():
            return
        field = ask_column("请选择拆分依据的字段（建议为分类字段）", self.df)
        count = int(self.df[field].nunique(dropna=False))
        print(f"该字段共有 {count} 个取值，将生成 {count} 个独立的 Excel 文件。")
        if count > 100 and not ask_yes_no("取值数量较多，是否继续", default=False):
            return
        output_dir = ask_text("请输入输出目录", default="output")
        apply_rule = ask_yes_no("导出时是否应用已配置的格式化规则", default=False)
        outputs = export_split_workbooks(self.df, field, output_dir, self.rule if apply_rule else None)
        for out in outputs:
            print(f"  工作表“{out.worksheetName}” -> {out.fileName}")
        print(f"共导出 {len(outputs)} 个文件。")
        self.history.add(
            "数据拆分导出",
            _fmt_params({"field": field, "applyFormatting": apply_rule}),
            "\n".join(f"{o.worksheetName}\t{o.fileName}" for o in outputs),
            os.path.abspath(output_dir),
        )

    def op_export_current(self):
        if not self._require_data():
            return
        path = ask_nonempty("请输入导出文件路径（.xlsx）")
        saved = export_dataframe(self.df, path, self.current_sheet or "数据")
        record = self.history.add("导出当前数据", _fmt_params({"sheet": self.current_sheet}), "", saved)
        print(f"已导出至：{record.savedPath}")

    # ------------------------------------------------------------ 6. history

    def menu_history(self):
        self._run_submenu("历史记录", [
            ("查看历史记录列表", self.op_view_history),
            ("查看某条记录的结果内容", self.op_view_detail),
            ("保存最近一次结果到文本文件", self.op_save_latest),
            ("保存历史记录到 JSON 文件", self.op_save_history),
            ("加载历史记录 JSON 文件并显示", self.op_load_history),
        ])

    @staticmethod
    def _print_records(records):
        for i, record in enumerate(records, 1):
            line = f"[{i}] {record.timestamp}  {record.operationType}  参数：{record.parameters}"
            if record.savedPath:
                line += f"  保存路径：{record.savedPath}"
            print(line)

    def op_view_history(self):
        records = self.history.records
        if not records:
            print("暂无历史记录。")
            return
        print(f"本次会话开始时间：{self.history.started_at}")
        self._print_records(records)

    def op_view_detail(self):
        records = self.history.records
        if not records:
            print("暂无历史记录。")
            return
        self._print_records(records)
        index = ask_int("请输入要查看的记录编号", 1, len(records))
        content = records[index - 1].resultContent
        print(content if content else "（该记录没有结果内容）")

    def op_save_latest(self):
        latest = self.history.latest()
        if latest is None or not latest.resultContent:
            print("没有可保存的结果。")
            return
        path = ask_nonempty("请输入保存路径（.txt）")
        latest.savedPath = HistoryManager.save_text(latest.resultContent, path)
        print(f"最近一次结果已保存至：{latest.savedPath}")

    def op_save_history(self):
        path = ask_nonempty("请输入历史记录保存路径（.json）")
        saved = self.history.save_to_file(path)
        print(f"历史记录已保存至：{saved}")

    def op_load_history(self):
        path = ask_path("请输入历史记录 JSON 文件路径")
        records = HistoryManager.load_from_file(path)
        print(f"共加载 {len(records)} 条历史记录：")
        self._print_records(records)
        if records and ask_yes_no("是否查看某条记录的结果内容", default=False):
            index = ask_int("请输入记录编号", 1, len(records))
            content = records[index - 1].resultContent
            print(content if content else "（该记录没有结果内容）")
