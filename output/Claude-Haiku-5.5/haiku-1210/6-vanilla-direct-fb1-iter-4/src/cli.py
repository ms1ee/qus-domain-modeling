"""Interactive command-line menus."""
import codecs
import os

import pandas as pd

from src import analysis as an
from src import data_import as di
from src import data_processor as dp
from src import exporter as ex
from src import format_ops as fo
from src.cli_utils import (
    BackToMain,
    choose,
    print_df,
    print_title,
    prompt,
    prompt_columns,
    prompt_encoding,
    prompt_file_path,
    prompt_float,
    prompt_int,
    prompt_output_path,
    prompt_sheet_selection,
    prompt_yes_no,
)
from src.state import AppState


def _require_data(state: AppState) -> bool:
    if not state.has_data():
        print("尚未导入数据，请先执行“数据导入”。")
        return False
    return True


# ---------------------------------------------------------------- main menu

def run_main_menu(state: AppState) -> None:
    menus = [
        ("数据导入", import_menu),
        ("数据格式操作", format_menu),
        ("数据内容清洗", clean_menu),
        ("统计分析", analysis_menu),
        ("数据拆分与导出", export_menu),
        ("历史记录与结果管理", history_menu),
    ]
    print("欢迎使用命令行数据预处理与分析工具")
    while True:
        try:
            index = choose("主菜单", [name for name, _ in menus])
            if index == 0:
                print("感谢使用，再见！")
                return
            menus[index - 1][1](state)
        except BackToMain:
            print("已返回主菜单。")


# ---------------------------------------------------------------- data import

def import_menu(state: AppState) -> None:
    while True:
        index = choose("数据导入", [
            "导入Excel文件（单个/多个/全部工作表）",
            "切换当前工作表",
            "查看字段元数据",
            "数据预览",
        ])
        if index == 0:
            return
        if index == 1:
            import_excel(state)
        elif index == 2:
            switch_sheet(state)
        elif index == 3:
            show_metadata(state)
        elif index == 4:
            show_preview(state)


def import_excel(state: AppState) -> None:
    path = prompt_file_path("请输入Excel文件路径（.xlsx/.xls）：")
    try:
        sheet_names = di.list_sheets(path)
    except Exception as exc:
        print(f"读取文件失败：{exc}")
        return
    if not sheet_names:
        print("该文件中没有工作表。")
        return
    print(f"共检测到 {len(sheet_names)} 个工作表：")
    for i, name in enumerate(sheet_names, 1):
        print(f"  {i}. {name}")
    mode = choose("导入方式", ["导入单个工作表", "导入多个工作表", "导入全部工作表"])
    if mode == 0:
        return
    if mode == 1:
        selected = prompt_sheet_selection(sheet_names, multiple=False)
    elif mode == 2:
        selected = prompt_sheet_selection(sheet_names, multiple=True)
    else:
        selected = list(sheet_names)
    try:
        datasets = di.read_sheets(path, selected)
    except Exception as exc:
        print(f"读取工作表失败：{exc}")
        return
    state.file_path = path
    state.sheet_names = sheet_names
    state.datasets = datasets
    state.current_sheet = None
    state.df = None
    state.set_working_sheet(selected[0])
    state.record("数据导入", f"导入文件 {os.path.basename(path)}，工作表：{', '.join(selected)}")
    print(f"导入成功，当前工作表：{selected[0]}，共 {len(state.df)} 行 {len(state.df.columns)} 列。")
    show_metadata(state)
    show_preview(state)


def switch_sheet(state: AppState) -> None:
    if not state.datasets:
        print("暂无已导入的数据。")
        return
    names = list(state.datasets.keys())
    selected = prompt_sheet_selection(names, multiple=False)
    if not selected:
        return
    state.switch_sheet(selected[0])
    state.record("数据导入", f"切换当前工作表为 {selected[0]}")
    print(f"已切换到工作表：{selected[0]}")


def show_metadata(state: AppState) -> None:
    if not _require_data(state):
        return
    meta = di.get_metadata(state.df)
    print(f"当前工作表：{state.current_sheet}，行数：{len(state.df)}，列数：{len(state.df.columns)}")
    print_title("字段元数据")
    print_df(meta, len(meta) or 1)


def show_preview(state: AppState) -> None:
    if not _require_data(state):
        return
    n = prompt_int("请输入预览行数（默认10）：", default=state.preview_rows, min_value=1, max_value=1000)
    state.preview_rows = n
    print_title(f"数据预览（前 {n} 行）")
    print_df(di.preview(state.df, n), n)


# ---------------------------------------------------------------- format operations

def format_menu(state: AppState) -> None:
    while True:
        index = choose("数据格式操作", [
            "行列转换",
            "枚举值替换",
            "数值格式化",
            "日期标准化",
            "字符串处理",
            "查看已配置的格式规则",
            "清空格式规则",
        ])
        if index == 0:
            return
        if index == 6:
            show_format_rules(state)
            continue
        if index == 7:
            state.format_rules.clear()
            print("已清空所有格式规则。")
            continue
        if not _require_data(state):
            continue
        if index == 1:
            row_column_menu(state)
        elif index == 2:
            enum_replace_menu(state)
        elif index == 3:
            numeric_format_menu(state)
        elif index == 4:
            date_format_menu(state)
        elif index == 5:
            string_format_menu(state)


def show_format_rules(state: AppState) -> None:
    if not state.format_rules:
        print("当前没有已配置的格式规则。")
        return
    for i, rule in enumerate(state.format_rules, 1):
        print(f"{i}. {fo.describe_rule(rule)}")


def _apply_or_store_rule(state: AppState, rule: dict) -> None:
    desc = fo.describe_rule(rule)
    mode = choose("处理方式", ["立即应用到当前数据", "仅保存为导出格式规则（不改变当前数据）"])
    if mode == 0:
        print("已取消。")
        return
    if mode == 1:
        try:
            new_df = fo.apply_format_rules(state.df, [rule])
        except Exception as exc:
            print(f"处理失败：{exc}")
            return
        state.df = new_df
        state.record("数据格式操作", desc)
        print("已应用到当前数据，结果预览：")
        print_df(state.df, 5)
    else:
        state.format_rules.append(rule)
        state.record("格式规则", "新增导出格式规则：" + desc)
        print("已保存为导出格式规则，导出时可选择应用。")


def _choose_text_mark():
    index = choose("文本标记方式", ["不加标记", "单引号 'text'", "双引号 \"text\""])
    if index == 0:
        return None
    return fo.TEXT_MARK_OPTIONS[index - 1]


def _handle_structure_result(state: AppState, result: pd.DataFrame, desc: str) -> None:
    print_title("转换结果预览")
    print_df(result, 10)
    print(f"共 {len(result)} 行")
    choice = choose("结果处理", ["替换当前工作数据", "保存为命名结果（历史记录中可查看）"])
    if choice == 1:
        state.df = result
        state.record("数据格式操作", desc)
        print("已替换当前工作数据。")
    elif choice == 2:
        name = prompt("请输入结果名称：")
        state.save_result(name, result)
        state.record("数据格式操作", desc, result_name=name)
        print(f"已保存为结果“{name}”。")
    else:
        print("已放弃本次转换结果。")


def row_column_menu(state: AppState) -> None:
    df = state.df
    index = choose("行列转换", [
        "行转列（按聚合键分组，合并值到一个单元格）",
        "列转行（按分隔符拆分为多行）",
    ])
    if index == 0:
        return
    if index == 1:
        keys = prompt_columns(df, "请选择聚合键字段（编号或名称）：")
        if not keys:
            return
        values = prompt_columns(df, "请选择值字段（编号或名称）：")
        if not values:
            return
        if keys[0] == values[0]:
            print("聚合键与值字段不能相同。")
            return
        connector = prompt("请输入中间连接符（直接回车默认为逗号）：", allow_empty=True) or ","
        prefix = prompt("请输入前缀文本（可留空）：", allow_empty=True)
        suffix = prompt("请输入后缀文本（可留空）：", allow_empty=True)
        mark = _choose_text_mark()
        if mark is None:
            return
        try:
            result = fo.row_to_column(df, keys[0], values[0], connector, prefix, suffix, mark)
        except ValueError as exc:
            print(f"转换失败：{exc}")
            return
        _handle_structure_result(state, result, f"行转列 键={keys[0]} 值={values[0]}")
    else:
        columns = prompt_columns(df, "请选择需要拆分的字段（编号或名称）：")
        if not columns:
            return
        delim_index = choose("分隔符", ["自动识别", "逗号 ,", "分号 ;", "空格", "制表符"])
        if delim_index == 0:
            return
        delimiter = None if delim_index == 1 else [",", ";", " ", "\t"][delim_index - 2]
        prefix = prompt("请输入前缀文本（可留空）：", allow_empty=True)
        suffix = prompt("请输入后缀文本（可留空）：", allow_empty=True)
        mark = _choose_text_mark()
        if mark is None:
            return
        try:
            result = fo.column_to_row(df, columns[0], delimiter, prefix, suffix, mark)
        except ValueError as exc:
            print(f"转换失败：{exc}")
            return
        _handle_structure_result(state, result, f"列转行 字段={columns[0]}")


def enum_replace_menu(state: AppState) -> None:
    columns = prompt_columns(state.df, "请选择需要替换枚举值的字段（编号或名称）：")
    if not columns:
        return
    path = prompt_file_path("请输入映射表路径（第一列原值，第二列新值，支持 .xlsx/.xls/.csv）：",
                            extensions=(".xlsx", ".xls", ".csv"))
    try:
        mapping = fo.load_mapping_file(path)
    except Exception as exc:
        print(f"读取映射表失败：{exc}")
        return
    print(f"已读取 {len(mapping)} 条映射规则。")
    _apply_or_store_rule(state, {"type": "enum", "column": columns[0], "mapping": mapping})


def numeric_format_menu(state: AppState) -> None:
    columns = prompt_columns(state.df, "请选择需要格式化的数值字段（可多个，逗号分隔）：",
                             numeric_only=True, multiple=True)
    if not columns:
        return
    decimals = prompt_int("请输入小数位数（0-10，默认2）：", default=2, min_value=0, max_value=10)
    index = choose("数值格式", ["固定小数位", "百分比格式", "科学计数法"])
    if index == 0:
        return
    mode = fo.NUMERIC_MODES[index - 1]
    _apply_or_store_rule(state, {"type": "numeric", "columns": columns,
                                 "decimals": decimals, "mode": mode})


def date_format_menu(state: AppState) -> None:
    columns = prompt_columns(state.df, "请选择日期字段（编号或名称）：")
    if not columns:
        return
    index = choose("日期格式", ["ISO 8601（YYYY-MM-DD 或 YYYY-MM-DDTHH:MM:SS）", "自定义格式"])
    if index == 0:
        return
    if index == 1:
        fmt = "ISO"
    else:
        fmt = prompt("请输入自定义日期格式（如 %Y/%m/%d）：")
        try:
            datetime_check = pd.Timestamp(2000, 1, 1).strftime(fmt)
            if not datetime_check:
                raise ValueError
        except Exception:
            print("日期格式无效。")
            return
    _apply_or_store_rule(state, {"type": "date", "column": columns[0], "fmt": fmt})


def string_format_menu(state: AppState) -> None:
    columns = prompt_columns(state.df, "请选择字符串字段（编号或名称）：")
    if not columns:
        return
    index = choose("字符串处理方式", ["转大写", "转小写", "首字母大写", "去除首尾空格",
                                   "去除所有空格", "过滤特殊字符"])
    if index == 0:
        return
    mode = ["upper", "lower", "title", "trim", "remove_spaces", "filter_special"][index - 1]
    _apply_or_store_rule(state, {"type": "string", "column": columns[0], "mode": mode})


# ---------------------------------------------------------------- data cleaning

def clean_menu(state: AppState) -> None:
    while True:
        index = choose("数据内容清洗", [
            "缺失值统计",
            "删除缺失值",
            "填充缺失值",
            "IQR 异常值检测",
            "异常值处理",
            "Z-score 标准化与异常标记",
        ])
        if index == 0:
            return
        if not _require_data(state):
            continue
        if index == 1:
            show_missing_stats(state)
        elif index == 2:
            delete_missing_menu(state)
        elif index == 3:
            fill_missing_menu(state)
        elif index == 4:
            outlier_detect_menu(state)
        elif index == 5:
            outlier_handle_menu(state)
        elif index == 6:
            zscore_menu(state)


def show_missing_stats(state: AppState) -> None:
    field_stats, record_stats = dp.get_missing_statistics(state.df)
    print_title("字段维度缺失统计")
    print_df(field_stats, len(field_stats) or 1)
    print_title("记录维度缺失统计（按缺失字段数）")
    print_df(record_stats, len(record_stats) or 1)
    complete = int((state.df.isna().sum(axis=1) == 0).sum())
    print(f"完整记录数：{complete} / {len(state.df)}")


def delete_missing_menu(state: AppState) -> None:
    df = state.df
    index = choose("删除方式", ["删除含缺失值的记录（可指定字段）", "删除缺失比例超过阈值的字段"])
    if index == 0:
        return
    if index == 1:
        columns = prompt_columns(df, "请选择参与判断的字段（多个用逗号分隔，输入 all 表示全部字段）：",
                                 multiple=True, allow_all=True)
        if not columns:
            return
        subset = None if len(columns) == len(df.columns) else columns
        before = len(df)
        state.df = dp.drop_missing_rows(df, subset)
        state.record("数据清洗", f"删除含缺失值的记录，字段={subset or '全部'}")
        print(f"已删除 {before - len(state.df)} 条记录，剩余 {len(state.df)} 条。")
    else:
        threshold = prompt_float("请输入缺失比例阈值（0-1，例如 0.5）：", min_value=0, max_value=1)
        before = len(df.columns)
        state.df = dp.drop_missing_columns(df, threshold)
        state.record("数据清洗", f"删除缺失比例超过 {threshold} 的字段")
        print(f"已删除 {before - len(state.df.columns)} 个字段，剩余 {len(state.df.columns)} 个字段。")


def fill_missing_menu(state: AppState) -> None:
    df = state.df
    columns = prompt_columns(df, "请选择需要填充的字段（编号或名称）：")
    if not columns:
        return
    index = choose("填充方式", ["均值（仅数值型）", "中位数（仅数值型）", "众数", "自定义值"])
    if index == 0:
        return
    if index == 4:
        value = prompt("请输入自定义填充值：")
        method = f"custom:{value}"
    else:
        method = ["mean", "median", "mode"][index - 1]
    try:
        new_df = dp.handle_missing_values_fill(df, columns[0], method)
    except ValueError as exc:
        print(f"填充失败：{exc}")
        return
    state.df = new_df
    state.record("数据清洗", f"字段 {columns[0]} 缺失值填充（{method}）")
    print(f"填充完成，该字段剩余缺失值：{int(new_df[columns[0]].isna().sum())}")


def outlier_detect_menu(state: AppState) -> None:
    df = state.df
    columns = prompt_columns(df, "请选择数值字段（编号或名称）：", numeric_only=True)
    if not columns:
        return
    column = columns[0]
    try:
        outliers = an.detect_outliers_iqr(df, column)
        _, _, lower, upper = an.compute_iqr_bounds(an.ensure_numeric(df, column))
    except ValueError as exc:
        print(f"检测失败：{exc}")
        return
    ratio = len(outliers) / len(df) if len(df) else 0.0
    print(f"IQR 合理范围：[{lower:.4f}, {upper:.4f}]")
    print(f"异常值数量：{len(outliers)}（占比 {ratio:.2%}）")
    print_df(outliers, 20)
    state.record("数据清洗", f"IQR 异常值检测：{column}，异常值 {len(outliers)} 条")


def outlier_handle_menu(state: AppState) -> None:
    df = state.df
    columns = prompt_columns(df, "请选择数值字段（编号或名称）：", numeric_only=True)
    if not columns:
        return
    index = choose("异常值处理方式", ["标记异常值（新增标记列）", "截断至上下界（缩尾）", "替换为空值"])
    if index == 0:
        return
    mode = ["mark", "cap", "nan"][index - 1]
    try:
        state.df = dp.handle_iqr_outliers(df, columns[0], mode)
    except ValueError as exc:
        print(f"处理失败：{exc}")
        return
    state.record("数据清洗", f"IQR 异常值处理：{columns[0]}，方式={mode}")
    print("异常值处理完成。")


def zscore_menu(state: AppState) -> None:
    df = state.df
    columns = prompt_columns(df, "请选择数值字段（编号或名称）：", numeric_only=True)
    if not columns:
        return
    threshold = prompt_float("请输入 Z-score 阈值（默认3）：", default=3.0, min_value=0.01)
    try:
        state.df = dp.zscore_normalize(df, columns[0], threshold)
    except ValueError as exc:
        print(f"处理失败：{exc}")
        return
    flagged = int(state.df[f"{columns[0]}_z_outlier"].sum())
    state.record("数据清洗", f"Z-score 标准化：{columns[0]}，阈值={threshold}")
    print(f"已新增列 {columns[0]}_zscore 与 {columns[0]}_z_outlier，|Z|>{threshold} 的记录 {flagged} 条。")


# ---------------------------------------------------------------- statistical analysis

def analysis_menu(state: AppState) -> None:
    while True:
        index = choose("统计分析", ["描述性统计", "频数分布（分箱）", "相关系数分析"])
        if index == 0:
            return
        if not _require_data(state):
            continue
        if index == 1:
            descriptive_menu(state)
        elif index == 2:
            distribution_menu(state)
        elif index == 3:
            correlation_menu(state)


def _print_descriptive(column, stats: dict) -> None:
    print_title(f"字段「{column}」描述性统计")
    if "mean" in stats:
        print(f"均值：{stats['mean']:.4f}")
        print(f"中位数：{stats['median']:.4f}")
        print(f"标准差：{stats['std']:.4f}")
        print(f"极差：{stats['range']:.4f}")
        print(f"25% 分位数：{stats['quartiles']['25%']:.4f}")
        print(f"75% 分位数：{stats['quartiles']['75%']:.4f}")
        return
    print(f"唯一值数量：{stats['unique_count']}")
    print(f"众数：{stats['mode']}")
    rows = [{"取值": str(k), "频数": v, "频率": round(stats["frequencies"][k], 4)}
            for k, v in stats["counts"].items()]
    print_df(pd.DataFrame(rows, columns=["取值", "频数", "频率"]), 100)


def descriptive_menu(state: AppState) -> None:
    columns = prompt_columns(state.df, "请选择需要统计的字段（编号或名称）：")
    if not columns:
        return
    column = columns[0]
    try:
        stats = an.get_descriptive_stats(state.df, column)
    except ValueError as exc:
        print(f"统计失败：{exc}")
        return
    _print_descriptive(column, stats)
    state.record("统计分析", f"描述性统计：{column}")


def distribution_menu(state: AppState) -> None:
    columns = prompt_columns(state.df, "请选择数值字段（编号或名称）：", numeric_only=True)
    if not columns:
        return
    index = choose("分箱方式", ["等宽分箱", "等频分箱"])
    if index == 0:
        return
    method = ["width", "frequency"][index - 1]
    bins = prompt_int("请输入分箱数量（2-100，默认10）：", default=10, min_value=2, max_value=100)
    try:
        table = an.frequency_distribution(state.df, columns[0], bins, method)
    except ValueError as exc:
        print(f"分析失败：{exc}")
        return
    print_title(f"字段「{columns[0]}」频数分布")
    print_df(table, len(table) or 1)
    state.record("统计分析", f"频数分布：{columns[0]}，{method}，{bins}箱")


def correlation_menu(state: AppState) -> None:
    columns = prompt_columns(state.df, "请选择数值字段（至少两个，逗号分隔）：",
                             numeric_only=True, multiple=True)
    if not columns:
        return
    if len(columns) < 2:
        print("至少需要选择两个数值字段。")
        return
    index = choose("相关系数方法", ["Pearson", "Spearman"])
    if index == 0:
        return
    method = ["pearson", "spearman"][index - 1]
    try:
        corr = an.correlation_matrix(state.df, columns, method)
    except ValueError as exc:
        print(f"分析失败：{exc}")
        return
    print_title(f"{method.capitalize()} 相关系数矩阵")
    print(corr.round(4).to_string())
    state.record("统计分析", f"相关系数({method})：{', '.join(map(str, columns))}")


# ---------------------------------------------------------------- split and export

def _prepare_export_df(state: AppState):
    df = state.df
    if state.format_rules and prompt_yes_no("是否应用已配置的格式规则？", default=True):
        try:
            df = fo.apply_format_rules(df, state.format_rules)
        except Exception as exc:
            print(f"格式规则应用失败：{exc}")
            return None
    return df


def export_menu(state: AppState) -> None:
    while True:
        index = choose("数据拆分与导出", [
            "按字段拆分预览",
            "拆分导出为多工作表 Excel",
            "批量导出 CSV（按字段拆分或整体）",
            "导出当前数据为 Excel",
            "查看已配置的格式规则",
        ])
        if index == 0:
            return
        if index == 5:
            show_format_rules(state)
            continue
        if not _require_data(state):
            continue
        if index == 1:
            preview_split_menu(state)
        elif index == 2:
            split_export_excel_menu(state)
        elif index == 3:
            csv_export_menu(state)
        elif index == 4:
            export_current_excel(state)


def preview_split_menu(state: AppState) -> None:
    columns = prompt_columns(state.df, "请选择拆分字段（编号或名称）：")
    if not columns:
        return
    groups = ex.split_by_column(state.df, columns[0])
    table = pd.DataFrame({"分组值": list(groups.keys()),
                          "记录数": [len(v) for v in groups.values()]})
    print_title(f"按「{columns[0]}」拆分预览，共 {len(groups)} 组")
    print_df(table, len(table) or 1)


def split_export_excel_menu(state: AppState) -> None:
    df = _prepare_export_df(state)
    if df is None:
        return
    columns = prompt_columns(df, "请选择拆分字段（编号或名称）：")
    if not columns:
        return
    groups = ex.split_by_column(df, columns[0])
    if not groups:
        print("拆分结果为空，无法导出。")
        return
    path = prompt_output_path("请输入输出Excel路径（默认 split_output.xlsx）：",
                              default="split_output.xlsx", extension=".xlsx")
    try:
        mapping = ex.export_groups_to_excel(groups, path)
    except Exception as exc:
        print(f"导出失败：{exc}")
        return
    print(f"已导出到：{path}")
    for key, sheet in mapping.items():
        print(f"  分组“{key}” -> 工作表“{sheet}”")
    state.record("数据导出", f"按 {columns[0]} 拆分导出Excel：{path}")


def csv_export_menu(state: AppState) -> None:
    df = _prepare_export_df(state)
    if df is None:
        return
    index = choose("导出方式", ["按字段拆分后逐个导出", "导出整个数据集"])
    if index == 0:
        return
    delim_index = choose("分隔符", ["逗号 ,", "分号 ;", "制表符 \\t", "竖线 |"])
    if delim_index == 0:
        return
    delimiter = [",", ";", "\t", "|"][delim_index - 1]
    encoding = prompt_encoding("请输入编码（默认 utf-8-sig）：")
    try:
        if index == 2:
            path = prompt_output_path("请输入输出CSV路径（默认 export.csv）：",
                                      default="export.csv", extension=".csv")
            ex.export_csv(df, path, delimiter, encoding)
            print(f"已导出到：{path}")
            state.record("数据导出", f"导出CSV：{path}")
        else:
            columns = prompt_columns(df, "请选择拆分字段（编号或名称）：")
            if not columns:
                return
            groups = ex.split_by_column(df, columns[0])
            directory = prompt("请输入输出目录（默认 csv_output）：", allow_empty=True) or "csv_output"
            paths = ex.export_groups_to_csv(groups, directory, delimiter, encoding)
            print(f"已批量导出 {len(paths)} 个CSV文件到：{os.path.abspath(directory)}")
            state.record("数据导出", f"按 {columns[0]} 批量导出CSV：{directory}")
    except Exception as exc:
        print(f"导出失败：{exc}")


def export_current_excel(state: AppState) -> None:
    df = _prepare_export_df(state)
    if df is None:
        return
    path = prompt_output_path("请输入输出Excel路径（默认 export.xlsx）：",
                              default="export.xlsx", extension=".xlsx")
    try:
        ex.export_dataframe_excel(df, path, sheet_name=state.current_sheet or "数据")
    except Exception as exc:
        print(f"导出失败：{exc}")
        return
    print(f"已导出到：{path}")
    state.record("数据导出", f"导出当前数据为Excel：{path}")


# ---------------------------------------------------------------- history and results

def history_menu(state: AppState) -> None:
    while True:
        index = choose("历史记录与结果管理", [
            "查看操作历史",
            "保存操作历史到 JSON 文件",
            "从 JSON 文件加载历史记录",
            "将当前工作数据保存为命名结果",
            "查看已保存的结果",
            "将结果保存到文件（CSV/XLSX）",
            "从文件加载结果",
        ])
        if index == 0:
            return
        try:
            if index == 1:
                show_history(state)
            elif index == 2:
                path = prompt_output_path("请输入保存路径（默认 history.json）：",
                                          default="history.json", extension=".json")
                state.save_history(path)
                print(f"历史记录已保存到：{path}")
            elif index == 3:
                path = prompt_file_path("请输入历史记录文件路径（.json）：", extensions=(".json",))
                count = state.load_history(path)
                print(f"已加载 {count} 条历史记录。")
            elif index == 4:
                if not _require_data(state):
                    continue
                name = prompt("请输入结果名称：")
                state.save_result(name, state.df)
                state.record("结果管理", f"保存当前工作数据为结果", result_name=name)
                print(f"已保存结果“{name}”。")
            elif index == 5:
                show_results(state)
            elif index == 6:
                save_result_to_file(state)
            elif index == 7:
                load_result_from_file(state)
        except (ValueError, OSError, KeyError) as exc:
            print(f"操作失败：{exc}")


def show_history(state: AppState) -> None:
    if not state.history:
        print("暂无操作历史。")
        return
    rows = []
    for i, rec in enumerate(state.history, 1):
        rows.append({
            "序号": i,
            "时间": rec.get("time", ""),
            "操作": rec.get("operation", ""),
            "说明": rec.get("detail", ""),
            "结果名": rec.get("result_name") or "",
        })
    print_df(pd.DataFrame(rows), len(rows))


def show_results(state: AppState) -> None:
    if not state.results:
        print("暂无已保存的结果。")
        return
    names = list(state.results.keys())
    selected = prompt_sheet_selection(names, multiple=False)
    if not selected:
        return
    print_title(f"结果“{selected[0]}”（共 {len(state.results[selected[0]])} 行）")
    print_df(state.results[selected[0]], 20)


def save_result_to_file(state: AppState) -> None:
    if not state.results:
        print("暂无已保存的结果。")
        return
    names = list(state.results.keys())
    selected = prompt_sheet_selection(names, multiple=False)
    if not selected:
        return
    fmt = choose("保存格式", ["CSV", "Excel (.xlsx)"])
    if fmt == 0:
        return
    extension = ".csv" if fmt == 1 else ".xlsx"
    path = prompt_output_path(f"请输入保存路径（默认 {selected[0]}{extension}）：",
                              default=f"{selected[0]}{extension}", extension=extension)
    state.save_result_file(selected[0], path)
    print(f"结果已保存到：{path}")


def load_result_from_file(state: AppState) -> None:
    path = prompt_file_path("请输入结果文件路径（.csv/.xlsx/.xls）：",
                            extensions=(".csv", ".xlsx", ".xls"))
    name = prompt("请输入结果名称（直接回车使用文件名）：", allow_empty=True)
    name = state.load_result_file(path, name or None)
    print(f"已加载结果“{name}”。")
    state.record("结果管理", f"加载结果文件：{os.path.basename(path)}", result_name=name)
