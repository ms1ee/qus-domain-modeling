"""命令行交互程序：菜单调度、状态管理与各功能入口。"""

from __future__ import annotations

import os
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Callable, Dict, List, Optional, Tuple

import pandas as pd

import analysis
import data_import as di
import data_processor as dp
import formatting as fmt
import splitting
import transform as tr
from history import HistoryManager
from validators import (
    ValidationError,
    ask_choice,
    ask_float,
    ask_int,
    ask_with_parser,
    parse_choice,
    parse_columns,
    parse_encoding,
    parse_file_path,
    parse_key_value,
    parse_text,
    parse_yes_no,
    print_error,
    read_input,
)

TOP_MENU: List[Tuple[str, str]] = [
    ("import", "数据导入"),
    ("format", "数据格式操作"),
    ("clean", "数据内容清洗"),
    ("stats", "统计分析"),
    ("export", "数据拆分与导出"),
    ("history", "历史记录"),
]
DISPLAY_ROWS = 50
DEFAULT_ENCODING = "utf-8-sig"
ENCODING_HINT = "utf-8-sig / utf-8 / gbk"


@dataclass
class AppState:
    data_file: Optional[di.DataFile] = None
    datasets: Dict[str, pd.DataFrame] = field(default_factory=dict)
    current_sheet: Optional[str] = None
    df: Optional[pd.DataFrame] = None
    result: Optional[pd.DataFrame] = None
    rule: fmt.FormattingRule = field(default_factory=fmt.FormattingRule)
    transform_config: tr.TransformationConfig = field(default_factory=tr.TransformationConfig)


def parse_sheet_selection(raw: str, names: List[str]) -> List[str]:
    """解析工作表选择：编号、名称、逗号分隔多选或 all（批量导入）。"""
    if raw.lower() == "all":
        return list(names)
    items = [part.strip() for part in raw.replace("，", ",").split(",") if part.strip()]
    if not items:
        raise ValidationError(raw, "请输入至少一个工作表编号或名称。")
    chosen: List[str] = []
    for item in items:
        if item in names:
            name = item
        elif item.isdigit() and 1 <= int(item) <= len(names):
            name = names[int(item) - 1]
        else:
            raise ValidationError(item, f"工作表 '{item}' 不存在，请重新输入。")
        if name not in chosen:
            chosen.append(name)
    return chosen


class App:
    def __init__(self, output_dir: str = "output") -> None:
        self.output_dir = os.path.abspath(output_dir)
        self.state = AppState()
        self.history = HistoryManager(self.output_dir)
        self.handlers: Dict[str, Callable[[], Optional[str]]] = {
            "import": self.menu_import,
            "format": self.menu_format,
            "clean": self.menu_clean,
            "stats": self.menu_stats,
            "export": self.menu_export,
            "history": self.menu_history,
        }

    # ------------------------------------------------------------------ 调度
    def run(self) -> None:
        print("=== 命令行数据预处理与分析工具 ===")
        next_key = self.main_menu()
        while next_key != "exit":
            next_key = self.handlers[next_key]()
            if next_key is None:
                next_key = self.main_menu()
        print("程序已退出。")

    def main_menu(self) -> str:
        print("\n========== 主菜单 ==========")
        for index, (_, label) in enumerate(TOP_MENU, 1):
            print(f"{index}. {label}")
        print("0. 退出程序")
        while True:
            raw = read_input("请选择功能：")
            if raw == "0":
                return "exit"
            try:
                return parse_choice(raw, TOP_MENU)
            except ValidationError as err:
                print_error(err)

    def _select_top_function(self) -> Optional[str]:
        print("\n可切换的功能：")
        for index, (_, label) in enumerate(TOP_MENU, 1):
            print(f"{index}. {label}")
        print("0. 取消")
        while True:
            raw = read_input("请选择要切换的功能：")
            if raw == "0":
                return None
            try:
                return parse_choice(raw, TOP_MENU)
            except ValidationError as err:
                print_error(err)

    def _submenu(self, title: str, options: List[Tuple[str, Callable[[], None]]]) -> Optional[str]:
        """通用子菜单循环。返回 None 表示回到主菜单，返回功能键表示直接切换。"""
        while True:
            print(f"\n========== {title} ==========")
            for index, (label, _) in enumerate(options, 1):
                print(f"{index}. {label}")
            print("s. 切换到其他功能")
            print("0. 返回主菜单")
            raw = read_input("请选择操作：").lower()
            if raw == "0":
                return None
            if raw == "s":
                target = self._select_top_function()
                if target is not None:
                    return target
                continue
            if raw.isdigit() and 1 <= int(raw) <= len(options):
                self._run_action(options[int(raw) - 1][1])
            else:
                print_error(ValidationError(raw, "无效的选项，请输入菜单中的编号。"))

    def _run_action(self, action: Callable[[], None]) -> None:
        try:
            action()
        except EOFError:
            raise
        except ValidationError as err:
            print_error(err)
        except Exception as exc:
            print(f"操作失败：{exc}")

    # ------------------------------------------------------------ 公共工具
    def _require_data(self) -> pd.DataFrame:
        if self.state.df is None:
            raise ValueError("尚未导入数据，请先在“数据导入”中打开Excel文件。")
        return self.state.df

    def _pick_column(self, prompt: str, df: pd.DataFrame) -> str:
        return ask_choice(prompt, [(str(c), str(c)) for c in df.columns])

    def _pick_numeric_column(self, prompt: str, df: pd.DataFrame) -> str:
        numeric = analysis.numeric_columns(df)
        if not numeric:
            raise ValueError("当前工作表没有数值字段。")
        return ask_choice(prompt, [(c, c) for c in numeric])

    def _ask_yes_no(self, prompt: str, default: bool = False) -> bool:
        return ask_with_parser(prompt, lambda raw: parse_yes_no(raw, default))

    def _show_df(self, df: pd.DataFrame, title: str) -> None:
        print(f"\n--- {title}（共 {len(df)} 行） ---")
        print(df.head(DISPLAY_ROWS).to_string(index=False))
        if len(df) > DISPLAY_ROWS:
            print(f"（仅显示前 {DISPLAY_ROWS} 行）")

    def _set_result(self, result: pd.DataFrame, operation: str) -> None:
        self.state.result = result
        self._show_df(result, f"{operation}结果")
        if self._ask_yes_no("是否将本次结果保存为Excel文件？(y/n，默认n)："):
            path = self.history.save_result(result, operation)
            print(f"结果已保存：{path}")
        else:
            self.history.record(operation)

    def _activate_sheet(self, name: str) -> None:
        if self.state.current_sheet is not None and self.state.df is not None:
            self.state.datasets[self.state.current_sheet] = self.state.df
        self.state.current_sheet = name
        self.state.df = self.state.datasets[name].copy()
        print(f"当前工作表：{name}")

    # ------------------------------------------------------------ 数据导入
    def menu_import(self) -> Optional[str]:
        return self._submenu("数据导入", [
            ("打开Excel文件（选择工作表或批量导入）", self.action_open_file),
            ("查看当前工作表元数据", self.action_show_metadata),
            ("数据预览", self.action_preview),
            ("切换当前工作表", self.action_switch_sheet),
        ])

    def action_open_file(self) -> None:
        data_file = ask_with_parser("请输入Excel文件路径（.xlsx/.xls）：", di.open_data_file)
        names = di.list_sheet_names(data_file)
        if not names:
            raise ValueError("该文件中没有工作表。")
        print(f"该文件共有 {len(names)} 个工作表：")
        for index, name in enumerate(names, 1):
            print(f"  {index}. {name}")
        selected = ask_with_parser(
            "请选择工作表（编号或名称，多个用逗号分隔；输入 all 批量导入）：",
            lambda raw: parse_sheet_selection(raw, names),
        )
        datasets: Dict[str, pd.DataFrame] = {}
        for name in selected:
            df, worksheet = di.load_worksheet(data_file, name)
            datasets[name] = df
            print(f"已导入工作表 '{worksheet.name}'：{worksheet.row_count} 行，{worksheet.column_count} 列")
        self.state.data_file = data_file
        self.state.datasets = datasets
        self.state.current_sheet = None
        self.state.df = None
        self.state.result = None
        self._activate_sheet(selected[0])
        self.history.record("数据导入", data_file.file_path)

    def action_show_metadata(self) -> None:
        df = self._require_data()
        metas = di.compute_field_metadata(df)
        table = pd.DataFrame([{
            "字段名": m.name,
            "数据类型": m.data_type,
            "缺失比例": f"{m.missing_ratio:.2%}",
            "不同取值数": m.distinct_count,
            "是否分类字段": "是" if m.is_categorical else "否",
        } for m in metas])
        print(f"\n工作表 '{self.state.current_sheet}'：{len(df)} 行，{df.shape[1]} 列")
        print(table.to_string(index=False))

    def action_preview(self) -> None:
        df = self._require_data()
        rows = ask_int("请输入预览行数（默认10）：", default=10, min_value=1, max_value=10000)
        print(df.head(rows).to_string(index=False))

    def action_switch_sheet(self) -> None:
        if not self.state.datasets:
            raise ValueError("尚未导入任何工作表。")
        names = list(self.state.datasets.keys())
        name = ask_choice("请选择要切换的工作表：", [(n, n) for n in names])
        self._activate_sheet(name)

    # ------------------------------------------------------------ 数据格式操作
    def menu_format(self) -> Optional[str]:
        return self._submenu("数据格式操作", [
            ("行转列（按聚合键合并值字段）", self.action_row_to_column),
            ("列转行（逐行合并，逗号分隔）", self.action_column_to_row),
            ("配置行列转换参数", self.action_config_transform),
            ("枚举值替换（key=value 映射）", self.action_enum_mapping),
            ("数值格式化配置（小数位/百分比/科学计数法）", self.action_numeric_format),
            ("日期标准化配置（ISO 8601）", self.action_date_format),
            ("字符串处理配置", self.action_string_format),
            ("预览当前格式化规则效果", self.action_preview_rule),
            ("查看当前格式化规则", self.action_show_rule),
            ("查看最近转换结果", self.action_show_result),
        ])

    def action_config_transform(self) -> None:
        mode = ask_choice("请选择转换模式：", [
            (tr.ROW_TO_COLUMN, "行转列（聚合）"),
            (tr.COLUMN_TO_ROW, "列转行（逐行，逗号分隔）"),
        ])
        if mode == tr.ROW_TO_COLUMN:
            delimiter = ask_choice("请选择分隔符：", tr.DELIMITER_OPTIONS)
        else:
            delimiter = ","
            print("列转行固定使用逗号作为分隔符。")
        connector = ask_with_parser("请输入中间连接符（可为空）：", lambda r: parse_text(r, allow_empty=True))
        prefix = ask_with_parser("请输入前缀文本（可为空）：", lambda r: parse_text(r, allow_empty=True))
        suffix = ask_with_parser("请输入后缀文本（可为空）：", lambda r: parse_text(r, allow_empty=True))
        marking = ask_choice("请选择文本标记方式（仅列转行生效）：", [
            ("none", "不加标记"),
            ("single", "单引号 '"),
            ("double", "双引号 \""),
        ])
        self.state.transform_config = tr.TransformationConfig(
            mode=mode, delimiter=delimiter, connector=connector,
            prefix=prefix, suffix=suffix, text_marking_mode=marking,
        )
        print("转换参数已更新。")

    def action_row_to_column(self) -> None:
        df = self._require_data()
        key = self._pick_column("请选择聚合键字段：", df)
        value = self._pick_column("请选择值字段：", df)
        config = replace(self.state.transform_config, mode=tr.ROW_TO_COLUMN)
        result = tr.row_to_column(df, key, value, config)
        self._set_result(result, "行转列")

    def action_column_to_row(self) -> None:
        df = self._require_data()
        columns = ask_with_parser(
            "请输入参与转换的字段（编号或名称，逗号分隔）：",
            lambda raw: parse_columns(raw, [str(c) for c in df.columns]),
        )
        config = replace(self.state.transform_config, mode=tr.COLUMN_TO_ROW, delimiter=",")
        result = tr.column_to_row(df, columns, config)
        self._set_result(result, "列转行")

    def action_enum_mapping(self) -> None:
        df = self._require_data()
        column = self._pick_column("请选择需要替换枚举值的字段：", df)
        mapping = dict(self.state.rule.enum_mappings.get(column, {}))
        print("请输入映射关系 原始值=替换值，每行一条，直接回车结束。")
        while True:
            raw = read_input("映射：")
            if raw == "":
                break
            try:
                key, value = parse_key_value(raw)
            except ValidationError as err:
                print_error(err)
                continue
            mapping[key] = value
        if mapping:
            self.state.rule.enum_mappings[column] = mapping
        else:
            self.state.rule.enum_mappings.pop(column, None)
        print(f"字段 '{column}' 的枚举映射已更新（共 {len(mapping)} 条）。导出或预览时生效。")
        self.history.record("枚举值替换配置")

    def action_numeric_format(self) -> None:
        decimals = ask_int("请输入小数位数（0-10，默认2）：", default=2, min_value=0, max_value=10)
        number_format = ask_choice("请选择数值格式：", list(fmt.NUMBER_FORMATS.items()))
        self.state.rule.decimal_places = decimals
        self.state.rule.number_format = number_format
        print("数值格式化规则已更新。")
        self.history.record("数值格式化配置")

    def action_date_format(self) -> None:
        date_format = ask_choice("请选择日期格式（ISO 8601）：", list(fmt.DATE_FORMAT_LABELS.items()))
        self.state.rule.date_format = date_format
        print("日期格式化规则已更新。")
        self.history.record("日期标准化配置")

    def action_string_format(self) -> None:
        options = [("none", "不处理")] + list(fmt.STRING_PROCESSING_MODES.items())
        mode = ask_choice("请选择字符串处理方式：", options)
        self.state.rule.string_processing_mode = None if mode == "none" else mode
        print("字符串处理规则已更新。")
        self.history.record("字符串处理配置")

    def action_preview_rule(self) -> None:
        df = self._require_data()
        rows = ask_int("请输入预览行数（默认10）：", default=10, min_value=1, max_value=10000)
        formatted = fmt.apply_formatting_rule(df.head(rows), self.state.rule)
        self._show_df(formatted, "格式化预览")

    def action_show_rule(self) -> None:
        rule = self.state.rule
        print("\n当前格式化规则：")
        print(f"  小数位数：{rule.decimal_places}")
        print(f"  数值格式：{fmt.NUMBER_FORMATS.get(rule.number_format, rule.number_format)}")
        print(f"  日期格式：{fmt.DATE_FORMAT_LABELS.get(rule.date_format, rule.date_format)}")
        mode = rule.string_processing_mode
        print(f"  字符串处理：{fmt.STRING_PROCESSING_MODES.get(mode, '不处理') if mode else '不处理'}")
        if rule.enum_mappings:
            for column, mapping in rule.enum_mappings.items():
                print(f"  枚举映射 [{column}]：{mapping}")
        else:
            print("  枚举映射：无")

    def action_show_result(self) -> None:
        if self.state.result is None:
            raise ValueError("暂无转换结果，请先执行行列转换。")
        self._show_df(self.state.result, "最近转换结果")

    # ------------------------------------------------------------ 数据内容清洗
    def menu_clean(self) -> Optional[str]:
        return self._submenu("数据内容清洗", [
            ("缺失值统计（按记录）", self.action_missing_stats),
            ("删除含缺失值的记录", self.action_drop_missing),
            ("缺失值填充（数值字段：均值/中位数/众数）", self.action_fill_missing),
            ("缺失值自定义值填充（数值字段）", self.action_fill_custom),
            ("IQR异常值检测", self.action_iqr_detect),
            ("异常值处理（标记或替换）", self.action_handle_outliers),
            ("Z-score标准化", self.action_zscore),
        ])

    def action_missing_stats(self) -> None:
        df = self._require_data()
        stats = dp.missing_record_statistics(df)
        table = pd.DataFrame([
            ("总记录数", stats["total_records"]),
            ("含缺失值记录数", stats["records_with_missing"]),
            ("完整记录数", stats["complete_records"]),
            ("含缺失值记录占比", f"{stats['missing_record_ratio']:.2%}"),
        ], columns=["指标", "数值"])
        print(table.to_string(index=False))

    def action_drop_missing(self) -> None:
        df = self._require_data()
        only_selected = self._ask_yes_no("是否仅根据指定字段判断缺失？(y/n，默认n表示全部字段)：")
        columns = None
        if only_selected:
            columns = ask_with_parser(
                "请输入判断缺失的字段（编号或名称，逗号分隔）：",
                lambda raw: parse_columns(raw, [str(c) for c in df.columns]),
            )
        new_df = dp.drop_missing_rows(df, columns)
        removed = len(df) - len(new_df)
        self.state.df = new_df
        print(f"已删除 {removed} 条记录，剩余 {len(new_df)} 条。")
        self.history.record("删除缺失值记录")

    def action_fill_missing(self) -> None:
        df = self._require_data()
        column = self._pick_numeric_column("请选择需要填充的数值字段：", df)
        method = ask_choice("请选择填充方式：", [
            ("mean", "均值"),
            ("median", "中位数"),
            ("mode", "众数"),
        ])
        before = int(df[column].isna().sum())
        self.state.df = dp.handle_missing_values_fill(df, column, method)
        after = int(self.state.df[column].isna().sum())
        print(f"已填充 {before - after} 个缺失值。")
        self.history.record("缺失值填充")

    def action_fill_custom(self) -> None:
        df = self._require_data()
        column = self._pick_numeric_column("请选择需要填充的数值字段：", df)
        value = ask_float("请输入自定义填充值：")
        before = int(df[column].isna().sum())
        self.state.df = dp.fill_missing_custom(df, column, value)
        after = int(self.state.df[column].isna().sum())
        print(f"已填充 {before - after} 个缺失值。")
        self.history.record("自定义值缺失填充")

    def action_iqr_detect(self) -> None:
        df = self._require_data()
        column = self._pick_numeric_column("请选择需要检测异常值的数值字段：", df)
        lower, upper = analysis.iqr_bounds(df[column])
        outliers = analysis.detect_outliers_iqr(df, column)
        print(f"IQR 判定区间：[{lower:.4f}, {upper:.4f}]")
        print(f"异常值数量：{len(outliers)}")
        if not outliers.empty:
            print(outliers.head(DISPLAY_ROWS).to_string(index=False))
        self.history.record("IQR异常值检测")

    def action_handle_outliers(self) -> None:
        df = self._require_data()
        column = self._pick_numeric_column("请选择需要处理异常值的数值字段：", df)
        method = ask_choice("请选择检测方法：", [("iqr", "IQR（四分位距）"), ("zscore", "Z-score")])
        mode = ask_choice("请选择处理方式：", [
            ("mark", "标记异常值（新增标记列）"),
            ("replace", "替换为边界值"),
        ])
        threshold = 3.0
        if method == "zscore":
            threshold = ask_float("请输入Z-score阈值（默认3.0）：", default=3.0, positive=True)
        new_df, count = dp.handle_outliers(df, column, method, mode, threshold)
        self.state.df = new_df
        print(f"检测到异常值 {count} 个，处理完成。")
        self.history.record("异常值处理")

    def action_zscore(self) -> None:
        df = self._require_data()
        column = self._pick_numeric_column("请选择需要标准化的数值字段：", df)
        self.state.df = dp.zscore_normalize(df, column)
        print(f"已生成标准化列：{column}{dp.ZSCORE_SUFFIX}")
        self.history.record("Z-score标准化")

    # ------------------------------------------------------------ 统计分析
    def menu_stats(self) -> Optional[str]:
        return self._submenu("统计分析", [
            ("描述性统计", self.action_descriptive),
            ("频数分布（等宽/等频分箱）", self.action_frequency),
            ("相关系数（Pearson/Spearman）", self.action_correlation),
        ])

    def action_descriptive(self) -> None:
        df = self._require_data()
        column = self._pick_column("请选择需要统计的字段：", df)
        stats = analysis.get_descriptive_stats(df, column)
        print(f"\n字段 '{column}' 描述性统计：")
        if "mean" in stats:
            table = pd.DataFrame([
                ("均值", stats["mean"]),
                ("中位数", stats["median"]),
                ("标准差", stats["std"]),
                ("极差", stats["range"]),
                ("Q1（25%）", stats["quartiles"]["25%"]),
                ("Q3（75%）", stats["quartiles"]["75%"]),
            ], columns=["指标", "数值"])
            print(table.to_string(index=False))
        else:
            counts = stats["counts"]
            table = pd.DataFrame({
                "取值": list(counts.keys()),
                "频数": list(counts.values()),
                "频率": [f"{stats['frequencies'][k]:.2%}" for k in counts],
            })
            print(table.to_string(index=False))
            print(f"众数：{stats['mode']}")
            print(f"唯一值数量：{stats['unique_count']}")
        self.history.record("描述性统计")

    def action_frequency(self) -> None:
        df = self._require_data()
        column = self._pick_numeric_column("请选择需要分箱的数值字段：", df)
        method = ask_choice("请选择分箱方式：", [
            ("equal_width", "等宽分箱"),
            ("equal_frequency", "等频分箱"),
        ])
        bins = ask_int("请输入分箱数量（2-100，默认10）：", default=10, min_value=2, max_value=100)
        result = analysis.frequency_distribution(df, column, method, bins)
        self._set_result(result, "频数分布")

    def action_correlation(self) -> None:
        df = self._require_data()
        numeric = analysis.numeric_columns(df)
        if len(numeric) < 2:
            raise ValueError("至少需要两个数值字段才能计算相关系数。")
        column_a = ask_choice("请选择第一个数值字段：", [(c, c) for c in numeric])
        column_b = ask_choice("请选择第二个数值字段：", [(c, c) for c in numeric if c != column_a])
        method = ask_choice("请选择相关系数方法：", [("pearson", "Pearson"), ("spearman", "Spearman")])
        res = analysis.correlation(df, column_a, column_b, method)
        print(f"{column_a} 与 {column_b} 的 {method} 相关系数：{res['coefficient']:.4f}"
              f"（有效样本 {res['sample_size']} 条）")
        if self._ask_yes_no("是否计算全部数值字段的相关矩阵？(y/n，默认n)："):
            matrix = analysis.correlation_matrix(df, numeric, method)
            print(matrix.round(4).to_string())
        self.history.record("相关系数计算")

    # ------------------------------------------------------------ 数据拆分与导出
    def menu_export(self) -> Optional[str]:
        return self._submenu("数据拆分与导出", [
            ("按字段拆分并导出为独立Excel文件", self.action_export_excel),
            ("按字段拆分并批量导出为CSV", self.action_export_csv),
            ("导出当前数据为单个Excel文件", self.action_export_single),
        ])

    def _export_base_name(self) -> str:
        default = self.state.current_sheet or "数据"
        raw = read_input(f"请输入导出文件名前缀（默认 {default}）：")
        return raw or default

    def _export_rule(self) -> Optional[fmt.FormattingRule]:
        if self._ask_yes_no("导出时是否应用当前格式化规则？(y/n，默认n)："):
            return self.state.rule
        return None

    def action_export_excel(self) -> None:
        df = self._require_data()
        field_name = self._pick_column("请选择拆分字段（分类字段）：", df)
        groups = splitting.split_by_field(df, field_name)
        base = self._export_base_name()
        rule = self._export_rule()
        out_dir = os.path.join(self.output_dir, "拆分导出")
        files = splitting.export_split_excel(groups, out_dir, base, rule)
        print(f"\n共拆分为 {len(groups)} 组，已导出 {len(files)} 个Excel文件：")
        for item in files:
            print(f"  {item.file_path}（工作表：{item.sheet_name}）")
        self.history.record("拆分导出Excel", out_dir)

    def action_export_csv(self) -> None:
        df = self._require_data()
        field_name = self._pick_column("请选择拆分字段（分类字段）：", df)
        groups = splitting.split_by_field(df, field_name)
        delimiter = ask_choice("请选择CSV分隔符：", tr.DELIMITER_OPTIONS)
        encoding = ask_with_parser(
            f"请输入编码（{ENCODING_HINT}，默认 {DEFAULT_ENCODING}）：",
            lambda raw: parse_encoding(raw, DEFAULT_ENCODING),
        )
        base = self._export_base_name()
        rule = self._export_rule()
        out_dir = os.path.join(self.output_dir, "拆分导出")
        try:
            files = splitting.export_split_csv(groups, out_dir, base, delimiter, encoding, rule)
        except UnicodeEncodeError:
            raise ValueError("所选编码无法表示数据中的部分字符，请更换编码。") from None
        print(f"\n共拆分为 {len(groups)} 组，已导出 {len(files)} 个CSV文件：")
        for item in files:
            print(f"  {item.file_path}")
        self.history.record("拆分导出CSV", out_dir)

    def action_export_single(self) -> None:
        df = self._require_data()
        base = self._export_base_name()
        rule = self._export_rule()
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = os.path.join(self.output_dir, f"{base}_{stamp}.xlsx")
        item = splitting.export_single_excel(df, path, self.state.current_sheet or "数据", rule)
        print(f"已导出：{item.file_path}（工作表：{item.sheet_name}）")
        self.history.record("导出Excel", item.file_path)

    # ------------------------------------------------------------ 历史记录
    def menu_history(self) -> Optional[str]:
        return self._submenu("历史记录", [
            ("查看历史操作记录", self.action_view_history),
            ("保存历史记录到JSON文件", self.action_save_history),
            ("加载历史记录文件", self.action_load_history),
            ("加载并显示历史结果文件（Excel）", self.action_load_result),
        ])

    def action_view_history(self) -> None:
        if not self.history.entries:
            print("暂无历史记录。")
            return
        table = pd.DataFrame([{
            "序号": index,
            "操作类型": entry.operation_type,
            "时间": entry.timestamp,
            "结果文件": entry.result_path,
        } for index, entry in enumerate(self.history.entries, 1)])
        print(table.to_string(index=False))

    def action_save_history(self) -> None:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        default_path = os.path.join(self.output_dir, "history", f"history_{stamp}.json")
        raw = read_input(f"请输入保存路径（默认 {default_path}）：")
        path = raw or default_path
        saved = self.history.save_history(path)
        print(f"历史记录已保存：{saved}")

    def action_load_history(self) -> None:
        path = ask_with_parser(
            "请输入历史记录JSON文件路径：",
            lambda raw: parse_file_path(raw, (".json",)),
        )
        count = self.history.load_history(path)
        print(f"已加载 {count} 条历史记录。")

    def action_load_result(self) -> None:
        path = ask_with_parser(
            "请输入结果文件路径（.xlsx）：",
            lambda raw: parse_file_path(raw, (".xlsx",)),
        )
        df = self.history.load_result(path)
        self.state.result = df
        self._show_df(df, "历史结果")
