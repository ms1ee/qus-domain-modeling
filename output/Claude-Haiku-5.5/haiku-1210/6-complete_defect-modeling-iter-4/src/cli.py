"""Interactive command-line interface of the data preprocessing and analysis tool."""
import os
import re
from typing import Any, Dict, List, Optional

import pandas as pd

from src import analysis, data_loader, data_processor, exporter, formatting, transform
from src.formatting import FormattingConfig
from src.history import HistoryManager

MAIN_MENU_ITEMS = [
    "数据导入与元数据",
    "数据格式操作",
    "数据内容清洗",
    "统计分析",
    "数据拆分与导出",
    "操作历史记录",
]
TYPE_LABELS = {"numerical": "数值型", "categorical": "分类型", "date": "日期型"}
DELIMITER_CHOICES = [",", ";", " ", "\n", "|"]
DELIMITER_LABELS = ["逗号 ,", "分号 ;", "空格", "换行", "竖线 |"]
MARK_MODE_KEYS = ["none", "single", "double"]
MARK_LABELS = ["无标记", "单引号 '", "双引号 \""]
NUMBER_LABELS = ["普通小数", "百分比", "科学计数法"]
STRING_LABELS = ["转为大写", "转为小写", "首字母大写", "去除首尾空格", "去除所有空格", "过滤特殊字符"]
HANDLING_LABELS = ["标记异常值（新增标记列）", "截断至IQR上下界", "替换为缺失值"]
HANDLING_KEYS = ["mark", "clip", "nan"]
FILL_LABELS = ["均值", "中位数", "众数", "前向填充", "后向填充", "填充为0", "自定义常量"]
FILL_KEYS = ["mean", "median", "mode", "ffill", "bfill", "zero"]
BIN_LABELS = ["等宽分箱", "等频分箱"]
BIN_KEYS = ["equal_width", "equal_frequency"]
CORR_LABELS = ["Pearson", "Spearman"]
CORR_KEYS = ["pearson", "spearman"]


class ControlFlow(Exception):
    """Base class for navigation signals (not treated as operation errors)."""


class ReturnToMain(ControlFlow):
    """User asked to return to the main menu."""


class SwitchMenu(ControlFlow):
    """User asked to jump directly to another main-menu function (1-based index)."""

    def __init__(self, choice: int):
        super().__init__(choice)
        self.choice = choice


class QuitApp(ControlFlow):
    """User asked to quit the program."""


def _safe_stem(text: Any) -> str:
    return re.sub(r'[\\/:*?"<>|\s]+', "_", str(text)).strip("_") or "result"


class CommandLineApp:
    """Interactive application with menus, operations and state management."""

    def __init__(self) -> None:
        self.workbook: Optional[data_loader.WorkbookInfo] = None
        self.raw_sheets: Dict[str, pd.DataFrame] = {}
        self.current_sheet: Optional[str] = None
        self.df: Optional[pd.DataFrame] = None
        self.preview_rows = 5
        self.config = FormattingConfig()
        self.history = HistoryManager()
        self.menus = {
            1: self.import_menu,
            2: self.format_menu,
            3: self.clean_menu,
            4: self.stats_menu,
            5: self.export_menu,
            6: self.history_menu,
        }

    # ------------------------------------------------------------------ main loop
    def run(self) -> None:
        print("欢迎使用命令行数据预处理与分析工具")
        pending: Optional[int] = None
        while True:
            try:
                if pending is None:
                    choice = self._choose("主菜单", MAIN_MENU_ITEMS, main=True)
                else:
                    choice, pending = pending, None
                self.menus[choice]()
            except ReturnToMain:
                pending = None
            except SwitchMenu as exc:
                pending = exc.choice
            except QuitApp:
                print("程序已退出。")
                return
            except KeyboardInterrupt:
                print("\n程序已退出。")
                return

    # ------------------------------------------------------------------ input helpers
    def _ask(self, prompt: str) -> str:
        try:
            raw = input(prompt).strip()
        except EOFError:
            raise QuitApp()
        lowered = raw.lower()
        if lowered == "/m":
            raise ReturnToMain()
        if lowered == "/q":
            raise QuitApp()
        if lowered.startswith("/j"):
            number = lowered[2:]
            if number.isdigit() and 1 <= int(number) <= len(MAIN_MENU_ITEMS):
                raise SwitchMenu(int(number))
            print("无效的功能编号，请输入 1 到 6 之间的编号（例如 /j3）。")
            return self._ask(prompt)
        return raw

    def _ask_int(self, prompt: str, minimum: int, maximum: int, default: Optional[int] = None) -> int:
        while True:
            raw = self._ask(prompt)
            if raw == "" and default is not None:
                return default
            try:
                value = int(raw)
            except ValueError:
                print("输入无效：请输入整数。")
                continue
            if minimum <= value <= maximum:
                return value
            print(f"输入无效：请输入 {minimum} 到 {maximum} 之间的整数。")

    def _ask_float(self, prompt: str, minimum: float, maximum: float) -> float:
        while True:
            raw = self._ask(prompt)
            try:
                value = float(raw)
            except ValueError:
                print("输入无效：请输入数字。")
                continue
            if minimum <= value <= maximum:
                return value
            print(f"输入无效：请输入 {minimum} 到 {maximum} 之间的数字。")

    def _ask_yes_no(self, prompt: str, default: Optional[bool] = None) -> bool:
        while True:
            raw = self._ask(prompt).lower()
            if raw == "" and default is not None:
                return default
            if raw in ("y", "yes", "是"):
                return True
            if raw in ("n", "no", "否"):
                return False
            print("输入无效：请输入 y 或 n。")

    def _pick(self, labels: List[str], prompt: str, default: Optional[int] = None) -> int:
        """Show numbered options and return the 1-based choice."""
        for index, label in enumerate(labels, 1):
            print(f"  {index}. {label}")
        return self._ask_int(prompt, 1, len(labels), default)

    def _choose(self, title: str, labels: List[str], main: bool = False) -> int:
        print(f"\n========== {title} ==========")
        for index, label in enumerate(labels, 1):
            print(f"  {index}. {label}")
        if main:
            print("  0. 退出程序")
        else:
            print("  0. 返回主菜单")
            print("  提示：输入 /j编号 可直接切换功能（如 /j3），输入 /m 返回主菜单，输入 /q 退出程序")
        while True:
            raw = self._ask("请输入功能编号: ")
            if raw == "0":
                if main:
                    raise QuitApp()
                raise ReturnToMain()
            if raw.isdigit() and 1 <= int(raw) <= len(labels):
                return int(raw)
            print("输入无效：请输入菜单中的编号（0 为返回/退出）。")

    def _feature_menu(self, title: str, items: List) -> None:
        labels = [label for label, _ in items]
        while True:
            index = self._choose(title, labels)
            label, handler = items[index - 1]
            self._run(label, handler)

    def _run(self, label: str, handler) -> None:
        try:
            handler()
        except ControlFlow:
            raise
        except Exception as exc:
            self.history.add(label, "失败")
            print(f"操作失败：{exc}")
            return
        self.history.add(label, "成功")

    def _require_data(self) -> None:
        if self.df is None:
            raise ValueError("请先在『数据导入与元数据』中导入Excel文件")

    def _require_raw(self) -> None:
        if not self.raw_sheets:
            raise ValueError("请先导入Excel文件")

    def _candidate_columns(self, numeric: bool) -> List[Any]:
        self._require_data()
        columns = [c for c in self.df.columns if (not numeric or analysis.is_numerical_series(self.df[c]))]
        if not columns:
            raise ValueError("没有符合条件的字段" + ("（需要数值字段）" if numeric else ""))
        return columns

    @staticmethod
    def _resolve_column(token: str, candidates: List[Any]) -> Any:
        if token.isdigit():
            index = int(token)
            if 1 <= index <= len(candidates):
                return candidates[index - 1]
            return None
        for column in candidates:
            if str(column) == token:
                return column
        return None

    def _select_columns(self, prompt: str, numeric: bool = False, single: bool = False) -> List[Any]:
        candidates = self._candidate_columns(numeric)
        for index, column in enumerate(candidates, 1):
            print(f"  {index}. {column}")
        while True:
            raw = self._ask(prompt)
            tokens = [t.strip() for t in re.split(r"[,，]", raw) if t.strip()]
            if not tokens:
                print("请输入字段编号或名称。")
                continue
            if single and len(tokens) > 1:
                print("只能选择一个字段。")
                continue
            chosen: List[Any] = []
            invalid = None
            for token in tokens:
                column = self._resolve_column(token, candidates)
                if column is None:
                    invalid = token
                    break
                if column not in chosen:
                    chosen.append(column)
            if invalid is not None:
                print(f"字段无效：{invalid}")
                continue
            return chosen

    def _select_column(self, prompt: str, numeric: bool = False) -> Any:
        return self._select_columns(prompt, numeric=numeric, single=True)[0]

    def _select_delimiter(self) -> str:
        labels = DELIMITER_LABELS + ["自定义"]
        index = self._pick(labels, "请选择分隔符 (默认 1): ", default=1)
        if index <= len(DELIMITER_CHOICES):
            return DELIMITER_CHOICES[index - 1]
        custom = self._ask("请输入自定义分隔符: ")
        if custom == "":
            raise ValueError("自定义分隔符不能为空")
        return custom

    def _ask_text(self, prompt: str, default: str = "") -> str:
        raw = self._ask(prompt)
        return raw if raw != "" else default

    def _export_frame(self, df: pd.DataFrame, stem: str) -> None:
        default_path = os.path.join("output", f"{_safe_stem(stem)}.xlsx")
        path = self._ask(f"请输入保存路径 (默认 {default_path}): ") or default_path
        written = exporter.export_dataframe(df, path, exporter.make_legal_sheet_name(stem))
        self.history.add(f"导出结果:{stem}", "成功", result_path=written)
        print(f"已保存到: {os.path.abspath(written)}")

    def _offer_save(self, obj: Any, stem: str) -> None:
        if not self._ask_yes_no("是否保存该结果到文件？(y/n): ", default=False):
            return
        ext = ".json" if isinstance(obj, dict) else ".xlsx"
        default_path = os.path.join("output", f"{_safe_stem(stem)}{ext}")
        path = self._ask(f"请输入保存路径 (默认 {default_path}): ") or default_path
        written = self.history.save_result(obj, path)
        self.history.add(f"保存结果:{stem}", "成功", result_path=written)
        print(f"已保存到: {os.path.abspath(written)}")

    def _preview_and_adopt(self, result: pd.DataFrame, stem: str) -> None:
        print(result.head(self.preview_rows).to_string(index=False))
        print(f"结果共 {len(result)} 行 × {result.shape[1]} 列")
        if self._ask_yes_no("是否将该结果设为当前工作数据？(y/n): ", default=False):
            self.df = result
            print("当前工作数据已更新。")
        if self._ask_yes_no("是否将该结果导出为Excel文件？(y/n): ", default=False):
            self._export_frame(result, stem)

    @staticmethod
    def _format_obj(obj: Any, indent: int = 0) -> str:
        pad = " " * indent
        if isinstance(obj, pd.DataFrame):
            return obj.to_string(index=False, max_rows=100)
        if isinstance(obj, dict):
            lines = []
            for key, value in obj.items():
                if isinstance(value, (dict, pd.DataFrame)):
                    lines.append(f"{pad}{key}:")
                    lines.append(CommandLineApp._format_obj(value, indent + 2))
                elif isinstance(value, float):
                    lines.append(f"{pad}{key}: {value:.4f}")
                else:
                    lines.append(f"{pad}{key}: {value}")
            return "\n".join(lines)
        if isinstance(obj, list):
            return "\n".join(f"{pad}{item}" for item in obj)
        return f"{pad}{obj}"

    # ------------------------------------------------------------------ 1. data import
    def import_menu(self) -> None:
        self._feature_menu("数据导入与元数据", [
            ("导入Excel文件", self.import_excel),
            ("查看数据元数据", self.show_metadata),
            ("数据预览", self.preview_data),
            ("切换工作表", self.switch_sheet),
            ("恢复为原始数据", self.reset_data),
        ])

    def import_excel(self) -> None:
        path = self._ask("请输入Excel文件路径(.xlsx/.xls): ").strip('"').strip("'")
        data_loader.validate_excel_path(path)
        names = data_loader.list_sheet_names(path)
        print("检测到以下工作表：")
        for index, name in enumerate(names, 1):
            print(f"  {index}. {name}")
        print(f"工作表数量：{len(names)}")
        mode = self._pick(["单个工作表", "多个工作表", "全部工作表"], "请选择导入方式 (1-3): ")
        if mode == 1:
            index = self._ask_int(f"请输入工作表编号 (1-{len(names)}): ", 1, len(names))
            selected = [names[index - 1]]
        elif mode == 2:
            selected = self._ask_multi_sheets(names)
        else:
            selected = list(names)
        info, sheets = data_loader.load_sheets(path, selected)
        self.workbook = info
        self.raw_sheets = sheets
        self.current_sheet = selected[0]
        self.df = sheets[selected[0]].copy()
        self.config = FormattingConfig()
        print(f"导入成功：{info.file_name}，共 {info.sheet_count} 个工作表，已导入 {len(selected)} 个。")
        print(f"当前工作表：{self.current_sheet}，{self.df.shape[0]} 行 × {self.df.shape[1]} 列")

    def _ask_multi_sheets(self, names: List[str]) -> List[str]:
        while True:
            raw = self._ask("请输入要导入的工作表编号（逗号分隔，如 1,3）: ")
            tokens = [t.strip() for t in re.split(r"[,，]", raw) if t.strip()]
            if not tokens or not all(t.isdigit() for t in tokens):
                print("输入无效：请输入逗号分隔的工作表编号。")
                continue
            indexes = [int(t) for t in tokens]
            if any(not 1 <= i <= len(names) for i in indexes):
                print(f"输入无效：编号必须在 1 到 {len(names)} 之间。")
                continue
            return [names[i - 1] for i in dict.fromkeys(indexes)]

    def show_metadata(self) -> None:
        self._require_data()
        meta = data_loader.build_metadata(self.df)
        print(f"字段数量：{meta['fieldCount']}    生成时间：{meta['generatedAt']:%Y-%m-%d %H:%M:%S}")
        rows = [{
            "字段名": field_info["name"],
            "数据类型": TYPE_LABELS.get(field_info["dataType"], field_info["dataType"]),
            "缺失率": f"{field_info['missingRate']:.2%}",
        } for field_info in meta["fields"]]
        print(pd.DataFrame(rows).to_string(index=False) if rows else "无字段")

    def preview_data(self) -> None:
        self._require_data()
        rows = self._ask_int(f"请输入预览行数 (1-1000，默认 {self.preview_rows}): ", 1, 1000,
                             default=self.preview_rows)
        self.preview_rows = rows
        print(data_loader.preview(self.df, rows).to_string())

    def switch_sheet(self) -> None:
        self._require_raw()
        names = list(self.raw_sheets)
        if len(names) == 1:
            print("当前仅导入了一个工作表。")
            return
        index = self._pick(names, f"请选择工作表 (1-{len(names)}): ")
        self.current_sheet = names[index - 1]
        self.df = self.raw_sheets[self.current_sheet].copy()
        print(f"已切换到工作表：{self.current_sheet}（数据已恢复为该工作表的原始数据）")

    def reset_data(self) -> None:
        self._require_raw()
        self.df = self.raw_sheets[self.current_sheet].copy()
        self.config = FormattingConfig()
        print("已恢复为原始数据，格式化规则已清空。")

    # ------------------------------------------------------------------ 2. format operations
    def format_menu(self) -> None:
        self._feature_menu("数据格式操作", [
            ("行转列（聚合）", self.row_to_column_op),
            ("列转行（逐行）", self.column_to_row_op),
            ("配置格式化规则", self.configure_format_rules),
            ("将格式化规则应用到当前数据", self.apply_format_rules),
            ("查看当前格式化规则", self.show_format_config),
        ])

    def row_to_column_op(self) -> None:
        self._require_data()
        key = self._select_column("请选择聚合关键字段（编号或名称）: ")
        value = self._select_column("请选择需要合并的值字段（编号或名称）: ")
        print("请选择分隔符：")
        delimiter = self._select_delimiter()
        connector = self._ask_text("请输入中间连接符（可留空）: ")
        prefix = self._ask_text("请输入前缀文本（可留空）: ")
        suffix = self._ask_text("请输入后缀文本（可留空）: ")
        result = transform.row_to_column(self.df, key, value, delimiter, connector, prefix, suffix)
        self._preview_and_adopt(result, "行转列结果")

    def column_to_row_op(self) -> None:
        self._require_data()
        columns = self._select_columns("请选择需要逐行合并的字段（编号或名称，逗号分隔）: ")
        print("请选择分隔符：")
        delimiter = self._select_delimiter()
        connector = self._ask_text("请输入字段名与值之间的连接符（默认 :）: ", ":")
        prefix = self._ask_text("请输入前缀文本（可留空）: ")
        suffix = self._ask_text("请输入后缀文本（可留空）: ")
        print("文本标记方式：")
        mark = MARK_MODE_KEYS[self._pick(MARK_LABELS, "请选择文本标记方式 (默认 1): ", default=1) - 1]
        include_names = self._ask_yes_no("是否包含字段名？(y/n，默认 y): ", default=True)
        result = transform.column_to_row(self.df, columns, delimiter, connector, prefix, suffix,
                                         mark, include_names)
        self._preview_and_adopt(result, "列转行结果")

    def configure_format_rules(self) -> None:
        self._require_data()
        print("格式化规则类型：")
        kind = self._pick(["字段枚举值映射替换", "数值格式化", "日期标准化", "字符串处理"],
                          "请选择规则类型 (1-4): ")
        if kind == 1:
            column = self._select_column("请选择需要映射替换的字段（编号或名称）: ")
            path = self._ask("请输入映射表文件路径(.xlsx/.csv，第一列原值、第二列新值): ").strip('"').strip("'")
            table = formatting.load_mapping_table(path)
            self.config.mappings[column] = table
            print(f"已配置映射规则：{column}，共 {len(table)} 条记录")
        elif kind == 2:
            columns = self._select_columns("请选择需要数值格式化的字段（编号或名称，逗号分隔）: ", numeric=True)
            self.config.numeric_columns = columns
            self.config.decimal_places = self._ask_int("请输入小数位数 (0-10，默认 2): ", 0, 10, default=2)
            mode_index = self._pick(NUMBER_LABELS, "请选择数值格式 (默认 1): ", default=1)
            self.config.number_mode = formatting.NUMBER_MODES[mode_index - 1]
            print("数值格式化规则已配置。")
        elif kind == 3:
            columns = self._select_columns("请选择日期字段（编号或名称，逗号分隔）: ")
            self.config.date_columns = columns
            print("日期格式：")
            index = self._pick(list(formatting.DATE_FORMATS), "请选择日期格式 (默认 1): ", default=1)
            self.config.date_format = formatting.DATE_FORMATS[index - 1]
            print("日期标准化规则已配置。")
        else:
            columns = self._select_columns("请选择需要字符串处理的字段（编号或名称，逗号分隔）: ")
            self.config.string_columns = columns
            index = self._pick(STRING_LABELS, "请选择字符串处理方式 (1-6): ")
            self.config.string_mode = formatting.STRING_MODES[index - 1]
            print("字符串处理规则已配置。")

    def apply_format_rules(self) -> None:
        self._require_data()
        if self.config.is_empty():
            raise ValueError("尚未配置任何格式化规则")
        self.df = formatting.apply_format_config(self.df, self.config)
        self.config = FormattingConfig()
        print("格式化规则已应用到当前数据，规则配置已清空（避免重复应用）。")

    def show_format_config(self) -> None:
        print(self.config.describe())

    # ------------------------------------------------------------------ 3. data cleaning
    def clean_menu(self) -> None:
        self._feature_menu("数据内容清洗", [
            ("缺失值统计", self.missing_stats_op),
            ("删除缺失值", self.delete_missing_op),
            ("填充缺失值", self.fill_missing_op),
            ("IQR异常值检测", self.iqr_detect_op),
            ("异常值处理", self.outlier_handle_op),
            ("Z-score标准化", self.zscore_op),
        ])

    def missing_stats_op(self) -> None:
        self._require_data()
        field_stats, record_stats = data_processor.missing_statistics(self.df)
        print("按字段统计：")
        print(field_stats.to_string(index=False))
        affected = int((record_stats["missing_count"] > 0).sum())
        print(f"\n按记录统计：共 {len(record_stats)} 条记录，其中 {affected} 条存在缺失值")
        if affected:
            print(record_stats[record_stats["missing_count"] > 0].head(self.preview_rows).to_string(index=False))

    def delete_missing_op(self) -> None:
        self._require_data()
        print("1. 删除存在缺失值的记录  2. 删除缺失率超过阈值的字段")
        mode = self._pick(["删除存在缺失值的记录", "删除缺失率超过阈值的字段"], "请选择 (1-2): ")
        before = self.df.shape
        if mode == 1:
            if self._ask_yes_no("是否针对全部字段检查缺失？(y/n，默认 y): ", default=True):
                self.df = data_processor.delete_missing_rows(self.df, None)
            else:
                columns = self._select_columns("请选择检查缺失的字段（编号或名称，逗号分隔）: ")
                self.df = data_processor.delete_missing_rows(self.df, columns)
        else:
            threshold = self._ask_float("请输入缺失率阈值 (0-1，如 0.5，超过则删除该字段): ", 0.0, 1.0)
            self.df = data_processor.drop_missing_columns(self.df, threshold)
        print(f"删除完成：{before} -> {self.df.shape}")

    def fill_missing_op(self) -> None:
        self._require_data()
        column = self._select_column("请选择需要填充的字段（编号或名称）: ")
        print("填充方式：")
        index = self._pick(FILL_LABELS, "请选择填充方式 (1-7): ")
        if index == 7:
            value = self._ask("请输入填充常量: ")
            method = f"constant:{value}"
        else:
            method = FILL_KEYS[index - 1]
        self.df = data_processor.handle_missing_values_fill(self.df, column, method)
        print(f"缺失值已填充，该字段剩余缺失数：{int(self.df[column].isna().sum())}")

    def iqr_detect_op(self) -> None:
        self._require_data()
        column = self._select_column("请选择数值字段（编号或名称）: ", numeric=True)
        lower, upper = analysis.iqr_bounds(self.df[column])
        outliers = analysis.detect_outliers_iqr(self.df, column)
        print(f"IQR 异常值范围：[{lower:.4f}, {upper:.4f}]")
        print(f"检测到 {len(outliers)} 条异常记录")
        if len(outliers):
            print(outliers.head(self.preview_rows).to_string())
            self._offer_save(outliers, f"{column}_异常记录")

    def outlier_handle_op(self) -> None:
        self._require_data()
        column = self._select_column("请选择数值字段（编号或名称）: ", numeric=True)
        print("异常值处理方式：")
        handling = HANDLING_KEYS[self._pick(HANDLING_LABELS, "请选择处理方式 (1-3): ") - 1]
        self.df = data_processor.handle_outliers(self.df, column, handling)
        if handling == "mark":
            print(f"已新增标记列 {column}_is_outlier，异常值数量："
                  f"{int(self.df[column + '_is_outlier'].sum())}")
        else:
            print("异常值处理完成。")

    def zscore_op(self) -> None:
        self._require_data()
        column = self._select_column("请选择数值字段（编号或名称）: ", numeric=True)
        numeric = pd.to_numeric(self.df[column], errors="coerce")
        print(f"均值：{numeric.mean():.4f}    标准差：{numeric.std():.4f}")
        self.df = data_processor.zscore_normalize(self.df, column)
        print(f"Z-score 标准化完成，新增字段：{column}_zscore")

    # ------------------------------------------------------------------ 4. statistics
    def stats_menu(self) -> None:
        self._feature_menu("统计分析", [
            ("描述性统计", self.descriptive_op),
            ("频数分布与分箱", self.distribution_op),
            ("相关系数分析", self.correlation_op),
        ])

    def descriptive_op(self) -> None:
        self._require_data()
        column = self._select_column("请选择字段（编号或名称）: ")
        stats = analysis.get_descriptive_stats(self.df, column)
        print(self._format_obj(stats))
        self._offer_save(stats, f"{column}_描述统计")

    def distribution_op(self) -> None:
        self._require_data()
        column = self._select_column("请选择数值字段（编号或名称）: ", numeric=True)
        print("分箱方法：")
        method = BIN_KEYS[self._pick(BIN_LABELS, "请选择分箱方法 (1-2): ") - 1]
        bins = self._ask_int("请输入分箱数量 (2-100，默认 10): ", 2, 100, default=10)
        table = analysis.frequency_distribution(self.df, column, method, bins)
        print(table.to_string(index=False))
        self._offer_save(table, f"{column}_频数分布")

    def correlation_op(self) -> None:
        self._require_data()
        print("相关系数方法：")
        method = CORR_KEYS[self._pick(CORR_LABELS, "请选择方法 (1-2): ") - 1]
        print("分析方式：")
        mode = self._pick(["两个字段的相关系数", "全部数值字段的相关矩阵"], "请选择 (1-2): ")
        if mode == 1:
            first = self._select_column("请选择第一个数值字段（编号或名称）: ", numeric=True)
            second = self._select_column("请选择第二个数值字段（编号或名称）: ", numeric=True)
            if first == second:
                raise ValueError("请选择两个不同的字段")
            coefficient = analysis.correlation(self.df, first, second, method)
            print(f"{first} 与 {second} 的 {method} 相关系数：{coefficient:.4f}")
        else:
            matrix = analysis.correlation_matrix(self.df, None, method)
            print(matrix.round(4).to_string())
            self._offer_save(matrix.reset_index().rename(columns={"index": "字段"}), f"相关矩阵_{method}")

    # ------------------------------------------------------------------ 5. split & export
    def export_menu(self) -> None:
        self._feature_menu("数据拆分与导出", [
            ("按分类字段拆分并导出", self.split_export_op),
        ])

    def split_export_op(self) -> None:
        self._require_data()
        field = self._select_column("请选择拆分依据字段（分类字段，编号或名称）: ")
        unique_count = int(self.df[field].nunique(dropna=True))
        if unique_count > 200 and not self._ask_yes_no(
                f"该字段有 {unique_count} 个取值，将生成同样数量的文件，是否继续？(y/n): ", default=False):
            print("已取消导出。")
            return
        stem = _safe_stem(self.workbook.file_name.rsplit(".", 1)[0]) if self.workbook else "split"
        out_dir = self._ask("请输入输出目录（默认 ./output）: ") or os.path.join("output")
        base_name = self._ask(f"请输入文件名前缀（默认 {stem}）: ") or stem
        apply_rules = False
        if not self.config.is_empty():
            print("当前已配置的格式化规则：")
            print(self.config.describe())
            apply_rules = self._ask_yes_no("是否应用已配置的格式化规则导出？(y/n，默认 n): ", default=False)
        records = exporter.export_split(self.df, field, out_dir, base_name, apply_rules,
                                        self.config if apply_rules else None)
        for record in records:
            renamed = "" if record["sheetName"] == str(record["originalValue"]) else \
                f"（原值 {record['originalValue']} 不合法，已调整）"
            print(f"已导出：{os.path.abspath(record['filePath'])}  工作表：{record['sheetName']}"
                  f"  格式化：{'是' if record['formattingApplied'] else '否'} {renamed}")
        print(f"共导出 {len(records)} 个文件。")

    # ------------------------------------------------------------------ 6. history
    def history_menu(self) -> None:
        self._feature_menu("操作历史记录", [
            ("查看操作历史", self.view_history_op),
            ("保存当前数据到文件", self.save_current_op),
            ("加载并显示历史结果文件", self.load_result_op),
            ("保存操作历史到JSON", self.save_history_op),
            ("加载历史记录JSON并显示", self.load_history_op),
        ])

    def view_history_op(self) -> None:
        print(f"本次会话开始时间：{self.history.started_at:%Y-%m-%d %H:%M:%S}")
        print(HistoryManager.format_table(self.history.records()))

    def save_current_op(self) -> None:
        self._require_data()
        self._export_frame(self.df, "当前数据")

    def load_result_op(self) -> None:
        path = self._ask("请输入历史结果文件路径(.xlsx/.csv/.json): ").strip('"').strip("'")
        result = HistoryManager.load_result(path)
        print(self._format_obj(result))

    def save_history_op(self) -> None:
        path = self._ask("请输入保存路径（默认 ./output/history.json）: ") or os.path.join("output", "history.json")
        written = self.history.save_history(path)
        print(f"操作历史已保存到: {os.path.abspath(written)}")

    def load_history_op(self) -> None:
        path = self._ask("请输入历史记录JSON文件路径: ").strip('"').strip("'")
        records = HistoryManager.load_history(path)
        print(HistoryManager.format_table(records))
