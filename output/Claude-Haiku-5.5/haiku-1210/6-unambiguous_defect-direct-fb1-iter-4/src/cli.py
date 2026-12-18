"""命令行交互界面：菜单系统与各功能的调度。"""
import os

import pandas as pd

from . import analysis as an
from . import data_processor as dp
from . import exporter as ex
from .history import HistoryManager
from .io_utils import (list_sheets, metadata_table, preview_data, read_sheet)
from .validators import (NavigationRequest, ask_column, ask_columns, ask_float,
                         ask_int, ask_path, ask_text, ask_yes_no)

MAIN_ITEMS = [
    "数据导入",
    "数据格式操作",
    "数据内容清洗",
    "统计分析",
    "数据拆分与导出",
    "历史记录查看",
]
DEFAULT_PREVIEW_ROWS = 10
CONNECTOR_ALIASES = {
    "空格": " ", "space": " ", "tab": "\t", "制表符": "\t",
    "换行": "\n", "newline": "\n", "\\n": "\n", "\\t": "\t",
}


class App:
    """交互式应用主体，维护会话状态（数据集、格式化规则、历史记录）。"""

    def __init__(self):
        self.history = HistoryManager()
        self.file_path = None
        self.sheet_names = []
        self.datasets = {}
        self.active = None
        self.format_rules = {"enum": {}, "numeric": {}, "date": {}, "string": {}}
        self.menus = {
            1: self.menu_import,
            2: self.menu_format,
            3: self.menu_clean,
            4: self.menu_stats,
            5: self.menu_export,
            6: self.menu_history,
        }

    # ------------------------------------------------------------ 基础设施

    @property
    def df(self):
        return self.datasets.get(self.active) if self.active else None

    def require_data(self):
        if self.df is None:
            print("尚未导入数据，请先执行【数据导入】。")
            return False
        return True

    def _run(self, action):
        """执行功能操作，异常仅提示错误，不退出当前子菜单。"""
        try:
            action()
        except (NavigationRequest, KeyboardInterrupt, EOFError):
            raise
        except Exception as exc:
            print(f"操作失败：{exc}")

    def _select(self, title, options):
        print(f"\n----- {title} -----")
        for i, opt in enumerate(options, 1):
            print(f"  {i}. {opt}")
        print("  0. 返回主菜单")
        return ask_int("请选择操作编号", min_value=0, max_value=len(options))

    def _submenu(self, title, options, actions):
        while True:
            choice = self._select(title, options)
            if choice == 0:
                return
            self._run(actions[choice - 1])

    def _prompt_main(self):
        print("\n===== 主菜单 =====")
        for i, item in enumerate(MAIN_ITEMS, 1):
            print(f"  {i}. {item}")
        print("  0. 退出程序")
        while True:
            try:
                return ask_int("请选择功能编号", min_value=0, max_value=len(MAIN_ITEMS))
            except NavigationRequest as nav:
                if isinstance(nav.target, int):
                    return nav.target

    def _commit(self, result, operation, summary, rule=None):
        """预览结果，并询问是否替换当前数据、是否加入导出格式规则，同时记录历史。"""
        print(f"\n结果预览（前{DEFAULT_PREVIEW_ROWS}行，共 {len(result)} 行 × {result.shape[1]} 列）：")
        print(preview_data(result, DEFAULT_PREVIEW_ROWS).to_string())
        if ask_yes_no("是否将该结果替换为当前工作数据？", default=True):
            self.datasets[self.active] = result
            print("当前工作数据已更新。")
        if rule is not None and ask_yes_no("是否将此操作加入导出格式规则？", default=False):
            kind, key, value = rule
            self.format_rules[kind][key] = value
            print("已加入导出格式规则。")
        self.history.record(operation, summary, result)

    def _rules_for_export(self):
        if not any(self.format_rules.values()):
            return None
        if ask_yes_no("是否应用已配置的导出格式化规则？", default=True):
            return self.format_rules
        return None

    # ------------------------------------------------------------ 主循环

    def run(self):
        pd.set_option("display.max_columns", None)
        pd.set_option("display.width", 200)
        print("=== 命令行数据预处理与分析工具 ===")
        print("提示：输入 b 返回主菜单；输入 #1~#6 可在任意子菜单中直接切换功能。")
        pending = None
        while True:
            try:
                if pending is None:
                    key = self._prompt_main()
                    if key == 0:
                        print("程序已退出，再见！")
                        break
                else:
                    key, pending = pending, None
                self.menus[key]()
            except NavigationRequest as nav:
                if isinstance(nav.target, int):
                    pending = nav.target
            except (KeyboardInterrupt, EOFError):
                print("\n程序已退出。")
                break
            except Exception as exc:
                print(f"操作失败：{exc}")

    # ------------------------------------------------------------ 数据导入

    def menu_import(self):
        self._submenu(
            "数据导入",
            ["导入Excel文件（选择单个工作表）", "批量导入全部工作表", "查看当前数据元信息",
             "数据预览", "切换当前工作表"],
            [self.import_single, self.import_all, self.show_metadata, self.preview, self.switch_sheet],
        )

    def import_single(self):
        path = ask_path("请输入Excel文件路径", extensions=(".xlsx", ".xls"))
        sheets = list_sheets(path)
        print("工作簿中的工作表：")
        for i, name in enumerate(sheets, 1):
            print(f"  {i}. {name}")
        idx = ask_int("请选择要导入的工作表编号", min_value=1, max_value=len(sheets))
        name = sheets[idx - 1]
        df = read_sheet(path, name)
        self.file_path = path
        self.sheet_names = sheets
        self.datasets = {name: df}
        self.active = name
        print(f"已导入工作表“{name}”：{df.shape[0]} 行 × {df.shape[1]} 列")
        self.history.record("数据导入", f"导入 {path} 的工作表 {name}")

    def import_all(self):
        path = ask_path("请输入Excel文件路径", extensions=(".xlsx", ".xls"))
        sheets = list_sheets(path)
        self.file_path = path
        self.sheet_names = sheets
        self.datasets = {}
        for name in sheets:
            self.datasets[name] = read_sheet(path, name)
            print(f"工作表“{name}”：{self.datasets[name].shape[0]} 行 × {self.datasets[name].shape[1]} 列")
        self.active = sheets[0]
        print(f"已批量导入 {len(sheets)} 个工作表，当前工作表为“{self.active}”。")
        self.history.record("批量导入", f"导入 {path} 的全部 {len(sheets)} 个工作表")

    def show_metadata(self):
        if not self.require_data():
            return
        print(f"当前工作表：{self.active}")
        print(metadata_table(self.df).to_string(index=False))

    def preview(self):
        if not self.require_data():
            return
        n = ask_int("请输入预览行数", default=DEFAULT_PREVIEW_ROWS, min_value=1, max_value=1000)
        print(preview_data(self.df, n).to_string())

    def switch_sheet(self):
        if not self.sheet_names:
            print("尚未导入任何文件。")
            return
        print("可选工作表：")
        for i, name in enumerate(self.sheet_names, 1):
            print(f"  {i}. {name}")
        idx = ask_int("请选择工作表编号", min_value=1, max_value=len(self.sheet_names))
        name = self.sheet_names[idx - 1]
        if name not in self.datasets:
            self.datasets[name] = read_sheet(self.file_path, name)
        self.active = name
        print(f"已切换到工作表“{name}”。")

    # ------------------------------------------------------------ 数据格式操作

    def menu_format(self):
        self._submenu(
            "数据格式操作",
            ["枚举值替换", "数值格式化", "日期标准化", "字符串处理",
             "行转列（聚合合并）", "列转行（分隔拆分）", "查看导出格式规则", "清空导出格式规则"],
            [self.fmt_enum, self.fmt_numeric, self.fmt_date, self.fmt_string,
             self.fmt_row_to_column, self.fmt_column_to_row, self.show_rules, self.clear_rules],
        )

    def fmt_enum(self):
        if not self.require_data():
            return
        col = ask_column(self.df, "请选择需要替换的字段")
        path = ask_path("请输入映射表路径（.json/.csv/.xlsx；csv/xlsx 第1列为原值，第2列为新值）",
                        extensions=(".json", ".csv", ".xlsx"))
        mapping = dp.load_mapping(path)
        result = dp.format_enum(self.df, col, mapping)
        self._commit(result, "枚举值替换", f"字段 {col}，映射 {len(mapping)} 条",
                     rule=("enum", col, mapping))

    def fmt_numeric(self):
        if not self.require_data():
            return
        col = ask_column(self.df, "请选择数值字段", numeric=True)
        decimals = ask_int("请输入小数位数", default=2, min_value=0, max_value=10)
        print("格式模式：1. 小数  2. 百分比  3. 科学计数法")
        mode_idx = ask_int("请选择格式模式", default=1, min_value=1, max_value=3)
        mode = ["decimal", "percent", "scientific"][mode_idx - 1]
        result = dp.format_numeric(self.df, col, decimals, mode)
        self._commit(result, "数值格式化", f"字段 {col}，{mode}，{decimals} 位小数",
                     rule=("numeric", col, {"decimals": decimals, "mode": mode}))

    def fmt_date(self):
        if not self.require_data():
            return
        col = ask_column(self.df, "请选择日期字段")
        print("日期格式：1. ISO 8601（YYYY-MM-DD）  2. 自定义格式（如 %d/%m/%Y）")
        choice = ask_int("请选择日期格式", default=1, min_value=1, max_value=2)
        fmt = "iso" if choice == 1 else ask_text("请输入自定义 strftime 格式（如 %Y年%m月%d日）")
        result = dp.format_date(self.df, col, fmt)
        self._commit(result, "日期标准化", f"字段 {col}，格式 {fmt}", rule=("date", col, fmt))

    def fmt_string(self):
        if not self.require_data():
            return
        col = ask_column(self.df, "请选择字符串字段")
        labels = ["转大写", "转小写", "首字母大写", "去除首尾空格并合并内部空格",
                  "去除所有空格", "过滤特殊字符"]
        modes = list(dp.STRING_MODES)
        print("字符串处理模式：")
        for i, label in enumerate(labels, 1):
            print(f"  {i}. {label}")
        idx = ask_int("请选择处理模式", min_value=1, max_value=len(labels))
        mode = modes[idx - 1]
        result = dp.process_string(self.df, col, mode)
        self._commit(result, "字符串处理", f"字段 {col}，{labels[idx - 1]}", rule=("string", col, mode))

    def _parse_connector(self, raw):
        return CONNECTOR_ALIASES.get(raw.lower(), raw)

    def fmt_row_to_column(self):
        if not self.require_data():
            return
        key = ask_column(self.df, "请选择聚合键字段")
        value = ask_column(self.df, "请选择需要合并的值字段")
        connector = self._parse_connector(ask_text("请输入中间连接符（输入“空格”“换行”等可用别名）", default=","))
        prefix = ask_text("请输入前缀文本（可留空）", allow_empty=True)
        suffix = ask_text("请输入后缀文本（可留空）", allow_empty=True)
        result = dp.row_to_column(self.df, key, value, connector, prefix, suffix)
        self._commit(result, "行转列", f"聚合键 {key}，值字段 {value}")

    def fmt_column_to_row(self):
        if not self.require_data():
            return
        col = ask_column(self.df, "请选择需要拆分的字段")
        print("分隔符：1. 自动识别  2. 逗号  3. 分号  4. 空格  5. Tab")
        d = ask_int("请选择分隔符", default=1, min_value=1, max_value=5)
        if d == 1:
            delimiter = dp.detect_delimiter(self.df[col])
            if delimiter is None:
                raise ValueError("无法自动识别分隔符，请手动指定。")
            print(f"自动识别的分隔符：{dp.DELIMITER_NAMES.get(delimiter, delimiter)}")
        else:
            delimiter = {2: ",", 3: ";", 4: " ", 5: "\t"}[d]
        print("文本标记：1. 不标记  2. 全部加双引号  3. 仅非数值加双引号  4. 按需加双引号")
        q = ask_int("请选择文本标记模式", default=1, min_value=1, max_value=4)
        quote_mode = dp.QUOTE_MODES[q - 1]
        prefix = ask_text("请输入前缀文本（可留空）", allow_empty=True)
        suffix = ask_text("请输入后缀文本（可留空）", allow_empty=True)
        result = dp.column_to_row(self.df, col, delimiter, quote_mode, prefix, suffix)
        self._commit(result, "列转行", f"字段 {col}，分隔符 {dp.DELIMITER_NAMES.get(delimiter, delimiter)}，标记 {quote_mode}")

    def show_rules(self):
        if not any(self.format_rules.values()):
            print("当前没有导出格式规则。")
            return
        names = {"enum": "枚举替换", "numeric": "数值格式", "date": "日期格式", "string": "字符串处理"}
        for kind, rules in self.format_rules.items():
            for col, value in rules.items():
                print(f"[{names[kind]}] {col}: {value}")

    def clear_rules(self):
        self.format_rules = {"enum": {}, "numeric": {}, "date": {}, "string": {}}
        print("导出格式规则已清空。")

    # ------------------------------------------------------------ 数据清洗

    def menu_clean(self):
        self._submenu(
            "数据内容清洗",
            ["缺失值统计（按字段/按记录）", "删除缺失值", "填充缺失值", "IQR异常值检测",
             "Z-score标准化与异常检测", "异常值处理（标记/截尾/删除/置空）"],
            [self.clean_missing_stats, self.clean_drop_missing, self.clean_fill_missing,
             self.clean_iqr, self.clean_zscore, self.clean_outlier_handle],
        )

    def clean_missing_stats(self):
        if not self.require_data():
            return
        by_field, by_record = dp.missing_statistics(self.df)
        print("按字段统计：")
        print(by_field.to_string())
        print("\n按记录统计（缺失字段数 -> 记录数）：")
        print(by_record.to_string())

    def clean_drop_missing(self):
        if not self.require_data():
            return
        print("1. 删除存在任一缺失值的记录  2. 仅考虑指定字段的缺失值")
        scope = ask_int("请选择删除范围", default=1, min_value=1, max_value=2)
        cols = None if scope == 1 else ask_columns(self.df, "请选择字段")
        result = dp.drop_missing(self.df, cols)
        removed = len(self.df) - len(result)
        self._commit(result, "删除缺失值", f"删除 {removed} 条记录")

    def clean_fill_missing(self):
        if not self.require_data():
            return
        col = ask_column(self.df, "请选择需要填充的字段")
        methods = [("均值", "mean"), ("中位数", "median"), ("众数", "mode"), ("0", "zero"),
                   ("前向填充", "ffill"), ("后向填充", "bfill"), ("自定义常量", "constant")]
        print("填充方法：")
        for i, (label, _) in enumerate(methods, 1):
            print(f"  {i}. {label}")
        idx = ask_int("请选择填充方法", min_value=1, max_value=len(methods))
        method = methods[idx - 1][1]
        if method == "constant":
            method = f"constant:{ask_text('请输入填充常量')}"
        before = int(self.df[col].isna().sum())
        result = dp.handle_missing_values_fill(self.df, col, method)
        filled = before - int(result[col].isna().sum())
        self._commit(result, "缺失值填充", f"字段 {col}，方法 {method}，填充 {filled} 个")

    def clean_iqr(self):
        if not self.require_data():
            return
        col = ask_column(self.df, "请选择数值字段", numeric=True)
        outliers = an.detect_outliers_iqr(self.df, col)
        lower, upper = an.iqr_bounds(self.df[col])
        total = len(self.df)
        ratio = len(outliers) / total if total else 0.0
        print(f"IQR 下界：{lower:.4f}，上界：{upper:.4f}")
        print(f"检测到异常值 {len(outliers)} 条（占比 {ratio:.2%}）")
        if len(outliers):
            print(outliers.head(50).to_string())
        self.history.record("IQR异常值检测", f"字段 {col}，异常值 {len(outliers)} 条", outliers)

    def clean_zscore(self):
        if not self.require_data():
            return
        col = ask_column(self.df, "请选择数值字段", numeric=True)
        threshold = ask_float("请输入Z-score阈值", default=3.0, min_value=0.1)
        result = an.zscore_normalize(self.df, col, threshold)
        flag = f"{col}_zscore_outlier"
        print(f"异常值标记数量：{int(result[flag].sum())}")
        self._commit(result, "Z-score标准化", f"字段 {col}，阈值 {threshold}")

    def clean_outlier_handle(self):
        if not self.require_data():
            return
        col = ask_column(self.df, "请选择数值字段", numeric=True)
        m = ask_int("检测方法：1. IQR  2. Z-score", default=1, min_value=1, max_value=2)
        method = "iqr" if m == 1 else "zscore"
        threshold = 3.0
        if method == "zscore":
            threshold = ask_float("请输入Z-score阈值", default=3.0, min_value=0.1)
        print("处理方式：1. 标记（新增标记列）  2. 截尾（替换为边界值）  3. 删除异常记录  4. 置为空值")
        a = ask_int("请选择处理方式", default=1, min_value=1, max_value=4)
        action = ["mark", "clip", "remove", "nan"][a - 1]
        result = an.handle_outliers(self.df, col, method, action, threshold)
        self._commit(result, "异常值处理", f"字段 {col}，方法 {method}，处理 {action}")

    # ------------------------------------------------------------ 统计分析

    def menu_stats(self):
        self._submenu(
            "统计分析",
            ["描述性统计", "数据分布分析（频数分布表）", "字段相关系数"],
            [self.stats_descriptive, self.stats_distribution, self.stats_correlation],
        )

    def stats_descriptive(self):
        if not self.require_data():
            return
        col = ask_column(self.df, "请选择字段")
        stats = an.get_descriptive_stats(self.df, col)
        print(f"\n字段“{col}”的描述性统计：")
        if "mean" in stats:
            print(f"  均值：{stats['mean']:.4f}")
            print(f"  中位数：{stats['median']:.4f}")
            print(f"  标准差（样本）：{stats['std']:.4f}")
            print(f"  极差：{stats['range']:.4f}")
            print(f"  25%分位数：{stats['quartiles']['25%']:.4f}")
            print(f"  75%分位数：{stats['quartiles']['75%']:.4f}")
        else:
            table = pd.DataFrame({"频数": stats["counts"], "频率": stats["frequencies"]})
            print(table.to_string())
            print(f"  众数：{', '.join(stats['mode'])}")
            print(f"  唯一值数量：{stats['unique_count']}")
        self.history.record("描述性统计", f"字段 {col}")

    def stats_distribution(self):
        if not self.require_data():
            return
        col = ask_column(self.df, "请选择数值字段", numeric=True)
        bins = ask_int("请输入分箱数量", default=10, min_value=1, max_value=1000)
        print("分箱方式：1. 等宽分箱  2. 等频分箱")
        m = ask_int("请选择分箱方式", default=1, min_value=1, max_value=2)
        method = "width" if m == 1 else "frequency"
        table = an.frequency_distribution(self.df, col, bins, method)
        print(table.to_string(index=False))
        self.history.record("频数分布", f"字段 {col}，{method}，{bins} 箱", table)

    def stats_correlation(self):
        if not self.require_data():
            return
        print("1. 使用全部数值字段  2. 手动选择字段")
        scope = ask_int("请选择字段范围", default=1, min_value=1, max_value=2)
        cols = None if scope == 1 else ask_columns(self.df, "请选择数值字段", numeric=True)
        print("相关系数方法：1. Pearson  2. Spearman")
        m = ask_int("请选择方法", default=1, min_value=1, max_value=2)
        method = "pearson" if m == 1 else "spearman"
        corr = an.correlation(self.df, cols, method)
        print(corr.round(4).to_string())
        self.history.record("相关系数", f"方法 {method}", corr.rename_axis("字段").reset_index())

    # ------------------------------------------------------------ 拆分与导出

    def menu_export(self):
        self._submenu(
            "数据拆分与导出",
            ["按分类字段拆分并导出为单个工作簿（每个值一个工作表）",
             "按分类字段拆分并导出为独立Excel文件",
             "按分类字段拆分并批量导出CSV",
             "查看导出格式规则", "清空导出格式规则"],
            [lambda: self.export_split(1), lambda: self.export_split(2), lambda: self.export_split(3),
             self.show_rules, self.clear_rules],
        )

    def export_split(self, mode):
        if not self.require_data():
            return
        col = ask_column(self.df, "请选择用于拆分的分类字段")
        groups = ex.split_by_column(self.df, col)
        print(f"按字段“{col}”共拆分为 {len(groups)} 组：{', '.join(list(groups)[:20])}")
        rules = self._rules_for_export()
        out_dir = ask_text("请输入输出目录", default="output")
        if mode == 1:
            fname = ask_text("请输入工作簿文件名", default="split_result.xlsx")
            if not fname.lower().endswith(".xlsx"):
                fname += ".xlsx"
            path = ex.export_split_workbook(groups, os.path.join(out_dir, fname), rules)
            print(f"已导出工作簿：{os.path.abspath(path)}")
        elif mode == 2:
            paths = ex.export_split_files(groups, out_dir, rules)
            print(f"已导出 {len(paths)} 个Excel文件至：{os.path.abspath(out_dir)}")
        else:
            sep_idx = ask_int("CSV分隔符：1. 逗号  2. 分号  3. Tab", default=1, min_value=1, max_value=3)
            sep = {1: ",", 2: ";", 3: "\t"}[sep_idx]
            paths = ex.export_csv_batch(groups, out_dir, sep=sep, format_rules=rules)
            print(f"已批量导出 {len(paths)} 个CSV文件至：{os.path.abspath(out_dir)}")
        self.history.record("数据拆分导出", f"字段 {col}，{len(groups)} 组，模式 {mode}")

    # ------------------------------------------------------------ 历史记录

    def menu_history(self):
        self._submenu(
            "历史记录查看",
            ["查看历史记录列表", "查看某条历史结果", "加载历史结果为当前数据", "保存历史结果到文件"],
            [self.history_list, self.history_view, self.history_load, self.history_save],
        )

    def _ask_entry_id(self):
        entries = self.history.list_entries()
        if not entries:
            raise ValueError("暂无历史记录。")
        ids = [e["id"] for e in entries]
        return ask_int("请输入历史记录编号", min_value=min(ids), max_value=max(ids))

    def history_list(self):
        entries = self.history.list_entries()
        if not entries:
            print("暂无历史记录。")
            return
        table = pd.DataFrame([{
            "编号": e["id"], "时间": e["time"], "操作": e["operation"],
            "摘要": e["summary"], "含结果数据": "是" if e.get("result_file") else "否",
        } for e in entries])
        print(table.to_string(index=False))

    def history_view(self):
        entry_id = self._ask_entry_id()
        df = self.history.load_result(entry_id)
        print(f"历史记录 {entry_id} 的结果（共 {len(df)} 行）：")
        print(preview_data(df, DEFAULT_PREVIEW_ROWS).to_string())

    def history_load(self):
        entry_id = self._ask_entry_id()
        df = self.history.load_result(entry_id)
        name = f"历史结果#{entry_id}"
        self.datasets[name] = df
        self.active = name
        print(f"已将历史结果加载为当前数据“{name}”（{len(df)} 行 × {df.shape[1]} 列）。")

    def history_save(self):
        entry_id = self._ask_entry_id()
        df = self.history.load_result(entry_id)
        path = ask_path("请输入保存路径（.xlsx 或 .csv）", must_exist=False, extensions=(".xlsx", ".csv"))
        ex.export_dataframe(df, path)
        print(f"历史结果已保存至：{os.path.abspath(path)}")
