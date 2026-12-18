"""Interactive command-line application: menus, workflows and state management (Chinese UI)."""

import os
from datetime import datetime
from typing import Callable, Dict, List, Optional, Tuple

import pandas as pd

from . import analysis, config, data_loader, data_processor, export, formatting, transform
from . import validators as v
from .state import Session

MAIN_MENU_LABELS: Dict[str, str] = {
    "1": "数据导入",
    "2": "数据格式操作",
    "3": "数据内容清洗",
    "4": "统计分析",
    "5": "数据拆分与导出",
    "6": "操作历史",
}

TYPE_LABELS = {"numerical": "数值型", "text": "文本型", "date": "日期型"}


class SwitchRequest(Exception):
    """Raised when the user jumps directly to another top-level function (e.g. 'g4')."""

    def __init__(self, target: str) -> None:
        super().__init__(target)
        self.target = target


def _labels(options: Dict[str, Tuple[str, str]]) -> Dict[str, str]:
    return {key: label for key, (_, label) in options.items()}


class App:
    """Command-line application controller."""

    def __init__(self) -> None:
        self.session = Session()

    # ------------------------------------------------------------------ framework
    def run(self) -> None:
        print("=" * 56)
        print("欢迎使用命令行数据预处理与分析工具")
        print("=" * 56)
        pending: Optional[str] = None
        try:
            while True:
                try:
                    key = pending if pending is not None else self._choose(
                        "主菜单", MAIN_MENU_LABELS, back_label="退出程序")
                    pending = None
                    if key == "0":
                        break
                    self._dispatch(key)
                except SwitchRequest as request:
                    pending = request.target
        except (EOFError, KeyboardInterrupt):
            print("\n检测到输入结束，程序退出。")
        print("感谢使用，再见！")

    def _dispatch(self, key: str) -> None:
        handlers: Dict[str, Callable[[], None]] = {
            "1": self._menu_import,
            "2": self._menu_format,
            "3": self._menu_clean,
            "4": self._menu_analysis,
            "5": self._menu_export,
            "6": self._menu_history,
        }
        handlers[key]()

    def _choose(self, title: str, labels: Dict[str, str], back_label: str = "返回主菜单") -> str:
        print(f"\n----- {title} -----")
        for key, label in labels.items():
            print(f"  {key}. {label}")
        print(f"  0. {back_label}")
        print("  提示：输入 g+编号 可直接切换到主菜单功能（例如 g4）")
        while True:
            raw = input("请输入选项: ").strip().lower()
            if raw == "0":
                return "0"
            if raw in labels:
                return raw
            if len(raw) == 2 and raw[0] == "g" and raw[1] in MAIN_MENU_LABELS:
                raise SwitchRequest(raw[1])
            print("输入无效：请输入菜单中列出的编号，或输入 g+编号 切换功能。")

    def _run_menu(self, title: str, items: List[Tuple[str, str, Callable[[], None]]]) -> None:
        labels = {key: label for key, label, _ in items}
        actions = {key: fn for key, _, fn in items}
        while True:
            choice = self._choose(title, labels)
            if choice == "0":
                return
            self._safe(actions[choice])

    def _safe(self, action: Callable[[], None]) -> None:
        try:
            action()
        except SwitchRequest:
            raise
        except (ValueError, RuntimeError, OSError, KeyError, TypeError, IndexError) as exc:
            print(f"操作失败：{exc}")

    def _record(self, operation: str, detail: str = "", path: Optional[str] = None) -> None:
        self.session.history.add(operation, detail, path)

    def _require_data(self) -> pd.DataFrame:
        if not self.session.has_data:
            raise ValueError("当前没有可用数据，请先在【数据导入】中导入工作表。")
        df = self.session.active_df
        if df.empty:
            raise ValueError("当前工作表没有数据记录。")
        return df

    def _require_workbook(self) -> None:
        if not self.session.sheet_names:
            raise ValueError("请先打开Excel文件。")

    # ------------------------------------------------------------------ 2.1 import
    def _menu_import(self) -> None:
        self._run_menu("数据导入", [
            ("1", "打开Excel文件并识别工作表", self._open_workbook),
            ("2", "选择工作表导入", self._import_selected_sheets),
            ("3", "批量导入全部工作表", self._import_all_sheets),
            ("4", "查看数据元数据", self._show_metadata),
            ("5", "数据预览", self._preview_data),
            ("6", "切换当前工作表", self._switch_sheet),
        ])

    def _open_workbook(self) -> None:
        path = v.prompt_file_path("请输入Excel文件路径（.xlsx/.xls）: ", config.SUPPORTED_EXCEL_EXTENSIONS)
        names = data_loader.list_sheet_names(path)
        s = self.session
        s.workbook_path = os.path.abspath(path)
        s.file_format = os.path.splitext(path)[1].lower()
        s.sheet_names = names
        s.datasets = {}
        s.active_sheet = None
        print(f"工作簿共包含 {len(names)} 个工作表：")
        for index, name in enumerate(names, start=1):
            print(f"  {index}. {name}")
        print("请使用【选择工作表导入】或【批量导入全部工作表】加载数据。")
        self._record("打开工作簿", path)

    def _import_selected_sheets(self) -> None:
        self._require_workbook()
        selected = v.prompt_multi_select(
            self.session.sheet_names,
            "请选择要导入的工作表（编号或名称，多个用逗号分隔，*表示全部）: ", allow_all=True)
        self._load_sheets(selected)

    def _import_all_sheets(self) -> None:
        self._require_workbook()
        self._load_sheets(list(self.session.sheet_names))

    def _load_sheets(self, selected: List[str]) -> None:
        loaded = data_loader.read_sheets(self.session.workbook_path, selected)
        self.session.datasets.update(loaded)
        if len(selected) == 1:
            active = selected[0]
        else:
            active = v.prompt_select(selected, "请选择当前工作表（编号或名称）: ")
        self.session.active_sheet = active
        for name in selected:
            frame = loaded[name]
            print(f"工作表 '{name}' 导入完成：{len(frame)} 行，{len(frame.columns)} 列")
        print(f"当前工作表：{active}")
        self._record("导入工作表", ", ".join(selected))

    def _show_metadata(self) -> None:
        df = self._require_data()
        report = data_loader.build_metadata(df)
        s = self.session
        print(f"\n当前工作表：{s.active_sheet}")
        print(f"生成时间：{report.generated_at:%Y-%m-%d %H:%M:%S}")
        print(f"工作簿工作表数：{len(s.sheet_names)}")
        print(f"记录数：{report.row_count}，字段数：{report.column_count}")
        print(f"含缺失值的记录数：{report.missing_record_count}，"
              f"缺失记录占比：{report.missing_proportion:.2%}")
        rows = [{
            "字段名": f.name,
            "数据类型": TYPE_LABELS.get(f.data_type, f.data_type),
            "唯一值数": f.distinct_count,
            "是否分类字段": "是" if f.is_categorical else "否",
        } for f in report.fields]
        print(pd.DataFrame(rows).to_string(index=False))

    def _preview_data(self) -> None:
        df = self._require_data()
        rows = v.prompt_int(f"请输入预览行数（默认 {self.session.preview_rows}）: ",
                            1, 100000, default=self.session.preview_rows)
        self.session.preview_rows = rows
        print(data_loader.preview(df, rows).to_string(index=False))

    def _switch_sheet(self) -> None:
        s = self.session
        if not s.datasets:
            raise ValueError("当前没有已导入的工作表。")
        names = list(s.datasets.keys())
        s.active_sheet = v.prompt_select(names, "请选择要切换到的工作表: ")
        print(f"已切换到工作表：{s.active_sheet}")

    # ------------------------------------------------------------------ 2.2 format
    def _menu_format(self) -> None:
        self._run_menu("数据格式操作", [
            ("1", "枚举值替换", self._action_value_mapping),
            ("2", "数值格式化", self._action_numeric_format),
            ("3", "日期标准化（ISO 8601）", self._action_date_standardize),
            ("4", "字符串处理", self._action_string_process),
            ("5", "行转列（按关键字段合并）", self._action_row_to_column),
            ("6", "列转行（逐行合并，逗号分隔）", self._action_column_to_row),
            ("7", "配置导出格式规则", self._action_configure_export_rule),
        ])

    def _action_value_mapping(self) -> None:
        df = self._require_data()
        column = v.prompt_select(list(df.columns), "请选择要替换枚举值的字段: ")
        print("请按 原值=新值 输入映射，多组用分号(;)分隔，例如：男=M;女=F")
        mapping = v.prompt_mapping("映射规则: ")
        result = formatting.apply_value_mapping(df, column, mapping)
        self.session.set_active_df(result)
        print("枚举值替换完成。")
        print(result[[column]].head(self.session.preview_rows).to_string(index=False))
        self._record("枚举值替换", f"{column}: {len(mapping)} 项映射")

    def _action_numeric_format(self) -> None:
        df = self._require_data()
        numeric = analysis.numerical_column_names(df)
        if not numeric:
            raise ValueError("当前工作表没有数值字段。")
        column = v.prompt_select(numeric, "请选择数值字段: ")
        key = v.prompt_option("请选择数值格式类型:", _labels(config.NUMERIC_FORMAT_OPTIONS))
        numeric_format = config.NUMERIC_FORMAT_OPTIONS[key][0]
        places = v.prompt_int("请输入小数位数（0-10，默认2）: ", 0, 10, default=2)
        result = formatting.format_numeric(df, column, places, numeric_format)
        self.session.set_active_df(result)
        print("数值格式化完成。")
        print(result[[column]].head(self.session.preview_rows).to_string(index=False))
        self._record("数值格式化", f"{column}: {numeric_format}, 小数位={places}")

    def _action_date_standardize(self) -> None:
        df = self._require_data()
        column = v.prompt_select(list(df.columns), "请选择日期字段: ")
        key = v.prompt_option("请选择 ISO 8601 输出格式:", _labels(config.ISO_DATE_OPTIONS))
        date_format = config.ISO_DATE_OPTIONS[key][0]
        result = formatting.standardize_dates(df, column, date_format)
        self.session.set_active_df(result)
        print("日期标准化完成。")
        print(result[[column]].head(self.session.preview_rows).to_string(index=False))
        self._record("日期标准化", f"{column}: {date_format}")

    def _action_string_process(self) -> None:
        df = self._require_data()
        column = v.prompt_select(list(df.columns), "请选择文本字段: ")
        key = v.prompt_option("请选择大小写转换方式:", _labels(config.STRING_CASE_OPTIONS))
        case_mode = config.STRING_CASE_OPTIONS[key][0]
        remove_spaces = v.prompt_yes_no("是否去除空格")
        filter_special = v.prompt_yes_no("是否过滤特殊字符（保留字母、数字、下划线、中文及空白）")
        result = formatting.process_strings(df, column, case_mode, remove_spaces, filter_special)
        self.session.set_active_df(result)
        print("字符串处理完成。")
        print(result[[column]].head(self.session.preview_rows).to_string(index=False))
        self._record("字符串处理", f"{column}: 大小写={case_mode}, 去空格={remove_spaces}, "
                                   f"过滤特殊字符={filter_special}")

    def _action_row_to_column(self) -> None:
        df = self._require_data()
        columns = list(df.columns)
        key_col = v.prompt_select(columns, "请选择聚合关键字段（分组键）: ")
        value_col = v.prompt_select(columns, "请选择要合并的值字段: ")
        dkey = v.prompt_option("请选择分隔符:", _labels(config.DELIMITER_OPTIONS))
        delimiter = config.DELIMITER_OPTIONS[dkey][0]
        connector = v.prompt_text("请输入中间连接符（可直接回车留空）: ", allow_empty=True)
        prefix = v.prompt_text("请输入前缀文本（可直接回车留空）: ", allow_empty=True)
        suffix = v.prompt_text("请输入后缀文本（可直接回车留空）: ", allow_empty=True)
        result = transform.row_to_column(df, key_col, value_col, delimiter, connector, prefix, suffix)
        name = self.session.add_dataset(f"{self.session.active_sheet}_行转列", result)
        self.session.active_sheet = name
        print(f"行转列完成，已生成新工作表 '{name}'（{len(result)} 行）。")
        print(result.head(self.session.preview_rows).to_string(index=False))
        self._record("行转列", f"关键字段={key_col}, 值字段={value_col}, 分隔符={delimiter!r}")

    def _action_column_to_row(self) -> None:
        df = self._require_data()
        selected = v.prompt_multi_select(list(df.columns),
                                         "请选择要合并的字段（多个用逗号分隔，*表示全部）: ", allow_all=True)
        mkey = v.prompt_option("请选择文本标记方式（分隔符固定为逗号）:", _labels(config.TEXT_MARK_OPTIONS))
        mark_mode = config.TEXT_MARK_OPTIONS[mkey][0]
        connector = v.prompt_text("请输入中间连接符（可直接回车留空）: ", allow_empty=True)
        prefix = v.prompt_text("请输入前缀文本（可直接回车留空）: ", allow_empty=True)
        suffix = v.prompt_text("请输入后缀文本（可直接回车留空）: ", allow_empty=True)
        result = transform.column_to_row(df, selected, mark_mode, prefix, suffix, connector)
        name = self.session.add_dataset(f"{self.session.active_sheet}_列转行", result)
        self.session.active_sheet = name
        print(f"列转行完成，已生成新工作表 '{name}'（{len(result)} 行）。")
        print(result.head(self.session.preview_rows).to_string(index=False))
        self._record("列转行", f"字段={selected}, 文本标记={mark_mode}")

    def _action_configure_export_rule(self) -> None:
        df = self._require_data()
        rule = formatting.FormattingRule()
        if v.prompt_yes_no("是否对数值字段应用数值格式"):
            key = v.prompt_option("请选择数值格式类型:", _labels(config.NUMERIC_FORMAT_OPTIONS))
            rule.numeric_format = config.NUMERIC_FORMAT_OPTIONS[key][0]
            rule.decimal_places = v.prompt_int("请输入小数位数（0-10，默认2）: ", 0, 10, default=2)
        if v.prompt_yes_no("是否标准化日期字段（ISO 8601）"):
            key = v.prompt_option("请选择日期输出格式:", _labels(config.ISO_DATE_OPTIONS))
            rule.date_format = config.ISO_DATE_OPTIONS[key][0]
        if v.prompt_yes_no("是否配置文本字段处理"):
            key = v.prompt_option("请选择大小写转换方式:", _labels(config.STRING_CASE_OPTIONS))
            rule.string_case = config.STRING_CASE_OPTIONS[key][0]
            rule.remove_spaces = v.prompt_yes_no("是否去除空格")
            rule.filter_special = v.prompt_yes_no("是否过滤特殊字符")
        while v.prompt_yes_no("是否添加字段的枚举值映射"):
            column = v.prompt_select(list(df.columns), "请选择字段: ")
            rule.value_mappings[column] = v.prompt_mapping("请输入映射（原值=新值，多组用分号分隔）: ")
        self.session.formatting_rule = rule
        print(f"格式规则已保存：{rule.describe()}")
        print("导出时可选择应用该规则。")
        self._record("配置导出格式规则", rule.describe())

    # ------------------------------------------------------------------ 2.3 cleaning
    def _menu_clean(self) -> None:
        self._run_menu("数据内容清洗", [
            ("1", "缺失值统计（按记录）", self._action_missing_stats),
            ("2", "删除含缺失值的记录", self._action_delete_missing),
            ("3", "缺失值填充（仅数值字段）", self._action_fill_missing),
            ("4", "IQR异常值检测", self._action_iqr_detect),
            ("5", "Z-score标准化（指定阈值）", self._action_zscore),
            ("6", "异常值处理（标记/替换）", self._action_outlier_handling),
        ])

    def _action_missing_stats(self) -> None:
        df = self._require_data()
        count, proportion = data_processor.missing_record_statistics(df)
        print(f"总记录数：{len(df)}")
        print(f"含缺失值的记录数：{count}")
        print(f"缺失记录占比：{proportion:.2%}")
        self._record("缺失值统计", f"缺失记录 {count} 条")

    def _action_delete_missing(self) -> None:
        df = self._require_data()
        scope = v.prompt_option("请选择删除范围:", {
            "1": "任一字段存在缺失即删除（全部字段）",
            "2": "仅考虑指定字段",
        })
        columns = None
        if scope == "2":
            columns = v.prompt_multi_select(list(df.columns), "请选择字段（多个用逗号分隔）: ")
        before = len(df)
        result = data_processor.delete_missing_records(df, columns)
        self.session.set_active_df(result)
        print(f"已删除 {before - len(result)} 条记录，剩余 {len(result)} 条。")
        self._record("删除缺失值记录", f"删除 {before - len(result)} 条")

    def _action_fill_missing(self) -> None:
        df = self._require_data()
        numeric = analysis.numerical_column_names(df)
        if not numeric:
            raise ValueError("当前工作表没有数值字段，无法填充缺失值。")
        column = v.prompt_select(numeric, "请选择数值字段: ")
        key = v.prompt_option("请选择填充方式:", _labels(config.MISSING_FILL_OPTIONS))
        method = config.MISSING_FILL_OPTIONS[key][0]
        if method == "custom":
            raw = v.prompt_text("请输入自定义填充值（数值）: ")
            method = f"custom:{raw}"
        before = int(df[column].isna().sum())
        result = data_processor.handle_missing_values_fill(df, column, method)
        self.session.set_active_df(result)
        print(f"字段 '{column}' 已填充 {before} 个缺失值。")
        self._record("缺失值填充", f"{column}: {method}")

    def _action_iqr_detect(self) -> None:
        df = self._require_data()
        numeric = analysis.numerical_column_names(df)
        if not numeric:
            raise ValueError("当前工作表没有数值字段。")
        column = v.prompt_select(numeric, "请选择数值字段: ")
        lower, upper, q1, q3 = analysis.iqr_bounds(df[column])
        outliers = analysis.detect_outliers_iqr(df, column)
        print(f"Q1={q1:.4f}  Q3={q3:.4f}  IQR={q3 - q1:.4f}")
        print(f"下界={lower:.4f}  上界={upper:.4f}")
        print(f"异常值数量：{len(outliers)}（占比 {len(outliers) / len(df):.2%}）")
        saved = None
        if len(outliers):
            print(outliers.head(self.session.preview_rows).to_string(index=False))
            if v.prompt_yes_no("是否保存异常值记录到文件"):
                saved = self.session.save_result(outliers, f"异常值_{column}")
                print(f"已保存：{saved}")
        self._record("IQR异常值检测", f"{column}: 异常值 {len(outliers)} 条", saved)

    def _action_zscore(self) -> None:
        df = self._require_data()
        numeric = analysis.numerical_column_names(df)
        if not numeric:
            raise ValueError("当前工作表没有数值字段。")
        column = v.prompt_select(numeric, "请选择数值字段: ")
        threshold = v.prompt_float("请输入Z-score阈值（如3）: ", min_value=1e-9)
        result, mask = data_processor.zscore_normalize(df, column, threshold)
        self.session.set_active_df(result)
        print(f"已生成标准化字段 '{column}_zscore'。")
        print(f"超出阈值 {threshold} 的记录数：{int(mask.sum())}")
        self._record("Z-score标准化", f"{column}, 阈值={threshold}")

    def _action_outlier_handling(self) -> None:
        df = self._require_data()
        numeric = analysis.numerical_column_names(df)
        if not numeric:
            raise ValueError("当前工作表没有数值字段。")
        column = v.prompt_select(numeric, "请选择数值字段: ")
        method = v.prompt_option("请选择异常值识别方法:", {"1": "IQR（四分位距）", "2": "Z-score"})
        if method == "1":
            lower, upper, _, _ = analysis.iqr_bounds(df[column])
            mask = analysis.iqr_outlier_mask(df, column)
        else:
            threshold = v.prompt_float("请输入Z-score阈值（如3）: ", min_value=1e-9)
            _, mask = data_processor.zscore_normalize(df, column, threshold)
            lower, upper = data_processor.zscore_bounds(df[column], threshold)
        mode_key = v.prompt_option("请选择处理方式:", {
            "1": "仅标记（新增异常标记字段）",
            "2": "截断替换为边界值",
            "3": "替换为空值",
            "4": "替换为非异常值中位数",
        })
        mode = {"1": "mark", "2": "clip", "3": "nan", "4": "median"}[mode_key]
        result = data_processor.handle_outliers(df, column, mask, mode, lower, upper)
        self.session.set_active_df(result)
        print(f"识别异常值 {int(mask.sum())} 条，处理方式：{mode}。")
        self._record("异常值处理", f"{column}: 方法={method}, 处理={mode}, 异常值={int(mask.sum())}")

    # ------------------------------------------------------------------ 2.4 analysis
    def _menu_analysis(self) -> None:
        self._run_menu("统计分析", [
            ("1", "描述性统计", self._action_descriptive),
            ("2", "数值字段频数分布", self._action_distribution),
            ("3", "字段相关系数（Pearson/Spearman）", self._action_correlation),
        ])

    @staticmethod
    def _descriptive_rows(column: str, stats: dict) -> List[dict]:
        items: List[Tuple[str, str]] = []
        if "mean" in stats:
            items.append(("字段类型", "数值型"))
            items.append(("均值", f"{stats['mean']:.4f}"))
            items.append(("中位数", f"{stats['median']:.4f}"))
            items.append(("标准差", f"{stats['std']:.4f}"))
            items.append(("极差", f"{stats['range']:.4f}"))
            items.append(("25%分位数", f"{stats['quartiles']['25%']:.4f}"))
            items.append(("75%分位数", f"{stats['quartiles']['75%']:.4f}"))
        else:
            items.append(("字段类型", "分类型"))
            items.append(("唯一值数量", str(stats["unique_count"])))
            items.append(("众数", str(stats["mode"])))
            for value, count in stats["counts"].items():
                rate = stats["frequencies"][value]
                items.append((f"[{value}] 频数", str(count)))
                items.append((f"[{value}] 频率", f"{rate:.2%}"))
        return [{"字段": column, "统计项": k, "值": val} for k, val in items]

    def _action_descriptive(self) -> None:
        df = self._require_data()
        columns = v.prompt_multi_select(list(df.columns),
                                        "请选择字段（多个用逗号分隔，*表示全部）: ", allow_all=True)
        rows: List[dict] = []
        for column in columns:
            try:
                stats = analysis.get_descriptive_stats(df, column)
            except ValueError as exc:
                print(f"字段 {column} 统计失败：{exc}")
                continue
            rows.extend(self._descriptive_rows(column, stats))
        if not rows:
            raise ValueError("没有可输出的统计结果。")
        table = pd.DataFrame(rows)
        print(table.to_string(index=False))
        saved = None
        if v.prompt_yes_no("是否保存统计结果"):
            saved = self.session.save_result(table, "描述性统计")
            print(f"已保存：{saved}")
        self._record("描述性统计", f"字段={columns}", saved)

    def _action_distribution(self) -> None:
        df = self._require_data()
        numeric = analysis.numerical_column_names(df)
        if not numeric:
            raise ValueError("当前工作表没有数值字段。")
        column = v.prompt_select(numeric, "请选择数值字段: ")
        key = v.prompt_option("请选择分箱方式:", {"1": "等宽分箱", "2": "等频分箱"})
        method = "equal_width" if key == "1" else "equal_frequency"
        bins = v.prompt_int("请输入分箱数（1-100，默认10）: ", 1, 100, default=10)
        distribution = analysis.frequency_distribution(df, column, method, bins)
        print(distribution.to_string(index=False))
        saved = None
        if v.prompt_yes_no("是否保存频数分布结果"):
            saved = self.session.save_result(distribution, f"频数分布_{column}")
            print(f"已保存：{saved}")
        self._record("频数分布", f"{column}: {method}, 分箱数={bins}", saved)

    def _action_correlation(self) -> None:
        df = self._require_data()
        numeric = analysis.numerical_column_names(df)
        if len(numeric) < 2:
            raise ValueError("至少需要两个数值字段才能计算相关系数。")
        key = v.prompt_option("请选择相关系数方法:", {"1": "Pearson", "2": "Spearman"})
        method = "pearson" if key == "1" else "spearman"
        selected = v.prompt_multi_select(numeric, "请选择数值字段（多个用逗号分隔，*表示全部数值字段）: ",
                                         allow_all=True)
        matrix = analysis.correlation_matrix(df, method, selected)
        print(matrix.round(4).to_string())
        saved = None
        if v.prompt_yes_no("是否保存相关系数矩阵"):
            table = matrix.round(6).reset_index().rename(columns={"index": "字段"})
            saved = self.session.save_result(table, f"相关系数_{method}")
            print(f"已保存：{saved}")
        self._record("相关系数计算", f"方法={method}, 字段={selected}", saved)

    # ------------------------------------------------------------------ 2.5 export
    def _menu_export(self) -> None:
        self._run_menu("数据拆分与导出", [
            ("1", "按分类字段拆分并导出Excel（每类一个工作表）", self._action_split_export),
            ("2", "批量导出CSV", self._action_batch_csv),
        ])

    def _action_split_export(self) -> None:
        df = self._require_data()
        field = v.prompt_select(list(df.columns), "请选择用于拆分的分类字段: ")
        parts = export.split_by_field(df, field)
        if len(parts) > 100 and not v.prompt_yes_no(f"拆分结果共 {len(parts)} 类，工作表较多，是否继续"):
            print("已取消导出。")
            return
        if self.session.formatting_rule is not None and \
                v.prompt_yes_no("是否应用已配置的格式规则导出"):
            rule = self.session.formatting_rule
            parts = {name: formatting.apply_formatting_rule(part, rule) for name, part in parts.items()}
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        default_path = os.path.join(config.OUTPUT_DIR, f"拆分导出_{stamp}.xlsx")
        path = v.prompt_output_path("请输入导出文件路径（留空使用默认路径）: ", default_path, ".xlsx")
        export.export_split_to_excel(parts, path)
        print(f"已导出到：{os.path.abspath(path)}")
        for name, part in parts.items():
            print(f"  工作表 '{name}'：{len(part)} 条记录")
        self._record("拆分导出Excel", f"字段={field}, 工作表数={len(parts)}", path)

    def _action_batch_csv(self) -> None:
        s = self.session
        if not s.datasets:
            raise ValueError("当前没有可导出的工作表。")
        names = list(s.datasets.keys())
        selected = v.prompt_multi_select(names, "请选择要导出的工作表（*表示全部）: ", allow_all=True)
        dkey = v.prompt_option("请选择分隔符:", _labels(config.DELIMITER_OPTIONS))
        delimiter = config.DELIMITER_OPTIONS[dkey][0]
        encoding = v.prompt_encoding(f"请输入编码（默认 {config.DEFAULT_CSV_ENCODING}）: ",
                                     config.DEFAULT_CSV_ENCODING)
        directory = v.prompt_text(f"请输入导出目录（默认 {config.CSV_OUTPUT_DIR}）: ",
                                  allow_empty=True) or config.CSV_OUTPUT_DIR
        datasets = {name: s.datasets[name] for name in selected}
        if s.formatting_rule is not None and v.prompt_yes_no("是否应用已配置的格式规则导出"):
            rule = s.formatting_rule
            datasets = {name: formatting.apply_formatting_rule(frame, rule)
                        for name, frame in datasets.items()}
        paths = export.batch_export_csv(datasets, directory, delimiter, encoding)
        for path in paths:
            print(f"已导出：{os.path.abspath(path)}")
        self._record("批量导出CSV", f"工作表={selected}, 分隔符={delimiter!r}, 编码={encoding}",
                     os.path.abspath(directory))

    # ------------------------------------------------------------------ 2.6 history
    def _menu_history(self) -> None:
        self._run_menu("操作历史", [
            ("1", "查看操作历史记录", self._action_view_history),
            ("2", "保存操作历史到文件", self._action_save_history),
            ("3", "加载操作历史文件", self._action_load_history),
            ("4", "查看已保存的分析结果", self._action_view_result),
        ])

    def _action_view_history(self) -> None:
        entries = self.session.history.entries
        if not entries:
            print("暂无操作记录。")
            return
        rows = [{
            "序号": index,
            "时间": entry.timestamp,
            "操作类型": entry.operation_type,
            "说明": entry.detail,
            "保存路径": entry.saved_path or "",
        } for index, entry in enumerate(entries, start=1)]
        print(pd.DataFrame(rows).to_string(index=False))

    def _action_save_history(self) -> None:
        default_path = os.path.join(config.OUTPUT_DIR, config.HISTORY_FILE_NAME)
        path = v.prompt_output_path(f"请输入历史文件保存路径（默认 {default_path}）: ",
                                    default_path, ".json")
        self.session.history.save(path)
        print(f"操作历史已保存：{os.path.abspath(path)}")

    def _action_load_history(self) -> None:
        path = v.prompt_file_path("请输入历史文件路径（.json）: ", (".json",))
        count = self.session.history.load(path)
        print(f"已加载 {count} 条历史记录。")

    def _action_view_result(self) -> None:
        path = v.prompt_file_path("请输入已保存的结果文件路径（.csv）: ", (".csv",))
        frame = self.session.load_result(path)
        print(f"共 {len(frame)} 行，{len(frame.columns)} 列，预览如下：")
        print(frame.head(self.session.preview_rows).to_string(index=False))
