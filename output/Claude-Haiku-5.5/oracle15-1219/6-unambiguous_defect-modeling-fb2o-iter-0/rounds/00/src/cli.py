"""Interactive command-line menu system."""

import os
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Callable, List, Optional, Sequence, Tuple

import pandas as pd

from src import config
from src.analysis import (
    NUMERICAL,
    correlation,
    correlation_matrix,
    detect_field_type,
    detect_outliers_iqr,
    frequency_distribution,
    get_descriptive_stats,
    handle_outliers,
    iqr_bounds,
    zscore_normalize,
)
from src.data_processor import (
    apply_mapping,
    delete_missing_fields,
    delete_missing_records,
    format_numbers,
    handle_missing_values_fill,
    load_mapping_table,
    missing_statistics,
    process_strings,
    standardize_dates,
)
from src.exporter import (
    export_split_csv,
    export_split_excel,
    export_split_workbook,
    sanitize_file_name,
    split_by_field,
)
from src.io_loader import build_metadata, check_excel_path, list_worksheets, read_worksheets
from src.row_column import column_to_row, row_to_column
from src.session import DataFile, Session
from src.validators import (
    ValidationError,
    parse_choice,
    parse_column,
    parse_column_list,
    parse_float,
    parse_index,
    parse_int,
    parse_yes_no,
)

MAIN_MENU_ITEMS = [
    ("数据导入", "import"),
    ("数据格式操作", "format"),
    ("数据内容清洗", "clean"),
    ("统计分析", "analysis"),
    ("数据拆分与导出", "export"),
    ("操作历史", "history"),
]


@dataclass
class MenuItem:
    label: str
    command: str


@dataclass
class MainMenu:
    title: str
    items: List[MenuItem]


class _NavigateTo(Exception):
    """Raised when the user jumps directly to another main function with @编号."""

    def __init__(self, command: str):
        super().__init__(command)
        self.command = command


def _error_text(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        return exc.message_zh
    return str(exc.args[0]) if exc.args else str(exc)


class CLI:
    def __init__(self):
        self.session = Session()
        self.main_menu = MainMenu(
            title="数据预处理与分析工具",
            items=[MenuItem(label, command) for label, command in MAIN_MENU_ITEMS],
        )
        self._main_by_number = {str(i): item.command
                                for i, item in enumerate(self.main_menu.items, 1)}
        self._handlers = {
            "import": self.import_menu,
            "format": self.format_menu,
            "clean": self.clean_menu,
            "analysis": self.analysis_menu,
            "export": self.export_menu,
            "history": self.history_menu,
        }

    # ------------------------------------------------------------ core loop

    def ask(self, prompt: str) -> str:
        raw = input(prompt).strip()
        if raw.startswith("@"):
            target = raw[1:].strip()
            if target in self._main_by_number:
                raise _NavigateTo(self._main_by_number[target])
            raise ValidationError("跳转编号无效，请输入 @1 至 @6 之间的编号。")
        return raw

    def run(self) -> None:
        print(f"欢迎使用【{self.main_menu.title}】！")
        print("提示: 在任意子菜单中输入 @编号 可直接切换到对应主功能（例如 @2）。")
        pending: Optional[str] = None
        while True:
            try:
                if pending is None:
                    command = self._select_main_menu()
                    if command is None:
                        break
                else:
                    command, pending = pending, None
                self._handlers[command]()
            except _NavigateTo as nav:
                pending = nav.command
            except ValidationError as exc:
                print(f"输入错误: {exc.message_zh}")
            except (ValueError, KeyError, TypeError, OSError) as exc:
                print(f"操作失败: {_error_text(exc)}")
            except (EOFError, KeyboardInterrupt):
                print()
                break
        print("程序已退出，感谢使用。")

    def _select_main_menu(self) -> Optional[str]:
        print(f"\n==================== {self.main_menu.title} ====================")
        for i, item in enumerate(self.main_menu.items, 1):
            print(f"{i}. {item.label}")
        print("0. 退出程序")
        raw = self.ask("请输入功能编号: ")
        if raw == "0":
            return None
        index = parse_index(raw, len(self.main_menu.items), "功能编号")
        return self.main_menu.items[index].command

    def _submenu(self, title: str, options: List[Tuple[str, Callable[[], None]]]) -> None:
        while True:
            print(f"\n---------- {title} ----------")
            for i, (label, _) in enumerate(options, 1):
                print(f"{i}. {label}")
            print("0. 返回主菜单")
            print("提示: 输入 @编号 可直接跳转到其他主功能。")
            raw = self.ask("请选择: ")
            if raw == "0":
                return
            index = parse_index(raw, len(options), "菜单编号")
            try:
                options[index][1]()
            except ValidationError as exc:
                print(f"输入错误: {exc.message_zh}")
            except (ValueError, KeyError, TypeError, OSError) as exc:
                print(f"操作失败: {_error_text(exc)}")

    # --------------------------------------------------------- shared helpers

    def _require_dataset(self) -> Tuple[str, pd.DataFrame]:
        key = self.session.current_key
        if key is None or key not in self.session.worksheets:
            raise ValidationError("当前没有可用数据，请先在【数据导入】中导入 Excel 文件。")
        return key, self.session.worksheets[key]

    @staticmethod
    def _print_options(items: Sequence) -> None:
        for i, item in enumerate(items, 1):
            print(f"  {i}. {item}")

    def _pick_column(self, columns: Sequence, prompt: str, exclude: Sequence = ()):
        candidates = [c for c in columns if c not in exclude]
        if not candidates:
            raise ValidationError("没有可选择的字段。")
        self._print_options(candidates)
        return parse_column(self.ask(prompt), candidates)

    def _pick_columns(self, columns: Sequence, prompt: str, exclude: Sequence = ()) -> list:
        candidates = [c for c in columns if c not in exclude]
        if not candidates:
            raise ValidationError("没有可选择的字段。")
        self._print_options(candidates)
        return parse_column_list(self.ask(prompt), candidates)

    def _numeric_columns(self, df: pd.DataFrame) -> list:
        cols = [c for c in df.columns if detect_field_type(df[c]) == NUMERICAL]
        if not cols:
            raise ValidationError("当前数据中没有数值型字段。")
        return cols

    def _pick_numeric_column(self, df: pd.DataFrame, prompt: str):
        return self._pick_column(self._numeric_columns(df), prompt)

    @staticmethod
    def _read_text(raw: str, default: str = "") -> str:
        return raw if raw != "" else default

    @staticmethod
    def _merge(existing: List[str], new: Sequence[str]) -> List[str]:
        result = list(existing)
        for item in new:
            if item not in result:
                result.append(item)
        return result

    @staticmethod
    def _parse_index_list(raw: str, count: int, name: str) -> List[int]:
        tokens = [t for t in re.split(r"[,，\s]+", raw.strip()) if t]
        if not tokens:
            raise ValidationError(f"{name}不能为空。")
        result: List[int] = []
        for token in tokens:
            idx = parse_index(token, count, name)
            if idx not in result:
                result.append(idx)
        return result

    def _commit(self, df: pd.DataFrame, op_type: str, params: dict,
                base_key: Optional[str] = None) -> None:
        base = base_key or self.session.current_key or "result"
        new_key = self.session.add_result(base, op_type, df)
        print(f"\n[{op_type}] 处理完成，结果共 {len(df)} 行、{len(df.columns)} 列，"
              f"已设为当前工作表: {new_key}")
        print(df.head(self.session.preview_row_count).to_string())
        path = ""
        if parse_yes_no(self.ask("是否将结果保存到文件？(y/n，默认 n): "), default=False):
            fmt = parse_choice(self.ask("保存格式 (1=Excel 2=CSV，默认 1): ") or "1",
                               config.RESULT_FORMAT_CHOICES, "保存格式")[0]
            path = self.session.save_dataframe(df, op_type, fmt)
            print(f"结果已保存至: {path}")
        self.session.record(op_type, params, path)

    @staticmethod
    def _print_dict(data: dict, indent: int = 0) -> None:
        pad = "  " * indent
        for key, value in data.items():
            if isinstance(value, dict):
                print(f"{pad}{key}:")
                CLI._print_dict(value, indent + 1)
            elif isinstance(value, float):
                print(f"{pad}{key}: {value:.4f}")
            else:
                print(f"{pad}{key}: {value}")

    # ---------------------------------------------------------- 2.1 import

    def import_menu(self) -> None:
        self._submenu("数据导入", [
            ("导入 Excel 文件（选择工作表）", self._import_workbook),
            ("显示当前数据元信息", self._show_metadata),
            ("数据预览", self._preview_data),
            ("切换当前工作表", self._switch_worksheet),
            ("查看已导入的工作表列表", self._list_loaded),
        ])

    def _import_workbook(self) -> None:
        path = check_excel_path(self.ask("请输入 Excel 文件路径 (.xlsx/.xls): "))
        sheets = list_worksheets(path)
        if not sheets:
            raise ValidationError("该文件中没有可读取的工作表。")
        print(f"共发现 {len(sheets)} 个工作表:")
        self._print_options(sheets)
        raw_sel = self.ask("请输入要导入的工作表编号（多个用逗号分隔，输入 all 导入全部）: ")
        if raw_sel.lower() == "all":
            selected = list(sheets)
        else:
            selected = [sheets[i] for i in self._parse_index_list(raw_sel, len(sheets), "工作表编号")]
        data = read_worksheets(path, selected)
        base = os.path.basename(path)
        for name in selected:
            key = f"{base}:{name}"
            df = data[name]
            self.session.worksheets[key] = df
            self.session.current_key = key
            print(f"已导入 [{name}]：{len(df)} 行，{len(df.columns)} 列")
        ext = os.path.splitext(path)[1].lower().lstrip(".")
        self.session.data_files.append(DataFile(path, ext, len(sheets)))
        self.session.record("数据导入", {"file": path, "worksheets": selected})

    def _show_metadata(self) -> None:
        key, df = self._require_dataset()
        print(f"\n当前工作表: {key}")
        print(f"记录数: {len(df)}    字段数: {len(df.columns)}")
        print(f"{'序号':<6}{'字段名':<24}{'数据类型':<14}{'缺失率':<10}")
        for i, meta in enumerate(build_metadata(df), 1):
            print(f"{i:<6}{meta['name']:<24}{meta['data_type']:<14}{meta['missing_ratio']:.2%}")
        self.session.record("查看元信息", {"worksheet": key})

    def _preview_data(self) -> None:
        _, df = self._require_dataset()
        n = parse_int(self.ask(f"请输入预览行数 (1-{config.MAX_PREVIEW_ROWS}，"
                               f"默认 {self.session.preview_row_count}): "),
                      "预览行数", 1, config.MAX_PREVIEW_ROWS,
                      default=self.session.preview_row_count)
        self.session.preview_row_count = n
        print(df.head(n).to_string())

    def _switch_worksheet(self) -> None:
        keys = list(self.session.worksheets)
        if not keys:
            raise ValidationError("尚未导入任何工作表。")
        self._print_options(keys)
        idx = parse_index(self.ask("请选择工作表编号: "), len(keys), "工作表编号")
        self.session.current_key = keys[idx]
        print(f"当前工作表已切换为: {keys[idx]}")

    def _list_loaded(self) -> None:
        keys = list(self.session.worksheets)
        if not keys:
            print("尚未导入任何工作表。")
            return
        for key in keys:
            marker = "  <- 当前" if key == self.session.current_key else ""
            print(f"  {key}{marker}")

    # ------------------------------------------------------- 2.2 formatting

    def format_menu(self) -> None:
        self._submenu("数据格式操作", [
            ("行转列（聚合关键字段 + 值字段）", self._row_to_column),
            ("列转行（逐行拆分，支持分隔符识别）", self._column_to_row),
            ("枚举值替换（映射表）", self._enum_replace),
            ("数值格式化", self._number_format),
            ("日期标准化", self._date_standardize),
            ("字符串处理", self._string_process),
        ])

    def _row_to_column(self) -> None:
        _, df = self._require_dataset()
        key_field = self._pick_column(df.columns, "请选择聚合关键字段（编号或名称）: ")
        value_fields = self._pick_columns(df.columns, "请选择值字段（可多个，用逗号分隔）: ",
                                          exclude=[key_field])
        connector = self._read_text(self.ask("请输入中间连接符（默认 _，回车使用默认）: "), "_")
        prefix = self.ask("请输入前缀文本（可留空）: ")
        suffix = self.ask("请输入后缀文本（可留空）: ")
        result = row_to_column(df, key_field, value_fields, connector, prefix, suffix)
        self._commit(result, "行转列", {
            "key_field": key_field, "value_fields": value_fields,
            "connector": connector, "prefix": prefix, "suffix": suffix,
        })

    def _column_to_row(self) -> None:
        _, df = self._require_dataset()
        field = self._pick_column(df.columns, "请选择要拆分的字段（编号或名称）: ")
        print("分隔符选项: 0=自动识别, 1=逗号, 2=分号, 3=空格, 4=制表符")
        raw_delim = self.ask("请选择分隔符（默认 0）: ") or "0"
        delimiter = None if raw_delim == "0" else parse_choice(
            raw_delim, config.DELIMITER_CHOICES, "分隔符")[0]
        print("文本标记: 1=不加引号, 2=双引号, 3=单引号, 4=按需加引号")
        quoting = parse_choice(self.ask("请选择文本标记方式（默认 1）: ") or "1",
                               config.QUOTING_CHOICES, "文本标记方式")[0]
        connector = self._read_text(self.ask("请输入中间连接符（默认 _）: "), "_")
        prefix = self.ask("请输入前缀文本（可留空）: ")
        suffix = self.ask("请输入后缀文本（可留空）: ")
        result = column_to_row(df, field, delimiter, connector, prefix, suffix, quoting)
        self._commit(result, "列转行", {
            "field": field, "delimiter": delimiter, "quoting": quoting,
            "connector": connector, "prefix": prefix, "suffix": suffix,
        })

    def _enum_replace(self) -> None:
        _, df = self._require_dataset()
        field = self._pick_column(df.columns, "请选择要替换的字段（编号或名称）: ")
        path = self.ask("请输入映射表文件路径（CSV/Excel，第一列为源值，第二列为目标值）: ").strip('"')
        if not path or not os.path.isfile(path):
            raise ValidationError("映射表文件不存在，请检查路径。")
        mapping = load_mapping_table(path)
        result = apply_mapping(df, field, mapping)
        self._commit(result, "枚举值替换", {
            "field": field, "mapping_file": os.path.abspath(path), "entries": len(mapping),
        })

    def _number_format(self) -> None:
        _, df = self._require_dataset()
        columns = self._pick_columns(self._numeric_columns(df), "请选择要格式化的数值字段（多个用逗号分隔）: ")
        places = parse_int(self.ask(f"请输入小数位数 (0-{config.MAX_DECIMAL_PLACES}，"
                                    f"默认 {config.DEFAULT_DECIMAL_PLACES}): "),
                           "小数位数", 0, config.MAX_DECIMAL_PLACES,
                           default=config.DEFAULT_DECIMAL_PLACES)
        print("数值格式: 1=小数位数, 2=百分比, 3=科学计数法")
        number_format = parse_choice(self.ask("请选择数值格式（默认 1）: ") or "1",
                                     config.NUMBER_FORMAT_CHOICES, "数值格式")[0]
        result = format_numbers(df, columns, places, number_format)
        rule = self.session.formatting_rule
        rule.decimal_places = places
        rule.number_format = number_format
        rule.numeric_columns = self._merge(rule.numeric_columns, columns)
        self._commit(result, "数值格式化", {
            "columns": columns, "decimal_places": places, "number_format": number_format,
        })

    def _date_standardize(self) -> None:
        _, df = self._require_dataset()
        columns = self._pick_columns(df.columns, "请选择日期字段（多个用逗号分隔）: ")
        print("日期格式: 1=ISO 8601, 2=YYYY/MM/DD, 3=DD/MM/YYYY, 4=中文日期, 5=自定义")
        fmt, _ = parse_choice(self.ask("请选择日期格式（默认 1）: ") or "1",
                              config.DATE_FORMAT_CHOICES, "日期格式")
        if fmt == "custom":
            fmt = self.ask("请输入自定义日期格式（如 %Y%m%d）: ")
            if not fmt:
                raise ValidationError("自定义日期格式不能为空。")
            try:
                datetime(2024, 1, 2).strftime(fmt)
            except ValueError:
                raise ValidationError("自定义日期格式无效，请重新输入。") from None
        result = standardize_dates(df, columns, fmt)
        rule = self.session.formatting_rule
        rule.date_format = fmt
        rule.date_columns = self._merge(rule.date_columns, columns)
        self._commit(result, "日期标准化", {"columns": columns, "date_format": fmt})

    def _string_process(self) -> None:
        _, df = self._require_dataset()
        columns = self._pick_columns(df.columns, "请选择文本字段（多个用逗号分隔）: ")
        print("字符串处理: 1=转大写, 2=转小写, 3=首字母大写, 4=去除首尾空格, "
              "5=去除所有空格, 6=过滤特殊字符")
        mode = parse_choice(self.ask("请选择处理方式: "), config.STRING_MODE_CHOICES, "处理方式")[0]
        result = process_strings(df, columns, mode)
        rule = self.session.formatting_rule
        rule.string_processing_mode = mode
        rule.string_columns = self._merge(rule.string_columns, columns)
        self._commit(result, "字符串处理", {"columns": columns, "mode": mode})

    # ------------------------------------------------------- 2.3 cleaning

    def clean_menu(self) -> None:
        self._submenu("数据内容清洗", [
            ("缺失值统计", self._missing_statistics),
            ("缺失值删除", self._delete_missing),
            ("缺失值填充", self._fill_missing),
            ("IQR 异常值检测", self._detect_iqr),
            ("Z-score 标准化", self._zscore_normalize),
            ("异常值处理（标记 / 替换 / 删除）", self._handle_outliers),
        ])

    def _missing_statistics(self) -> None:
        key, df = self._require_dataset()
        stats = missing_statistics(df)
        print("\n字段维度缺失统计:")
        print(stats["fields"].to_string(index=False))
        print("\n记录维度缺失统计:")
        self._print_dict(stats["records"])
        self.session.record("缺失值统计", {"worksheet": key})

    def _delete_missing(self) -> None:
        _, df = self._require_dataset()
        print("删除方式: 1=按记录删除（删除含缺失值的记录）, 2=按字段删除（删除缺失率超过阈值的字段）")
        mode = parse_choice(self.ask("请选择删除方式（默认 1）: ") or "1",
                            {"1": ("record", "按记录删除"), "2": ("field", "按字段删除")},
                            "删除方式")[0]
        if mode == "record":
            raw_cols = self.ask("请输入参与判断的字段（多个用逗号分隔，留空表示全部字段）: ")
            cols = parse_column_list(raw_cols, df.columns) if raw_cols else None
            result = delete_missing_records(df, cols)
            params = {"mode": "record", "columns": cols}
        else:
            threshold = parse_float(self.ask("请输入缺失率阈值 (0-1，默认 0.5): "),
                                    "缺失率阈值", 0.0, 1.0, default=0.5)
            result = delete_missing_fields(df, threshold)
            params = {"mode": "field", "threshold": threshold}
        print(f"删除前: {len(df)} 行 {len(df.columns)} 列；删除后: {len(result)} 行 {len(result.columns)} 列")
        self._commit(result, "缺失值删除", params)

    def _fill_missing(self) -> None:
        _, df = self._require_dataset()
        field = self._pick_column(df.columns, "请选择要填充的字段（编号或名称）: ")
        print("填充方式:")
        for num, (_, label) in config.MISSING_FILL_CHOICES.items():
            print(f"  {num}. {label}")
        method, _ = parse_choice(self.ask("请选择填充方式（默认 1）: ") or "1",
                                 config.MISSING_FILL_CHOICES, "填充方式")
        if method == "constant":
            value = self.ask("请输入填充常量: ")
            if value == "":
                raise ValidationError("填充常量不能为空。")
            method = f"constant:{value}"
        result = handle_missing_values_fill(df, field, method)
        self._commit(result, "缺失值填充", {"field": field, "method": method})

    def _detect_iqr(self) -> None:
        key, df = self._require_dataset()
        field = self._pick_numeric_column(df, "请选择要检测的数值字段（编号或名称）: ")
        lower, upper = iqr_bounds(df, field)
        outliers = detect_outliers_iqr(df, field)
        print(f"IQR 边界: 下界 = {lower:.4f}，上界 = {upper:.4f}")
        ratio = len(outliers) / len(df) if len(df) else 0.0
        print(f"检测到异常值记录 {len(outliers)} 条（占比 {ratio:.2%}）")
        if not outliers.empty:
            print(outliers.head(self.session.preview_row_count).to_string())
        self.session.record("IQR异常值检测", {"worksheet": key, "field": field,
                                              "lower": lower, "upper": upper,
                                              "outlier_count": int(len(outliers))})

    def _zscore_normalize(self) -> None:
        _, df = self._require_dataset()
        field = self._pick_numeric_column(df, "请选择要标准化的数值字段（编号或名称）: ")
        result = df.copy()
        new_col = f"{field}_zscore"
        result[new_col] = zscore_normalize(df, field)
        print(f"Z-score 标准化结果已写入新字段 [{new_col}]（常用异常阈值为 {config.DEFAULT_ZSCORE_THRESHOLD}）。")
        self._commit(result, "Z-score标准化", {"field": field, "new_field": new_col})

    def _handle_outliers(self) -> None:
        _, df = self._require_dataset()
        field = self._pick_numeric_column(df, "请选择要处理的数值字段（编号或名称）: ")
        print("检测方法: 1=IQR 方法, 2=Z-score 方法")
        method, _ = parse_choice(self.ask("请选择检测方法（默认 1）: ") or "1",
                                 config.OUTLIER_METHOD_CHOICES, "检测方法")
        print("处理方式: 1=标记异常值, 2=替换为边界值, 3=删除异常记录")
        mode, _ = parse_choice(self.ask("请选择处理方式（默认 1）: ") or "1",
                               config.OUTLIER_MODE_CHOICES, "处理方式")
        threshold = config.DEFAULT_ZSCORE_THRESHOLD
        if method == "zscore":
            threshold = parse_float(self.ask(f"请输入 Z-score 阈值（默认 {config.DEFAULT_ZSCORE_THRESHOLD}）: "),
                                    "Z-score 阈值", 0.0001, 100.0,
                                    default=config.DEFAULT_ZSCORE_THRESHOLD)
        result = handle_outliers(df, field, method, mode, threshold)
        self._commit(result, "异常值处理", {
            "field": field, "method": method, "mode": mode, "threshold": threshold,
        })

    # ------------------------------------------------------- 2.4 analysis

    def analysis_menu(self) -> None:
        self._submenu("统计分析", [
            ("描述性统计", self._descriptive_stats),
            ("频数分布（等宽 / 等频分箱）", self._frequency_distribution),
            ("相关系数（Pearson / Spearman）", self._correlation),
        ])

    def _descriptive_stats(self) -> None:
        key, df = self._require_dataset()
        field = self._pick_column(df.columns, "请选择字段（编号或名称）: ")
        stats = get_descriptive_stats(df, field)
        print(f"\n字段 [{field}] 描述性统计:")
        self._print_dict(stats)
        self.session.record("描述性统计", {"worksheet": key, "field": field})

    def _frequency_distribution(self) -> None:
        key, df = self._require_dataset()
        field = self._pick_numeric_column(df, "请选择数值字段（编号或名称）: ")
        print("分箱方式: 1=等宽分箱, 2=等频分箱")
        method, _ = parse_choice(self.ask("请选择分箱方式（默认 1）: ") or "1",
                                 config.BINNING_CHOICES, "分箱方式")
        bins = parse_int(self.ask(f"请输入分箱数量 (1-{config.MAX_BIN_COUNT}，"
                                  f"默认 {config.DEFAULT_BIN_COUNT}): "),
                         "分箱数量", 1, config.MAX_BIN_COUNT, default=config.DEFAULT_BIN_COUNT)
        table = frequency_distribution(df, field, method, bins)
        print(table.to_string(index=False))
        self.session.record("频数分布", {"worksheet": key, "field": field,
                                        "method": method, "bin_count": bins})

    def _correlation(self) -> None:
        key, df = self._require_dataset()
        numeric = self._numeric_columns(df)
        if len(numeric) < 2:
            raise ValidationError("相关分析至少需要两个数值字段。")
        print("分析方式: 1=两字段相关系数, 2=数值字段相关矩阵")
        mode = parse_choice(self.ask("请选择分析方式（默认 1）: ") or "1",
                            {"1": ("pair", "两字段相关系数"), "2": ("matrix", "相关矩阵")},
                            "分析方式")[0]
        print("相关方法: 1=Pearson, 2=Spearman")
        method, _ = parse_choice(self.ask("请选择相关方法（默认 1）: ") or "1",
                                 config.CORRELATION_CHOICES, "相关方法")
        if mode == "pair":
            x = self._pick_column(numeric, "请选择第一个字段: ")
            y = self._pick_column(numeric, "请选择第二个字段: ", exclude=[x])
            coef = correlation(df, x, y, method)
            print(f"{method} 相关系数 ({x}, {y}) = {coef:.4f}")
        else:
            raw = self.ask("请选择字段（多个用逗号分隔，留空表示全部数值字段）: ")
            cols = parse_column_list(raw, numeric) if raw else numeric
            matrix = correlation_matrix(df, cols, method)
            print(matrix.round(4).to_string())
        self.session.record("相关系数", {"worksheet": key, "mode": mode, "method": method})

    # ------------------------------------------------------- 2.5 export

    def export_menu(self) -> None:
        self._submenu("数据拆分与导出", [
            ("按字段拆分并导出为多个 Excel 文件（每个值一个文件）",
             lambda: self._split_export("excel_files")),
            ("按字段拆分并导出为单个工作簿（每个值一个工作表）",
             lambda: self._split_export("excel_workbook")),
            ("批量导出为 CSV 文件", lambda: self._split_export("csv")),
        ])

    def _split_export(self, mode: str) -> None:
        key, df = self._require_dataset()
        field = self._pick_column(df.columns, "请选择拆分字段（编号或名称）: ")
        apply_rule = parse_yes_no(self.ask("是否应用已配置的格式化规则？(y/n，默认 n): "), default=False)
        formatter = None
        if apply_rule:
            rule = self.session.formatting_rule
            if rule.is_empty():
                print("提示: 尚未配置格式化规则，将按原始数据导出。")
            else:
                formatter = rule.apply
        groups = split_by_field(df, field)
        if not groups:
            raise ValidationError("拆分字段没有有效取值，无法导出。")
        default_dir = os.path.join(self.session.output_dir,
                                   f"export_{datetime.now():%Y%m%d_%H%M%S}")
        out_dir = self.ask(f"请输入输出目录（默认 {default_dir}）: ").strip('"') or default_dir
        base = sanitize_file_name(key)

        if mode == "excel_files":
            files = export_split_excel(groups, out_dir, base, formatter)
        elif mode == "excel_workbook":
            path = os.path.join(out_dir, f"{base}_split.xlsx")
            files = export_split_workbook(groups, path, formatter)
        else:
            print("分隔符: 1=逗号, 2=分号")
            sep = parse_choice(self.ask("请选择 CSV 分隔符（默认 1）: ") or "1",
                               {"1": (",", "逗号"), "2": (";", "分号")}, "分隔符")[0]
            files = export_split_csv(groups, out_dir, base, sep=sep, formatter=formatter)

        print(f"共导出 {len(files)} 个文件/工作表:")
        for item in files:
            label = f" (工作表: {item.worksheet_name})" if item.worksheet_name else ""
            print(f"  {item.file_path}{label}")
        self.session.record("数据拆分导出", {
            "worksheet": key, "split_field": field, "mode": mode,
            "apply_formatting": apply_rule, "groups": len(groups),
        }, os.path.abspath(out_dir))

    # ------------------------------------------------------- 2.6 history

    def history_menu(self) -> None:
        self._submenu("操作历史", [
            ("查看操作历史", self._view_history),
            ("保存操作历史", self._save_history),
            ("加载操作历史", self._load_history),
            ("保存当前数据结果", self._save_current_result),
        ])

    def _view_history(self) -> None:
        ops = self.session.history.operations
        if not ops:
            print("暂无操作记录。")
            return
        print(f"{'序号':<6}{'操作类型':<16}{'时间':<22}{'结果路径'}")
        for i, op in enumerate(ops, 1):
            print(f"{i:<6}{op.operation_type:<16}{op.timestamp:%Y-%m-%d %H:%M:%S}  {op.result_path or '-'}")
            print(f"       参数: {op.parameters}")

    def _save_history(self) -> None:
        default = os.path.join(self.session.output_dir, f"history_{self.session.session_id}.json")
        raw = self.ask(f"请输入保存路径（默认 {default}）: ").strip('"')
        path = self.session.history.save(raw or default)
        print(f"操作历史已保存至: {path}")

    def _load_history(self) -> None:
        raw = self.ask("请输入历史记录文件路径（JSON）: ").strip('"')
        if not raw or not os.path.isfile(raw):
            raise ValidationError("历史记录文件不存在，请检查路径。")
        count = self.session.history.load(raw)
        print(f"已加载 {count} 条历史记录。")

    def _save_current_result(self) -> None:
        key, df = self._require_dataset()
        fmt = parse_choice(self.ask("保存格式 (1=Excel 2=CSV，默认 1): ") or "1",
                           config.RESULT_FORMAT_CHOICES, "保存格式")[0]
        path = self.session.save_dataframe(df, key, fmt)
        self.session.record("保存结果", {"worksheet": key, "format": fmt}, path)
        print(f"结果已保存至: {path}")
