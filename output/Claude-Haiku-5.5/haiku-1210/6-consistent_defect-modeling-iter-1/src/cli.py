"""Interactive command-line interface and workflow orchestration."""

from __future__ import annotations

import os
from typing import Callable

import pandas as pd

import analysis
import data_processor as dp
import io_handler
import splitter
import transform
from history import OperationHistory
from utils import (
    ask,
    ask_column,
    ask_columns,
    ask_float,
    ask_int,
    ask_option,
    ask_path,
    ask_text,
    ask_yes_no,
    print_error,
    print_info,
    print_title,
)

TOP_PAGES = {
    "1": "import",
    "2": "format",
    "3": "clean",
    "4": "stats",
    "5": "split",
    "6": "history",
}
DELIMITER_OPTIONS = [("逗号 ,", ","), ("分号 ;", ";"), ("竖线 |", "|"), ("空格", " "), ("换行符", "\n")]
CSV_DELIMITER_OPTIONS = [("逗号 ,", ","), ("分号 ;", ";"), ("制表符", "\t"), ("竖线 |", "|")]
MARKING_OPTIONS = [("不加标记", "none"), ("单引号 '", "single"), ("双引号 \"", "double")]
ENCODING_OPTIONS = ["utf-8-sig", "utf-8", "gbk"]
NUMBER_FORMAT_OPTIONS = [("普通小数", "decimal"), ("百分比", "percent"), ("科学计数法", "scientific")]
DATE_FORMAT_OPTIONS = [("ISO 8601 日期 (YYYY-MM-DD)", "date"),
                       ("ISO 8601 日期时间 (YYYY-MM-DDTHH:MM:SS)", "datetime")]
STRING_OPTIONS = [("转为大写", "upper"), ("转为小写", "lower"), ("首字母大写", "title"),
                  ("去除首尾空格", "trim"), ("去除所有空格", "remove_spaces"),
                  ("过滤特殊字符", "filter_special")]
MAX_LISTED_CATEGORIES = 20
DEFAULT_OUTPUT_DIR = "output"


def _ask_pair(prompt: str, options: list[tuple[str, str]]) -> str:
    index = ask_option(prompt, [label for label, _ in options])
    return options[index][1]


class Application:
    def __init__(self) -> None:
        self.source_path: str | None = None
        self.sheet_names: list[str] = []
        self.datasets: dict[str, pd.DataFrame] = {}
        self.active_sheet: str | None = None
        self.formatting = dp.FormattingConfig()
        self.preview_rows = 10
        self.history = OperationHistory()
        self._pages: dict[str, Callable[[], str]] = {
            "main": self.page_main,
            "import": self.page_import,
            "format": self.page_format,
            "clean": self.page_clean,
            "stats": self.page_stats,
            "split": self.page_split,
            "history": self.page_history,
        }

    # ------------------------------------------------------------------ state
    @property
    def current_df(self) -> pd.DataFrame:
        return self.datasets[self.active_sheet]

    @current_df.setter
    def current_df(self, df: pd.DataFrame) -> None:
        self.datasets[self.active_sheet] = df

    def _require_data(self) -> bool:
        if self.active_sheet is None or self.active_sheet not in self.datasets:
            print_error("请先在【数据导入】中导入数据。")
            return False
        return True

    def _record(self, operation_type: str, result_text: str) -> None:
        self.history.add(operation_type, result_text, worksheet=self.active_sheet)

    def _numeric_columns(self) -> list:
        return [c for c in self.current_df.columns if dp.is_numeric_column(self.current_df[c])]

    # ------------------------------------------------------------ navigation
    def run(self) -> None:
        print_title("命令行数据预处理与分析工具")
        page = "main"
        while page != "exit":
            handler = self._pages.get(page, self.page_main)
            page = handler()
        print("感谢使用，再见！")

    def _choose(self, title: str, items: list[tuple[str, str]],
                back_label: str = "返回主菜单", back_target: str = "main") -> tuple[str, str]:
        print_title(title)
        for index, (label, _) in enumerate(items, 1):
            print(f"  {index}. {label}")
        print(f"  0. {back_label}")
        print("  提示：输入 #1~#6 直接切换功能（#1 数据导入 … #6 操作历史），#m 返回主菜单，q 退出程序。")
        while True:
            raw = ask("请输入编号：").lower()
            if raw == "q":
                return "nav", "exit"
            if raw == "#m":
                return "nav", "main"
            if raw.startswith("#") and raw[1:] in TOP_PAGES:
                return "nav", TOP_PAGES[raw[1:]]
            if raw == "0":
                return "nav", back_target
            if raw.isdigit() and 1 <= int(raw) <= len(items):
                return "act", items[int(raw) - 1][1]
            print_error(f"输入无效，请输入 0 到 {len(items)} 之间的编号，或 #1~#6、#m、q。")

    def _submenu(self, title: str, items: list[tuple[str, str]],
                 actions: dict[str, Callable[[], None]]) -> str:
        while True:
            kind, value = self._choose(title, items)
            if kind == "nav":
                return value
            try:
                actions[value]()
            except Exception as exc:  # keep the program running on any failed operation
                print_error(str(exc))

    def page_main(self) -> str:
        items = [
            ("数据导入", "import"),
            ("数据格式操作", "format"),
            ("数据内容清洗", "clean"),
            ("统计分析", "stats"),
            ("数据拆分与导出", "split"),
            ("操作历史", "history"),
        ]
        _, target = self._choose("主菜单", items, back_label="退出程序", back_target="exit")
        return target

    # ----------------------------------------------------------- data import
    def page_import(self) -> str:
        items = [
            ("导入 Excel 文件（.xlsx/.xls）", "import_file"),
            ("查看数据元数据", "metadata"),
            ("数据预览", "preview"),
            ("切换当前工作表", "switch"),
        ]
        actions = {
            "import_file": self.do_import_file,
            "metadata": self.do_metadata,
            "preview": self.do_preview,
            "switch": self.do_switch,
        }
        return self._submenu("数据导入", items, actions)

    def do_import_file(self) -> None:
        path = ask_path("请输入 Excel 文件路径（.xlsx/.xls）：", extensions=io_handler.SUPPORTED_EXTENSIONS)
        sheets = io_handler.list_worksheets(path)
        if not sheets:
            raise ValueError("该文件中没有工作表。")
        print_info(f"共发现 {len(sheets)} 个工作表。")
        mode = ask_option("请选择导入方式：", ["单个工作表", "指定多个工作表", "批量导入全部工作表"])
        if mode == 0:
            selected = [sheets[ask_option("请选择工作表：", sheets)]]
        elif mode == 1:
            selected = self._ask_sheet_indices(sheets)
        else:
            selected = list(sheets)

        datasets = io_handler.read_worksheets(path, selected)
        self.source_path = path
        self.sheet_names = sheets
        self.datasets = datasets
        self.active_sheet = selected[0]
        for name, df in datasets.items():
            info = io_handler.build_worksheet_info(name, df)
            print_info(f"工作表 '{info.name}'：{info.row_count} 行，{info.column_count} 列。")
        self._record("数据导入", f"文件：{os.path.basename(path)}；工作表：{', '.join(selected)}")

    def _ask_sheet_indices(self, sheets: list[str]) -> list[str]:
        while True:
            raw = ask_text("请输入工作表编号（多个用逗号分隔，如 1,3）：")
            tokens = [t.strip() for t in raw.replace("，", ",").split(",") if t.strip()]
            try:
                indices = [int(t) for t in tokens]
            except ValueError:
                print_error("工作表编号必须为整数。")
                continue
            if not indices or any(i < 1 or i > len(sheets) for i in indices):
                print_error(f"工作表编号无效，应为 1 到 {len(sheets)} 之间的整数。")
                continue
            selected: list[str] = []
            for index in indices:
                if sheets[index - 1] not in selected:
                    selected.append(sheets[index - 1])
            return selected

    def do_metadata(self) -> None:
        if not self._require_data():
            return
        df = self.current_df
        data_file = io_handler.build_data_file(self.source_path, len(self.sheet_names))
        info = io_handler.build_worksheet_info(self.active_sheet, df)
        print(f"文件名称：{data_file.file_name}    文件格式：{data_file.file_format}    "
              f"工作表数量：{data_file.worksheet_count}")
        print(f"当前工作表：{info.name}    行数：{info.row_count}    列数：{info.column_count}")
        fields = io_handler.analyze_fields(df)
        table = pd.DataFrame([{
            "字段名": f["name"],
            "数据类型": f["dataType"],
            "唯一值数量": f["distinctValueCount"],
            "缺失比例": f"{f['missingProportion']:.2%}",
            "是否分类字段": "是" if f["isCategorical"] else "否",
        } for f in fields])
        text = table.to_string(index=False)
        print(text)
        self._record("元数据查看", text)

    def do_preview(self) -> None:
        if not self._require_data():
            return
        rows = ask_int(f"请输入预览行数（默认 {self.preview_rows}）：",
                       default=self.preview_rows, min_value=1, max_value=10000)
        self.preview_rows = rows
        text = self.current_df.head(rows).to_string()
        print(text)
        self._record("数据预览", text)

    def do_switch(self) -> None:
        if not self.datasets:
            print_error("请先导入数据。")
            return
        names = list(self.datasets)
        index = ask_option("请选择要切换的工作表：", names)
        self.active_sheet = names[index]
        print_info(f"当前工作表已切换为 '{self.active_sheet}'。")

    # ------------------------------------------------------ format operations
    def page_format(self) -> str:
        items = [
            ("行列转换", "transform"),
            ("枚举值替换", "enum"),
            ("数值格式化", "number"),
            ("日期标准化（ISO 8601）", "date"),
            ("字符串处理", "string"),
            ("查看已配置的格式化规则", "rules"),
            ("清空格式化规则", "clear_rules"),
        ]
        actions = {
            "transform": self.do_transform,
            "enum": self.do_enum,
            "number": self.do_number,
            "date": self.do_date,
            "string": self.do_string,
            "rules": self.do_show_rules,
            "clear_rules": self.do_clear_rules,
        }
        return self._submenu("数据格式操作", items, actions)

    def do_transform(self) -> None:
        if not self._require_data():
            return
        df = self.current_df
        mode = ask_option("请选择转换模式：", ["行转列（按关键字段聚合值字段）",
                                             "列转行（逐行模式，分隔符固定为逗号）"])
        if mode == 0:
            key = ask_column(list(df.columns), "请选择聚合关键字段（编号或名称）：")
            value = ask_column([c for c in df.columns if c != key], "请选择值字段（编号或名称）：")
            delimiter = _ask_pair("请选择分隔符：", DELIMITER_OPTIONS)
            config = transform.TransformationConfig(
                mode=transform.ROW_TO_COLUMN,
                delimiter=delimiter,
                connector=ask_text("请输入连接符（可留空）：", allow_empty=True),
                prefix=ask_text("请输入前缀文本（可留空）：", allow_empty=True),
                suffix=ask_text("请输入后缀文本（可留空）：", allow_empty=True),
                aggregation_key=str(key),
                value_column=str(value),
            )
            result = transform.row_to_column(df, key, value, config)
            operation = "行转列"
        else:
            columns = ask_columns(list(df.columns), "请选择要转换的字段（多个用逗号分隔）：")
            marking = _ask_pair("请选择文本标记方式：", MARKING_OPTIONS)
            config = transform.TransformationConfig(
                mode=transform.COLUMN_TO_ROW,
                delimiter=transform.COLUMN_TO_ROW_DELIMITER,
                connector=ask_text("请输入连接符（可留空）：", allow_empty=True),
                prefix=ask_text("请输入前缀文本（可留空）：", allow_empty=True),
                suffix=ask_text("请输入后缀文本（可留空）：", allow_empty=True),
                text_marking=marking,
            )
            result = transform.column_to_row(df, columns, config)
            operation = "列转行"

        text = result.to_string(index=False)
        print(text)
        self._record(operation, text)
        self._offer_save_csv(result)

    def _offer_save_csv(self, df: pd.DataFrame) -> None:
        if not ask_yes_no("是否将结果保存为 CSV 文件？", default=False):
            return
        path = ask_text("请输入保存路径（如 result.csv）：")
        if not path.lower().endswith(".csv"):
            path += ".csv"
        try:
            df.to_csv(path, index=False, encoding="utf-8-sig")
        except OSError as exc:
            print_error(f"保存失败：{exc}")
            return
        print_info(f"结果已保存至 {os.path.abspath(path)}")

    def do_enum(self) -> None:
        if not self._require_data():
            return
        df = self.current_df
        column = ask_column(list(df.columns), "请选择要替换枚举值的字段（编号或名称）：")
        print_info("请输入映射关系，格式为 原值=新值，多个映射用逗号分隔，例如：男=1,女=0")
        while True:
            try:
                mapping = dp.parse_mapping_text(ask_text("请输入映射关系："))
                break
            except ValueError as exc:
                print_error(str(exc))
        self.current_df = dp.apply_enum_mapping(df, column, mapping)
        self.formatting.rules.append({"kind": "enum", "column": column, "mapping": mapping})
        self._record("枚举值替换", f"字段：{column}；映射：{mapping}")
        print_info("枚举值替换完成。")

    def do_number(self) -> None:
        if not self._require_data():
            return
        df = self.current_df
        numeric = self._numeric_columns()
        if not numeric:
            raise ValueError("当前工作表没有可格式化的数值字段。")
        column = ask_column(numeric, "请选择数值字段（编号或名称）：")
        decimals = ask_int("请输入小数位数（0-10，默认 2）：", default=2, min_value=0, max_value=10)
        number_format = _ask_pair("请选择数值格式：", NUMBER_FORMAT_OPTIONS)
        self.current_df = dp.format_numeric(df, column, decimals, number_format)
        self.formatting.decimal_places = decimals
        self.formatting.number_format = number_format
        self.formatting.rules.append({"kind": "number", "column": column,
                                      "decimal_places": decimals, "number_format": number_format})
        self._record("数值格式化", f"字段：{column}；小数位：{decimals}；格式：{number_format}")
        print_info("数值格式化完成。")

    def do_date(self) -> None:
        if not self._require_data():
            return
        df = self.current_df
        column = ask_column(list(df.columns), "请选择日期字段（编号或名称）：")
        date_format = _ask_pair("请选择日期格式：", DATE_FORMAT_OPTIONS)
        self.current_df = dp.standardize_dates(df, column, date_format)
        self.formatting.date_format = date_format
        self.formatting.rules.append({"kind": "date", "column": column, "date_format": date_format})
        self._record("日期标准化", f"字段：{column}；格式：{date_format}")
        print_info("日期标准化完成（无法解析的值保持原样）。")

    def do_string(self) -> None:
        if not self._require_data():
            return
        df = self.current_df
        column = ask_column(list(df.columns), "请选择文本字段（编号或名称）：")
        mode = _ask_pair("请选择字符串处理方式：", STRING_OPTIONS)
        self.current_df = dp.process_strings(df, column, mode)
        self.formatting.string_processing_mode = mode
        self.formatting.rules.append({"kind": "string", "column": column, "mode": mode})
        self._record("字符串处理", f"字段：{column}；模式：{mode}")
        print_info("字符串处理完成。")

    def do_show_rules(self) -> None:
        rules = self.formatting.rules
        if not rules:
            print_info("暂无已配置的格式化规则。")
            return
        for index, rule in enumerate(rules, 1):
            details = {k: v for k, v in rule.items() if k not in ("kind", "column")}
            print(f"  {index}. 类型：{rule['kind']}  字段：{rule['column']}  参数：{details}")

    def do_clear_rules(self) -> None:
        if not self.formatting.rules:
            print_info("暂无已配置的格式化规则。")
            return
        if ask_yes_no("确定清空已配置的格式化规则吗？（已应用到数据的结果不会撤销）", default=False):
            self.formatting.rules.clear()
            print_info("格式化规则已清空。")

    # ------------------------------------------------------ content cleaning
    def page_clean(self) -> str:
        items = [
            ("缺失值统计（记录维度）", "missing_stats"),
            ("缺失值处理（删除/填充）", "missing_handle"),
            ("异常值检测与处理", "outlier"),
            ("Z-score 标准化转换", "zscore"),
        ]
        actions = {
            "missing_stats": self.do_missing_stats,
            "missing_handle": self.do_missing_handle,
            "outlier": self.do_outlier,
            "zscore": self.do_zscore,
        }
        return self._submenu("数据内容清洗", items, actions)

    def do_missing_stats(self) -> None:
        if not self._require_data():
            return
        stats = dp.missing_record_stats(self.current_df)
        text = (f"记录总数：{stats['total_records']}\n"
                f"含缺失值的记录数：{stats['missing_records']}\n"
                f"缺失记录比例：{stats['missing_proportion']:.2%}")
        print(text)
        self._record("缺失值统计", text)

    def do_missing_handle(self) -> None:
        if not self._require_data():
            return
        df = self.current_df
        before = dp.missing_record_stats(df)
        choice = ask_option("请选择缺失值处理方式：", [
            "删除含缺失值的记录（全部字段）",
            "删除指定字段存在缺失的记录",
            "填充数值字段的缺失值",
        ])
        if choice == 0:
            result = dp.delete_missing_rows(df)
        elif choice == 1:
            columns = ask_columns(list(df.columns), "请选择用于判断缺失的字段（多个用逗号分隔）：")
            result = dp.delete_missing_rows(df, columns)
        else:
            numeric = self._numeric_columns()
            if not numeric:
                raise ValueError("当前工作表没有数值字段，无法进行填充。")
            column = ask_column(numeric, "请选择要填充的数值字段（编号或名称）：")
            method_index = ask_option("请选择填充方式：", ["均值", "中位数", "众数", "自定义数值"])
            if method_index < 3:
                method = ["mean", "median", "mode"][method_index]
            else:
                method = ask_float("请输入自定义填充值：")
            result = dp.handle_missing_values_fill(df, column, method)
        after = dp.missing_record_stats(result)
        self.current_df = result
        text = (f"处理前：记录 {before['total_records']} 条，含缺失 {before['missing_records']} 条；\n"
                f"处理后：记录 {after['total_records']} 条，含缺失 {after['missing_records']} 条。")
        print(text)
        self._record("缺失值处理", text)

    def _ask_positive_float(self, prompt: str, default: float) -> float:
        while True:
            value = ask_float(prompt, default=default)
            if value > 0:
                return value
            print_error("阈值必须为大于 0 的数字。")

    def do_outlier(self) -> None:
        if not self._require_data():
            return
        numeric = self._numeric_columns()
        if not numeric:
            raise ValueError("当前工作表没有数值字段，无法进行异常值检测。")
        df = self.current_df
        column = ask_column(numeric, "请选择要检测异常值的数值字段（编号或名称）：")
        method_index = ask_option("请选择异常值检测方法：", ["IQR（四分位距，1.5 倍 IQR）",
                                                          "Z-score（标准分数）"])
        method = "iqr" if method_index == 0 else "zscore"
        threshold = None
        if method == "zscore":
            threshold = self._ask_positive_float("请输入 Z-score 阈值（如 3）：", default=3.0)
        mode_index = ask_option("请选择异常值处理方式：", ["仅标记异常值（新增标记列）",
                                                        "替换异常值（截断至边界值）"])
        mode = "mark" if mode_index == 0 else "replace"

        lines: list[str] = []
        if method == "iqr":
            q1, q3, lower, upper = analysis.iqr_bounds(df, column)
            lines.append(f"Q1={q1:.4f}，Q3={q3:.4f}，下界={lower:.4f}，上界={upper:.4f}")
        result, count = analysis.handle_outliers(df, column, method, mode, threshold)
        lines.append(f"检测到异常值 {count} 个。")
        text = "\n".join(lines)
        print(text)
        if method == "iqr" and count:
            preview = analysis.detect_outliers_iqr(df, column).head(self.preview_rows)
            print(preview.to_string())
        self.current_df = result
        self._record("异常值检测", text)

    def do_zscore(self) -> None:
        if not self._require_data():
            return
        numeric = self._numeric_columns()
        if not numeric:
            raise ValueError("当前工作表没有数值字段，无法进行 Z-score 转换。")
        df = self.current_df
        column = ask_column(numeric, "请选择要进行 Z-score 标准化的数值字段（编号或名称）：")
        new_column = f"{column}_zscore"
        result = df.copy()
        result[new_column] = analysis.zscore_normalize(df, column)
        self.current_df = result
        text = f"已新增 Z-score 标准化列：{new_column}"
        print_info(text)
        self._record("Z-score 标准化", text)

    # ------------------------------------------------------- statistical analysis
    def page_stats(self) -> str:
        items = [
            ("描述性统计", "desc"),
            ("频数分布分析", "freq"),
            ("字段相关系数", "corr"),
        ]
        actions = {
            "desc": self.do_descriptive,
            "freq": self.do_frequency,
            "corr": self.do_correlation,
        }
        return self._submenu("统计分析", items, actions)

    def do_descriptive(self) -> None:
        if not self._require_data():
            return
        df = self.current_df
        choice = ask_option("请选择统计范围：", ["全部字段", "指定字段"])
        columns = list(df.columns) if choice == 0 else ask_columns(list(df.columns),
                                                                   "请选择字段（多个用逗号分隔）：")
        lines: list[str] = []
        for column in columns:
            try:
                stats = analysis.get_descriptive_stats(df, column)
            except ValueError as exc:
                lines.append(f"【{column}】{exc}")
                continue
            lines.extend(self._format_stats(column, df[column], stats))
        text = "\n".join(lines)
        print(text)
        self._record("描述性统计", text)

    def _format_stats(self, column, series: pd.Series, stats: dict) -> list[str]:
        if analysis.is_numerical_field(series):
            return [
                f"【{column}】数值字段",
                f"  均值：{stats['mean']:.4f}",
                f"  中位数：{stats['median']:.4f}",
                f"  标准差：{stats['std']:.4f}",
                f"  极差：{stats['range']:.4f}",
                f"  Q1（25%）：{stats['quartiles']['25%']:.4f}",
                f"  Q3（75%）：{stats['quartiles']['75%']:.4f}",
            ]
        if pd.api.types.is_numeric_dtype(series):
            lines = [f"【{column}】分类字段（唯一值 {stats['unique_count']} 个，众数：{stats['mode']}）"]
            items = list(stats["counts"].items())
            for value, count in items[:MAX_LISTED_CATEGORIES]:
                lines.append(f"  {value}: 频数 {count}，频率 {stats['frequencies'][value]:.2%}")
            if len(items) > MAX_LISTED_CATEGORIES:
                lines.append(f"  ...（仅显示前 {MAX_LISTED_CATEGORIES} 项）")
            return lines
        return [f"【{column}】非数值字段（唯一值 {stats['unique_count']} 个，众数：{stats['mode']}）"]

    def do_frequency(self) -> None:
        if not self._require_data():
            return
        numeric = self._numeric_columns()
        if not numeric:
            raise ValueError("当前工作表没有数值字段，无法生成频数分布。")
        column = ask_column(numeric, "请选择数值字段（编号或名称）：")
        method_index = ask_option("请选择分箱方式：", ["等宽分箱", "等频分箱"])
        method = "width" if method_index == 0 else "frequency"
        bins = ask_int("请输入分箱数（2-50，默认 10）：", default=10, min_value=2, max_value=50)
        table = analysis.frequency_distribution(self.current_df, column, method, bins)
        text = table.to_string(index=False)
        print(text)
        self._record("频数分布", text)

    def do_correlation(self) -> None:
        if not self._require_data():
            return
        df = self.current_df
        numeric = self._numeric_columns()
        if len(numeric) < 2:
            raise ValueError("至少需要两个数值字段才能计算相关系数。")
        method = "pearson" if ask_option("请选择相关系数方法：", ["Pearson", "Spearman"]) == 0 else "spearman"
        mode = ask_option("请选择计算方式：", ["两个字段的相关系数", "数值字段相关矩阵"])
        if mode == 0:
            first = ask_column(numeric, "请选择第一个字段（编号或名称）：")
            second = ask_column([c for c in numeric if c != first], "请选择第二个字段（编号或名称）：")
            result = analysis.calculate_correlation(df, first, second, method)
            text = (f"{result.field_a} 与 {result.field_b} 的 {result.method} 相关系数："
                    f"{result.coefficient:.4f}")
        else:
            text = analysis.correlation_matrix(df, method).round(4).to_string()
        print(text)
        self._record("相关系数分析", text)

    # ------------------------------------------------------ split and export
    def page_split(self) -> str:
        items = [("按字段取值拆分并导出", "split_export")]
        return self._submenu("数据拆分与导出", items, {"split_export": self.do_split})

    def _split_candidates(self) -> list:
        df = self.current_df
        candidates = []
        for column in df.columns:
            series = df[column]
            distinct = int(series.nunique(dropna=True))
            if distinct < 1 or distinct > splitter.MAX_SPLIT_VALUES:
                continue
            numeric = analysis.is_numeric_series(series)
            if (numeric and distinct <= analysis.CATEGORICAL_MAX_DISTINCT) or not numeric:
                candidates.append(column)
        return candidates

    def do_split(self) -> None:
        if not self._require_data():
            return
        candidates = self._split_candidates()
        if not candidates:
            raise ValueError("没有适合拆分的分类字段（取值数需在 1 到 100 之间）。")
        df = self.current_df
        field = ask_column(candidates, "请选择用于拆分的分类字段（编号或名称）：")
        parts = splitter.split_by_field(df, field)

        summary = pd.DataFrame([{"取值": k, "记录数": len(v)} for k, v in parts.items()])
        print(summary.to_string(index=False))

        format_index = ask_option("请选择导出格式：", [
            "Excel（每个取值一个文件，工作表名为取值）",
            "CSV（批量导出，可指定分隔符与编码）",
        ])
        formatter = None
        if self.formatting.rules and ask_yes_no("导出前是否应用已配置的格式化规则？", default=False):
            rules = list(self.formatting.rules)
            formatter = lambda part: dp.apply_formatting_rules(part, rules)  # noqa: E731
        output_dir = ask_text(f"请输入输出目录（直接回车默认 {DEFAULT_OUTPUT_DIR}）：",
                              allow_empty=True) or DEFAULT_OUTPUT_DIR

        if format_index == 0:
            files = splitter.export_split_excel(parts, output_dir, formatter)
            fmt = "excel"
        else:
            delimiter = _ask_pair("请选择 CSV 分隔符：", CSV_DELIMITER_OPTIONS)
            encoding = ENCODING_OPTIONS[ask_option("请选择文件编码：", ENCODING_OPTIONS)]
            config = splitter.ExportConfig(format="csv", delimiter=delimiter, encoding=encoding,
                                           applies_formatting=formatter is not None)
            files = splitter.export_split_csv(parts, output_dir, config, formatter)
            fmt = "csv"

        lines = [f"已导出 {len(files)} 个文件（格式：{fmt}）："]
        for export in files:
            sheet = f"，工作表：{export.worksheet_name}" if export.worksheet_name else ""
            lines.append(f"  {export.file_path}{sheet}")
        text = "\n".join(lines)
        print(text)
        self._record("数据拆分与导出", text)

    # ------------------------------------------------------- history
    def page_history(self) -> str:
        items = [
            ("查看历史记录列表", "list"),
            ("查看某条记录详情", "detail"),
            ("保存某条记录到文件（JSON）", "save"),
            ("保存全部历史记录（JSON）", "save_all"),
            ("从文件加载历史记录", "load"),
        ]
        actions = {
            "list": self.do_history_list,
            "detail": self.do_history_detail,
            "save": self.do_history_save,
            "save_all": self.do_history_save_all,
            "load": self.do_history_load,
        }
        return self._submenu("操作历史", items, actions)

    def _ask_record_number(self) -> int:
        total = len(self.history)
        if total == 0:
            raise ValueError("暂无历史记录。")
        return ask_int(f"请输入记录编号（1-{total}）：", min_value=1, max_value=total)

    def do_history_list(self) -> None:
        records = self.history.records
        if not records:
            print_info("暂无历史记录。")
            return
        rows = [{
            "编号": index,
            "时间": record.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
            "操作类型": record.operation_type,
            "工作表": record.worksheet or "-",
            "已保存": "是" if record.is_saved else "否",
        } for index, record in enumerate(records, 1)]
        print(pd.DataFrame(rows).to_string(index=False))

    def do_history_detail(self) -> None:
        number = self._ask_record_number()
        record = self.history.get(number)
        print_title(f"记录 {number}：{record.operation_type}（{record.timestamp:%Y-%m-%d %H:%M:%S}）")
        print(record.result_data)

    def do_history_save(self) -> None:
        number = self._ask_record_number()
        path = ask_text(f"请输入保存路径（默认 history_record_{number}.json）：",
                        allow_empty=True) or f"history_record_{number}.json"
        saved = self.history.save_record(number, path)
        print_info(f"记录已保存至 {saved}")

    def do_history_save_all(self) -> None:
        if len(self.history) == 0:
            raise ValueError("暂无历史记录。")
        path = ask_text("请输入保存路径（默认 history_all.json）：",
                        allow_empty=True) or "history_all.json"
        saved = self.history.save_all(path)
        print_info(f"全部历史记录已保存至 {saved}")

    def do_history_load(self) -> None:
        path = ask_path("请输入历史记录文件路径（JSON）：", extensions=(".json",))
        count = self.history.load(path)
        print_info(f"已加载 {count} 条历史记录。")
