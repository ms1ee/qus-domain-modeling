"""交互式命令行应用：主菜单与各功能子菜单。"""
import os

import pandas as pd

from . import analysis as an
from . import data_loader as dl
from . import data_processor as dp
from . import exporter as ex
from .state_manager import HistoryManager
from .utils import (
    NavigationRequest,
    ask_choice,
    ask_column,
    ask_int,
    ask_multi_select,
    ask_option,
    ask_text,
    ask_yes_no,
    print_dict,
    print_error,
    print_info,
    print_table,
)

MAIN_MENU = [
    "数据导入",
    "数据格式操作",
    "数据内容清洗",
    "统计分析",
    "数据拆分与导出",
    "历史记录管理",
]


class App:
    """应用状态与菜单控制器。"""

    def __init__(self):
        self.sheets = {}
        self.source_path = None
        self.current_sheet = None
        self.df = None
        self.format_config = dp.new_format_config()
        self.history = HistoryManager()
        self._handlers = [
            self.menu_import,
            self.menu_format,
            self.menu_clean,
            self.menu_stats,
            self.menu_export,
            self.menu_history,
        ]

    # ------------------------------------------------------------------ 主循环
    def run(self):
        print("=== 命令行数据预处理与分析工具 ===")
        print("提示：在任意功能菜单中输入 #n 可直接切换到主功能 n，输入 m 返回主菜单，q 退出程序。")
        pending = None
        while True:
            try:
                if pending is None:
                    index = ask_choice(MAIN_MENU, "主菜单", allow_back=False)
                else:
                    index = pending
                    pending = None
                self._handlers[index]()
            except NavigationRequest as nav:
                if nav.target == "quit":
                    print("程序已退出。")
                    return
                pending = None if nav.target == "main" else nav.target

    def _submenu(self, title, actions):
        """actions: [(标签, 处理函数), ...]；处理函数中的错误会以中文提示，不会中断程序。"""
        labels = [label for label, _ in actions]
        while True:
            index = ask_choice(labels, title, allow_back=True)
            if index == -1:
                return
            try:
                actions[index][1]()
            except NavigationRequest:
                raise
            except Exception as exc:  # 统一捕获业务错误并转换为中文提示
                print_error(str(exc))

    # ------------------------------------------------------------ 公共辅助
    def _require_data(self):
        if self.df is None:
            raise ValueError("请先在【数据导入】中加载 Excel 数据。")
        return self.df

    def _record(self, operation, summary, result=None):
        rec = self.history.add(operation, summary, result)
        print_info(f"已记录到历史（编号 {rec.record_id}）。")

    def _apply_result(self, operation, new_df, summary):
        self.df = new_df
        print_info(summary)
        print_table(new_df, max_rows=20)
        self._record(operation, summary, new_df)

    @staticmethod
    def _columns_by_type(df, type_name):
        return [c for c in df.columns if dl.infer_column_type(df[c]) == type_name]

    # ------------------------------------------------------------ 1. 数据导入
    def menu_import(self):
        self._submenu("数据导入", [
            ("加载 Excel 文件（选择工作表）", self.action_load_excel),
            ("切换当前工作表", self.action_switch_sheet),
            ("数据预览", self.action_preview),
            ("字段元数据与类型解析", self.action_metadata),
            ("恢复当前工作表原始数据", self.action_reset),
        ])

    def action_load_excel(self):
        path = ask_text("请输入 Excel 文件路径（.xlsx/.xls）").strip('"').strip("'")
        names = dl.list_sheet_names(path)
        print_info(f"文件共包含 {len(names)} 个工作表：")
        for i, name in enumerate(names, 1):
            print(f"  {i}. {name}")
        mode = ask_option("请选择导入方式", [("single", "选择单个工作表"),
                                             ("multi", "批量导入多个工作表")])
        if mode == "single":
            index = ask_int("请输入工作表编号", 1, len(names))
            selected = [names[index - 1]]
        else:
            selected = ask_multi_select(names, "请选择要导入的工作表")
        sheets = dl.load_sheets(path, selected)
        self.sheets = sheets
        self.source_path = path
        self.current_sheet = selected[0]
        self.df = sheets[selected[0]].copy()
        self.format_config = dp.new_format_config()
        summary = (f"从“{os.path.basename(path)}”导入 {len(selected)} 个工作表："
                   f"{'、'.join(selected)}；当前工作表：{selected[0]}"
                   f"（{len(self.df)} 行 × {len(self.df.columns)} 列）")
        print_info("导入成功。" + summary)
        self._record("数据导入", summary)

    def action_switch_sheet(self):
        if not self.sheets:
            raise ValueError("尚未导入任何工作表。")
        name = ask_column(list(self.sheets.keys()), "请选择要切换的工作表")
        self.current_sheet = name
        self.df = self.sheets[name].copy()
        summary = f"切换到工作表“{name}”（{len(self.df)} 行 × {len(self.df.columns)} 列）"
        print_info(summary)
        self._record("切换工作表", summary)

    def action_preview(self):
        df = self._require_data()
        n = ask_int("请输入预览行数", 1, 10000, default=10)
        print_table(dl.preview_data(df, n), max_rows=n)
        print_info(f"当前数据共 {len(df)} 行，{len(df.columns)} 列。")

    def action_metadata(self):
        df = self._require_data()
        meta = dl.build_metadata(df)
        print_table(meta, max_rows=len(meta))
        print_info(f"当前数据共 {len(df)} 行，{len(df.columns)} 列。")
        self._record("字段元数据解析", f"解析 {len(df.columns)} 个字段", meta)

    def action_reset(self):
        if not self.sheets:
            raise ValueError("尚未导入任何工作表。")
        self.df = self.sheets[self.current_sheet].copy()
        summary = f"恢复工作表“{self.current_sheet}”原始数据"
        print_info(summary)
        self._record("恢复原始数据", summary)

    # ------------------------------------------------------------ 2. 数据格式操作
    def menu_format(self):
        self._submenu("数据格式操作", [
            ("行转列（按键聚合合并值）", self.action_row_to_column),
            ("列转行（宽转长 / 逐行合并）", self.action_column_to_row),
            ("枚举值替换（映射表）", self.action_enum_rule),
            ("数值格式化规则", self.action_numeric_rule),
            ("日期标准化规则", self.action_date_rule),
            ("字符串处理规则", self.action_string_rule),
            ("查看 / 应用 / 清空格式化规则", self.action_manage_rules),
        ])

    def action_row_to_column(self):
        df = self._require_data()
        key = ask_column(df.columns, "请选择聚合键字段")
        value = ask_column([c for c in df.columns if c != key], "请选择需要合并的值字段")
        delimiter = ask_text("请输入分隔符", default=",")
        connector = ask_text("请输入中间连接符（可留空）", allow_empty=True)
        prefix = ask_text("请输入前缀文本（可留空）", allow_empty=True)
        suffix = ask_text("请输入后缀文本（可留空）", allow_empty=True)
        result = dp.row_to_column(df, key, value, delimiter, connector, prefix, suffix)
        self._apply_result("行转列",
                           result,
                           f"按“{key}”聚合“{value}”，生成 {len(result)} 行结果")

    def action_column_to_row(self):
        df = self._require_data()
        mode = ask_option("请选择列转行模式", [
            ("melt", "宽表转长表（所选字段转为行）"),
            ("row", "逐行模式（每行合并为一段文本）"),
        ])
        cols = ask_multi_select(df.columns, "请选择需要转换的字段")
        ids = ask_multi_select([c for c in df.columns if c not in cols],
                               "请选择保留的标识字段（可直接回车跳过）", min_count=0)
        if mode == "melt":
            result = dp.column_to_row(df, cols, mode="melt", id_columns=ids)
        else:
            delimiter = ask_text("请输入分隔符", default=",")
            connector = ask_text("请输入字段名与值之间的连接符", default="=")
            prefix = ask_text("请输入前缀文本（可留空）", allow_empty=True)
            suffix = ask_text("请输入后缀文本（可留空）", allow_empty=True)
            quote = ask_option("请选择文本标记方式", list(dp.QUOTE_MODES.items()))
            result = dp.column_to_row(df, cols, mode="row", id_columns=ids,
                                      delimiter=delimiter, connector=connector,
                                      prefix=prefix, suffix=suffix, quote=quote)
        self._apply_result("列转行", result,
                           f"列转行（{'宽转长' if mode == 'melt' else '逐行合并'}），结果 {len(result)} 行")

    def _preview_rule(self, key, rule):
        df = self._require_data()
        config = dp.new_format_config()
        config[key].append(rule)
        print_info("规则预览（前 10 行）：")
        print_table(dp.apply_format_config(df.head(10), config), max_rows=10)
        self.format_config[key].append(rule)
        print_info("规则已保存，导出时可选择应用；如需立即作用于当前数据，请使用“应用规则到当前数据”。")

    def action_enum_rule(self):
        df = self._require_data()
        col = ask_column(df.columns, "请选择需要替换枚举值的字段")
        path = ask_text("请输入映射表路径（第一列原值，第二列新值）").strip('"').strip("'")
        mapping = dp.load_mapping_file(path)
        print_info(f"已读取映射表，共 {len(mapping)} 条记录。")
        self._preview_rule("enum", {"column": col, "mapping": mapping})
        self._record("枚举替换规则", f"字段“{col}”，映射 {len(mapping)} 条")

    def action_numeric_rule(self):
        df = self._require_data()
        numeric_cols = self._columns_by_type(df, dl.NUMERIC_TYPE)
        cols = ask_multi_select(numeric_cols, "请选择需要格式化的数值字段")
        mode = ask_option("请选择数值格式化方式", list(dp.NUMERIC_FORMAT_MODES.items()))
        decimals = ask_int("请输入小数位数", 0, 10, default=2)
        rule = {"columns": cols, "decimals": decimals, "mode": mode}
        self._preview_rule("numeric", rule)
        self._record("数值格式化规则", f"字段 {cols}，{dp.NUMERIC_FORMAT_MODES[mode]}，小数位 {decimals}")

    def action_date_rule(self):
        df = self._require_data()
        col = ask_column(df.columns, "请选择日期字段")
        fmt = ask_option("请选择目标日期格式", list(dp.DATE_FORMATS.items()))
        rule = {"column": col, "fmt": fmt}
        self._preview_rule("date", rule)
        self._record("日期标准化规则", f"字段“{col}”，格式 {dp.DATE_FORMATS[fmt]}")

    def action_string_rule(self):
        df = self._require_data()
        col = ask_column(df.columns, "请选择需要处理的字符串字段")
        mode = ask_option("请选择字符串处理方式", list(dp.STRING_MODES.items()))
        rule = {"column": col, "mode": mode}
        self._preview_rule("string", rule)
        self._record("字符串处理规则", f"字段“{col}”，{dp.STRING_MODES[mode]}")

    def action_manage_rules(self):
        lines = dp.describe_format_config(self.format_config)
        if not lines:
            print_info("当前没有已配置的格式化规则。")
            return
        print_info("当前格式化规则：")
        for line in lines:
            print(f"  - {line}")
        choice = ask_option("请选择操作", [
            ("apply", "应用全部规则到当前数据（应用后清空规则）"),
            ("clear", "清空全部规则"),
            ("keep", "保持不变"),
        ])
        if choice == "apply":
            df = self._require_data()
            new_df = dp.apply_format_config(df, self.format_config)
            self.format_config = dp.new_format_config()
            self._apply_result("应用格式化规则", new_df, f"已将 {len(lines)} 条规则应用到当前数据")
        elif choice == "clear":
            self.format_config = dp.new_format_config()
            print_info("已清空全部格式化规则。")
            self._record("清空格式化规则", "清空全部规则")

    # ------------------------------------------------------------ 3. 数据内容清洗
    def menu_clean(self):
        self._submenu("数据内容清洗", [
            ("缺失值统计（字段维度 / 记录维度）", self.action_missing_stats),
            ("缺失值填充或删除", self.action_fill_missing),
            ("删除含缺失值的记录", self.action_delete_missing_rows),
            ("IQR 异常值检测", self.action_detect_outliers),
            ("异常值标记或替换", self.action_handle_outliers),
            ("Z-score 标准化", self.action_zscore),
        ])

    def action_missing_stats(self):
        df = self._require_data()
        field_df, record_df = dp.missing_statistics(df)
        print_info("字段维度缺失统计：")
        print_table(field_df, max_rows=len(field_df))
        print_info("记录维度缺失统计：")
        print_table(record_df, max_rows=len(record_df))
        self._record("缺失值统计", f"共 {len(df)} 条记录，{len(df.columns)} 个字段", field_df)

    def action_fill_missing(self):
        df = self._require_data()
        col = ask_column(df.columns, "请选择需要处理缺失值的字段")
        method = ask_option("请选择处理方式",
                            [(code, dp.FILL_METHOD_LABELS[code]) for code in dp.VALID_FILL_METHODS])
        before = int(df[col].isna().sum())
        result = dp.handle_missing_values_fill(df, col, method)
        after = int(result[col].isna().sum())
        summary = (f"字段“{col}”采用“{dp.FILL_METHOD_LABELS[method]}”，缺失数 {before} -> {after}，"
                   f"记录数 {len(df)} -> {len(result)}")
        self._apply_result("缺失值处理", result, summary)

    def action_delete_missing_rows(self):
        df = self._require_data()
        cols = ask_multi_select(df.columns, "请选择检查缺失值的字段")
        result = dp.delete_missing_rows(df, cols)
        summary = f"删除字段 {cols} 中含缺失值的记录，{len(df)} -> {len(result)} 行"
        self._apply_result("删除缺失记录", result, summary)

    def action_detect_outliers(self):
        df = self._require_data()
        col = ask_column(self._columns_by_type(df, dl.NUMERIC_TYPE) or df.columns,
                         "请选择需要检测异常值的数值字段")
        lower, upper = an.iqr_bounds(df, col)
        outliers = an.detect_outliers_iqr(df, col)
        print_info(f"IQR 边界：下界 {lower:.4f}，上界 {upper:.4f}；异常值 {len(outliers)} 条"
                   f"（占比 {len(outliers) / len(df) * 100 if len(df) else 0:.2f}%）")
        print_table(outliers, max_rows=50)
        self._record("IQR异常值检测", f"字段“{col}”，异常值 {len(outliers)} 条", outliers)

    def action_handle_outliers(self):
        df = self._require_data()
        col = ask_column(self._columns_by_type(df, dl.NUMERIC_TYPE) or df.columns,
                         "请选择需要处理异常值的数值字段")
        mode = ask_option("请选择处理方式", [("mark", "标记异常值（新增标记列）")] +
                          list(an.OUTLIER_REPLACE_MODES.items()))
        if mode == "mark":
            result = an.mark_outliers_iqr(df, col)
            flagged = int(result[f"{col}_异常标记"].sum())
            self._apply_result("异常值标记", result, f"字段“{col}”共标记 {flagged} 条异常值")
        else:
            outliers_before = len(an.detect_outliers_iqr(df, col))
            result = an.replace_outliers(df, col, mode)
            self._apply_result("异常值替换", result,
                               f"字段“{col}”采用“{an.OUTLIER_REPLACE_MODES[mode]}”，"
                               f"处理异常值 {outliers_before} 条")

    def action_zscore(self):
        df = self._require_data()
        cols = ask_multi_select(self._columns_by_type(df, dl.NUMERIC_TYPE),
                                "请选择需要进行 Z-score 标准化的数值字段")
        result = an.zscore_normalize(df, cols)
        new_cols = [f"{c}_Z分数" for c in cols]
        self._apply_result("Z-score标准化", result, f"新增字段：{'、'.join(new_cols)}")

    # ------------------------------------------------------------ 4. 统计分析
    def menu_stats(self):
        self._submenu("统计分析", [
            ("描述性统计", self.action_descriptive),
            ("数值字段频数分布", self.action_distribution),
            ("字段相关系数", self.action_correlation),
        ])

    def action_descriptive(self):
        df = self._require_data()
        col = ask_column(df.columns, "请选择需要统计的字段")
        stats = an.get_descriptive_stats(df, col)
        print_info(f"字段“{col}”的描述性统计：")
        if "counts" in stats:
            table = pd.DataFrame({
                "取值": list(stats["counts"].keys()),
                "频数": list(stats["counts"].values()),
                "频率": [round(stats["frequencies"][k], 4) for k in stats["counts"]],
            })
            print_table(table, max_rows=50)
            print(f"  众数: {stats['mode']}")
            print(f"  唯一值数量: {stats['unique_count']}")
        else:
            print_dict(stats)
        self._record("描述性统计", f"字段“{col}”", stats)

    def action_distribution(self):
        df = self._require_data()
        col = ask_column(self._columns_by_type(df, dl.NUMERIC_TYPE) or df.columns,
                         "请选择数值字段")
        method = ask_option("请选择分箱方式", list(an.BINNING_METHODS.items()))
        bins = ask_int("请输入分箱数量", 1, 1000, default=10)
        result = an.frequency_distribution(df, col, bins=bins, method=method)
        print_table(result, max_rows=len(result))
        self._record("频数分布", f"字段“{col}”，{an.BINNING_METHODS[method]}，{bins} 箱", result)

    def action_correlation(self):
        df = self._require_data()
        cols = ask_multi_select(self._columns_by_type(df, dl.NUMERIC_TYPE),
                                "请选择至少 2 个数值字段", min_count=2)
        method = ask_option("请选择相关系数方法", list(an.CORRELATION_METHODS.items()))
        result = an.correlation_matrix(df, cols, method=method)
        corr_df = result.reset_index().rename(columns={"index": "字段"})
        print_table(corr_df, max_rows=len(corr_df))
        self._record("相关系数", f"{an.CORRELATION_METHODS[method]}，字段 {cols}", corr_df)

    # ------------------------------------------------------------ 5. 数据拆分与导出
    def menu_export(self):
        self._submenu("数据拆分与导出", [
            ("按字段取值拆分并导出为多个 Excel 文件", self.action_split_export),
            ("导出当前数据为单个 Excel 文件", self.action_export_current),
        ])

    def _ask_use_formatting(self):
        if not any(self.format_config.values()):
            return False
        return ask_yes_no("是否应用已配置的格式化规则？", default=True)

    def action_split_export(self):
        df = self._require_data()
        col = ask_column(df.columns, "请选择拆分依据字段")
        out_dir = ask_text("请输入输出目录", default="./output")
        use_fmt = self._ask_use_formatting()
        records = ex.export_split(df, col, out_dir,
                                  self.format_config if use_fmt else None)
        record_df = pd.DataFrame(records)
        print_info(f"共导出 {len(records)} 个文件到 {os.path.abspath(out_dir)}")
        print_table(record_df, max_rows=len(record_df))
        self._record("拆分导出", f"字段“{col}”拆分为 {len(records)} 个文件", record_df)

    def action_export_current(self):
        df = self._require_data()
        path = ask_text("请输入导出文件路径", default="./output/导出数据.xlsx")
        use_fmt = self._ask_use_formatting()
        data = dp.apply_format_config(df, self.format_config) if use_fmt else df
        saved = ex.export_dataframe(data, path)
        print_info(f"已导出到 {os.path.abspath(saved)}")
        self._record("导出数据", f"导出 {len(data)} 行到 {saved}")

    # ------------------------------------------------------------ 6. 历史记录管理
    def menu_history(self):
        self._submenu("历史记录管理", [
            ("查看历史记录列表", self.action_history_list),
            ("查看某条记录的结果", self.action_history_show),
            ("保存历史结果到目录", self.action_history_save),
            ("从目录加载历史结果", self.action_history_load),
            ("清空历史记录", self.action_history_clear),
        ])

    def action_history_list(self):
        self.history.display_list()

    def action_history_show(self):
        records = self.history.records
        if not records:
            raise ValueError("暂无历史记录。")
        record_id = ask_int("请输入历史记录编号", min_value=1)
        self.history.show_result(record_id)

    def action_history_save(self):
        directory = ask_text("请输入保存目录", default="./history")
        count = self.history.save(directory)
        print_info(f"已保存 {count} 条历史记录到 {os.path.abspath(directory)}")

    def action_history_load(self):
        directory = ask_text("请输入历史结果目录")
        count = self.history.load(directory)
        print_info(f"已加载 {count} 条历史记录。")
        self.history.display_list()

    def action_history_clear(self):
        if ask_yes_no("确认清空全部历史记录？", default=False):
            self.history.clear()
            print_info("历史记录已清空。")
