"""命令行交互界面：主菜单、各功能子菜单、参数输入与结果展示。"""
import json

import pandas as pd

import data_processor as dp
import exporter
from analysis import (
    correlation_matrix,
    detect_outliers_iqr,
    frequency_distribution,
    get_descriptive_stats,
    iqr_bounds,
    is_numeric_column,
)
from data_loader import DataLoadError, get_metadata, list_sheets, load_sheets, preview_data
from state import SessionState, StateError
from validators import (
    ExitProgram,
    JumpTo,
    prompt_choice,
    prompt_float,
    prompt_int,
    prompt_text,
    prompt_yes_no,
    read_input,
)

DELIMITER_OPTIONS = {"1": ",", "2": ";", "3": "|", "4": " ", "5": "\t"}
DELIMITER_LABELS = [("1", "逗号 ,"), ("2", "分号 ;"), ("3", "竖线 |"),
                    ("4", "空格"), ("5", "制表符")]


# ---------------------------------------------------------------- 打印与选择工具
def _print_title(text):
    print("\n" + "=" * 60)
    print(text)
    print("=" * 60)


def _print_menu(title, items):
    print(f"\n----- {title} -----")
    for number, label in items:
        print(f"  {number}. {label}")
    print("  0. 返回主菜单")
    print("  （提示：输入 m 返回主菜单；输入 j1~j6 直接切换功能；输入 q 退出程序）")


def _ask_option(prompt, options, labels):
    """显示选项说明并读取选择。options: {输入键: 返回值}; labels: [(输入键, 说明)]。"""
    for key, text in labels:
        print(f"  {key}. {text}")
    return prompt_choice(prompt, options)


def _ask_delimiter():
    return _ask_option("请选择分隔符编号：", DELIMITER_OPTIONS, DELIMITER_LABELS)


def _require_data(state):
    try:
        return state.require_data()
    except StateError as exc:
        print(f"提示：{exc}")
        return None


def _ask_column(df, prompt="请选择字段编号：", numeric=False, allow_skip=False):
    """列出字段并返回用户选择的字段名；allow_skip 时输入 0 返回 None。"""
    candidates = [c for c in df.columns if (not numeric or is_numeric_column(df[c]))]
    if not candidates:
        print("提示：没有符合条件的字段。")
        return None
    for index, column in enumerate(candidates, 1):
        print(f"  {index}. {column}")
    if allow_skip:
        print("  0. 不选择 / 全部")
    index = prompt_int(prompt, minimum=0 if allow_skip else 1, maximum=len(candidates))
    if index == 0:
        return None
    return candidates[index - 1]


def _parse_index_list(raw, total):
    raw = raw.strip()
    if not raw:
        return list(range(1, total + 1))
    selected = []
    for part in raw.replace("，", ",").split(","):
        part = part.strip()
        if not part.isdigit():
            raise ValueError("请输入有效的编号（整数），多个编号用逗号分隔。")
        number = int(part)
        if not 1 <= number <= total:
            raise ValueError(f"编号 {number} 超出范围（1~{total}）。")
        if number not in selected:
            selected.append(number)
    return selected


def _commit(state, df, operation, summary, rule=None):
    """将处理结果设为当前工作数据并记录历史；rule 为 (规则类别, 字段, 规则值) 时可加入导出规则。"""
    state.working_df = df
    state.history.add(operation, summary)
    print(f"操作完成：{summary}")
    print(f"当前数据共 {len(df)} 行、{len(df.columns)} 列，预览如下：")
    print(df.head(5).to_string(index=False))
    if rule is not None:
        kind, column, value = rule
        if prompt_yes_no("是否将该设置加入导出格式规则"):
            state.format_rules[kind][column] = value
            print("已加入导出格式规则。")


def _show_result(state, operation, summary, result, replaceable=False):
    """展示转换类结果并记录历史；replaceable 为 True 时可设为当前工作数据。"""
    state.history.add(operation, summary, result=result)
    print(f"结果如下（共 {len(result)} 行，最多显示前 20 行）：")
    print(result.head(20).to_string(index=False))
    if replaceable and prompt_yes_no("是否将该结果设为当前工作数据"):
        state.working_df = result
        print("已设为当前工作数据。")


# ---------------------------------------------------------------- 数据导入
def _import_workbook(state, batch):
    path = prompt_text("请输入 Excel 文件路径（.xlsx/.xls）：").strip('"').strip("'")
    try:
        names = list_sheets(path)
    except DataLoadError as exc:
        print(f"错误：{exc}")
        return
    print(f"该文件共包含 {len(names)} 个工作表：")
    for index, name in enumerate(names, 1):
        print(f"  {index}. {name}")
    hint = "回车表示全部" if batch else "回车表示第一个"
    raw = prompt_text(f"请输入要导入的工作表编号（多个用逗号分隔，{hint}）：",
                      allow_empty=True)
    try:
        if not raw:
            indexes = list(range(1, len(names) + 1)) if batch else [1]
        else:
            indexes = _parse_index_list(raw, len(names))
        if not batch and len(indexes) > 1:
            raise ValueError("单个导入模式下只能选择一个工作表，请使用批量导入。")
        datasets = load_sheets(path, [names[i - 1] for i in indexes])
    except (DataLoadError, ValueError) as exc:
        print(f"错误：{exc}")
        return
    state.set_datasets(path, datasets)
    print(f"导入成功，已导入 {len(datasets)} 个工作表：")
    for name, df in datasets.items():
        print(f"  - {name}：{len(df)} 行 × {len(df.columns)} 列")
    print(f"当前工作表：{state.current_sheet}")


def _show_metadata(df):
    meta = get_metadata(df)
    print(meta.to_string(index=False, formatters={"缺失比例": lambda v: f"{v:.2%}"}))
    print("\n记录维度缺失统计：")
    stats = dp.missing_record_stats(df)
    print(f"  总记录数：{stats['total_records']}")
    print(f"  含缺失值的记录数：{stats['records_with_missing']}")
    print(f"  完整记录数：{stats['complete_records']}")
    print(f"  记录缺失比例：{stats['missing_ratio']:.2%}")


def _switch_sheet(state):
    if not state.sheet_names:
        print("提示：尚未导入任何工作表。")
        return
    for index, name in enumerate(state.sheet_names, 1):
        print(f"  {index}. {name}")
    index = prompt_int("请选择工作表编号：", 1, len(state.sheet_names))
    state.select_sheet(state.sheet_names[index - 1])
    print(f"已切换到工作表：{state.current_sheet}")


def section_import(state):
    while True:
        _print_menu("数据导入", [
            (1, "导入 Excel 文件（选择工作表）"),
            (2, "批量导入工作表"),
            (3, "查看数据元数据"),
            (4, "数据预览"),
            (5, "切换当前工作表"),
        ])
        choice = prompt_int("请选择功能编号：", 0, 5)
        if choice == 0:
            return
        if choice in (1, 2):
            _import_workbook(state, batch=(choice == 2))
        elif choice == 3:
            df = _require_data(state)
            if df is not None:
                _show_metadata(df)
        elif choice == 4:
            df = _require_data(state)
            if df is not None:
                n = prompt_int("请输入预览行数（直接回车默认 10）：", 1, 100000, default=10)
                print(preview_data(df, n).to_string(index=False))
        elif choice == 5:
            _switch_sheet(state)


# ---------------------------------------------------------------- 数据格式操作
def _format_row_to_column(state, df):
    key = _ask_column(df, "请选择聚合键字段编号：")
    if key is None:
        return
    value = _ask_column(df, "请选择取值字段编号：")
    if value is None:
        return
    delimiter = _ask_delimiter()
    connector = prompt_text("请输入中间连接符（无则直接回车，可含空格）：",
                            allow_empty=True, keep_spaces=True)
    prefix = prompt_text("请输入每个取值的前缀文本（无则直接回车）：",
                         allow_empty=True, keep_spaces=True)
    suffix = prompt_text("请输入每个取值的后缀文本（无则直接回车）：",
                         allow_empty=True, keep_spaces=True)
    try:
        result = dp.transform_row_to_column(df, key, value, delimiter, connector, prefix, suffix)
    except ValueError as exc:
        print(f"错误：{exc}")
        return
    _show_result(state, "行转列", f"按字段“{key}”聚合“{value}”", result, replaceable=True)


def _format_column_to_row(state, df):
    value = _ask_column(df, "请选择要转换的取值字段编号：")
    if value is None:
        return
    key = _ask_column(df, "请选择分组字段编号（0 表示整列合并为一行）：", allow_skip=True)
    mark = _ask_option("请选择文本标记方式：",
                       {"1": "none", "2": "single", "3": "double"},
                       [("1", "无标记"), ("2", "单引号 '"), ("3", "双引号 \"")])
    connector = prompt_text("请输入中间连接符（无则直接回车，可含空格）：",
                            allow_empty=True, keep_spaces=True)
    prefix = prompt_text("请输入每个取值的前缀文本（无则直接回车）：",
                         allow_empty=True, keep_spaces=True)
    suffix = prompt_text("请输入每个取值的后缀文本（无则直接回车）：",
                         allow_empty=True, keep_spaces=True)
    try:
        result = dp.transform_column_to_row(df, value, key, mark, connector, prefix, suffix)
    except ValueError as exc:
        print(f"错误：{exc}")
        return
    _show_result(state, "列转行", f"字段“{value}”按逗号连接", result, replaceable=True)


def _format_mapping(state, df):
    column = _ask_column(df, "请选择需要替换枚举值的字段编号：")
    if column is None:
        return
    print("请按 key=value 格式逐行输入映射，直接回车结束输入：")
    lines = []
    while True:
        line = read_input("  映射：")
        if line == "":
            break
        lines.append(line)
    try:
        mapping = dp.parse_mapping_pairs(lines)
        new_df = dp.map_enumerated_values(df, column, mapping)
    except ValueError as exc:
        print(f"错误：{exc}")
        return
    _commit(state, new_df, "枚举值替换", f"字段“{column}”共 {len(mapping)} 条映射",
            rule=("mapping", column, mapping))


def _format_numeric(state, df):
    column = _ask_column(df, "请选择数值字段编号：", numeric=True)
    if column is None:
        return
    mode = _ask_option("请选择数值格式化方式：",
                       {"1": "decimal", "2": "percent", "3": "scientific"},
                       [("1", "保留小数位"), ("2", "百分比"), ("3", "科学计数法")])
    decimals = prompt_int("请输入小数位数（0~15，直接回车默认 2）：", 0, 15, default=2)
    try:
        new_df = dp.format_numeric(df, column, decimals, mode)
    except ValueError as exc:
        print(f"错误：{exc}")
        return
    _commit(state, new_df, "数值格式化", f"字段“{column}”，方式 {mode}，{decimals} 位小数",
            rule=("numeric", column, {"decimals": decimals, "mode": mode}))


def _format_date(state, df):
    column = _ask_column(df, "请选择日期字段编号：")
    if column is None:
        return
    fmt = _ask_option("请选择日期格式（均为 ISO 8601）：",
                      {"1": "date", "2": "datetime"},
                      [("1", "YYYY-MM-DD"), ("2", "YYYY-MM-DDTHH:MM:SS")])
    try:
        new_df = dp.standardize_dates(df, column, fmt)
    except ValueError as exc:
        print(f"错误：{exc}")
        return
    _commit(state, new_df, "日期标准化", f"字段“{column}”，格式 {fmt}",
            rule=("date", column, fmt))


def _format_string(state, df):
    column = _ask_column(df, "请选择字符串字段编号：")
    if column is None:
        return
    mode = _ask_option("请选择字符串处理方式：",
                       {"1": "upper", "2": "lower", "3": "title",
                        "4": "remove_spaces", "5": "filter_special"},
                       [("1", "转大写"), ("2", "转小写"), ("3", "首字母大写"),
                        ("4", "去除所有空格"), ("5", "过滤特殊字符（保留字母、数字、中文）")])
    try:
        new_df = dp.process_strings(df, column, mode)
    except ValueError as exc:
        print(f"错误：{exc}")
        return
    _commit(state, new_df, "字符串处理", f"字段“{column}”，方式 {mode}",
            rule=("string", column, mode))


def section_format(state):
    while True:
        _print_menu("数据格式操作", [
            (1, "行转列（按聚合键合并取值）"),
            (2, "列转行（逗号连接，可加文本标记）"),
            (3, "枚举值替换（key=value 映射）"),
            (4, "数值格式化（小数位 / 百分比 / 科学计数法）"),
            (5, "日期标准化（ISO 8601）"),
            (6, "字符串处理（大小写 / 去空格 / 过滤特殊字符）"),
        ])
        choice = prompt_int("请选择功能编号：", 0, 6)
        if choice == 0:
            return
        df = _require_data(state)
        if df is None:
            continue
        handlers = {
            1: _format_row_to_column,
            2: _format_column_to_row,
            3: _format_mapping,
            4: _format_numeric,
            5: _format_date,
            6: _format_string,
        }
        if choice == 1:
            _format_row_to_column(state, df)
        else:
            handlers[choice](state, df)


# ---------------------------------------------------------------- 数据清洗
def _clean_fill(state, df):
    column = _ask_column(df, "请选择需要填充的数值字段编号：", numeric=True)
    if column is None:
        return
    method_key = _ask_option("请选择填充方式：",
                             {"1": "mean", "2": "median", "3": "mode", "4": "custom"},
                             [("1", "均值"), ("2", "中位数"), ("3", "众数"), ("4", "自定义值")])
    if method_key == "custom":
        value = prompt_float("请输入自定义填充值：")
        method = f"custom:{value}"
    else:
        method = method_key
    try:
        new_df = dp.handle_missing_values_fill(df, column, method)
    except ValueError as exc:
        print(f"错误：{exc}")
        return
    filled = int(df[column].isna().sum()) - int(new_df[column].isna().sum())
    _commit(state, new_df, "缺失值填充", f"字段“{column}”，方式 {method}，填充 {filled} 个缺失值")


def _clean_iqr(state, df):
    column = _ask_column(df, "请选择需要检测异常值的数值字段编号：", numeric=True)
    if column is None:
        return
    try:
        lower, upper = iqr_bounds(df[column])
        outliers = detect_outliers_iqr(df, column)
    except ValueError as exc:
        print(f"错误：{exc}")
        return
    print(f"IQR 判定区间：[{lower:.4f}, {upper:.4f}]")
    print(f"异常值数量：{len(outliers)}")
    if len(outliers):
        print(outliers.head(20).to_string(index=False))
    state.history.add("IQR异常值检测", f"字段“{column}”发现 {len(outliers)} 个异常值",
                      result=outliers)


def _clean_outliers(state, df):
    column = _ask_column(df, "请选择需要处理异常值的数值字段编号：", numeric=True)
    if column is None:
        return
    action = _ask_option("请选择异常值处理方式：",
                         {"1": "mark", "2": "replace_median", "3": "replace_bounds"},
                         [("1", "标记（新增异常标记列）"),
                          ("2", "替换为中位数"),
                          ("3", "截断为 IQR 边界")])
    try:
        new_df = dp.handle_outliers(df, column, action)
    except ValueError as exc:
        print(f"错误：{exc}")
        return
    _commit(state, new_df, "异常值处理", f"字段“{column}”，方式 {action}")


def _clean_zscore(state, df):
    column = _ask_column(df, "请选择需要标准化的数值字段编号：", numeric=True)
    if column is None:
        return
    threshold = prompt_float("请输入 Z-score 异常阈值（如 3）：", strictly_positive=True)
    try:
        new_df = dp.zscore_normalize(df, column, threshold)
    except ValueError as exc:
        print(f"错误：{exc}")
        return
    flagged = int(new_df[column + dp.ZSCORE_FLAG_SUFFIX].sum())
    _commit(state, new_df, "Z-score标准化",
            f"字段“{column}”，阈值 {threshold}，超阈值 {flagged} 条")


def section_clean(state):
    while True:
        _print_menu("数据内容清洗", [
            (1, "缺失值统计（记录维度）"),
            (2, "删除含缺失值的记录"),
            (3, "缺失值填充（数值字段）"),
            (4, "IQR 异常值检测"),
            (5, "异常值处理（标记 / 替换）"),
            (6, "Z-score 标准化"),
        ])
        choice = prompt_int("请选择功能编号：", 0, 6)
        if choice == 0:
            return
        df = _require_data(state)
        if df is None:
            continue
        if choice == 1:
            stats = dp.missing_record_stats(df)
            print(f"总记录数：{stats['total_records']}")
            print(f"含缺失值的记录数：{stats['records_with_missing']}")
            print(f"完整记录数：{stats['complete_records']}")
            print(f"记录缺失比例：{stats['missing_ratio']:.2%}")
        elif choice == 2:
            if prompt_yes_no("确认删除所有含缺失值的记录"):
                new_df = dp.delete_missing_rows(df)
                _commit(state, new_df, "删除缺失记录",
                        f"删除 {len(df) - len(new_df)} 条含缺失值的记录")
        elif choice == 3:
            _clean_fill(state, df)
        elif choice == 4:
            _clean_iqr(state, df)
        elif choice == 5:
            _clean_outliers(state, df)
        elif choice == 6:
            _clean_zscore(state, df)


# ---------------------------------------------------------------- 统计分析
def _print_stats(column, stats):
    print(f"\n字段：{column}")
    if "counts" in stats:
        table = pd.DataFrame({
            "取值": list(stats["counts"].keys()),
            "频数": list(stats["counts"].values()),
            "频率": [stats["frequencies"][k] for k in stats["counts"]],
        })
        print(table.to_string(index=False, formatters={"频率": lambda v: f"{v:.2%}"}))
        print(f"众数：{stats['mode']}    唯一值数量：{stats['unique_count']}")
    elif "mean" in stats:
        print(f"均值：{stats['mean']:.4f}")
        print(f"中位数：{stats['median']:.4f}")
        print(f"标准差：{stats['std']:.4f}")
        print(f"极差：{stats['range']:.4f}")
        print(f"25% 分位数：{stats['quartiles']['25%']:.4f}")
        print(f"75% 分位数：{stats['quartiles']['75%']:.4f}")
    else:
        print(f"唯一值数量：{stats['unique_count']}    众数：{stats['mode']}（文本字段）")


def _stats_descriptive(state, df):
    column = _ask_column(df, "请选择字段编号（0 表示全部字段）：", allow_skip=True)
    columns = [column] if column is not None else list(df.columns)
    for col in columns:
        try:
            stats = get_descriptive_stats(df, col)
        except ValueError as exc:
            print(f"错误：{exc}")
            continue
        _print_stats(col, stats)
        state.history.add("描述性统计", f"字段“{col}”", result=stats)


def _stats_distribution(state, df):
    column = _ask_column(df, "请选择数值字段编号：", numeric=True)
    if column is None:
        return
    method = _ask_option("请选择分箱方式：", {"1": "width", "2": "frequency"},
                         [("1", "等宽分箱"), ("2", "等频分箱")])
    bins = prompt_int("请输入分箱数（2~100，直接回车默认 10）：", 2, 100, default=10)
    try:
        table = frequency_distribution(df[column], bins=bins, method=method)
    except ValueError as exc:
        print(f"错误：{exc}")
        return
    print(table.to_string(index=False, formatters={"频率": lambda v: f"{v:.2%}"}))
    state.history.add("频数分布", f"字段“{column}”，{method}，{bins} 箱", result=table)


def _stats_correlation(state, df):
    method = _ask_option("请选择相关系数方法：", {"1": "pearson", "2": "spearman"},
                         [("1", "Pearson"), ("2", "Spearman")])
    try:
        matrix = correlation_matrix(df, method)
    except ValueError as exc:
        print(f"错误：{exc}")
        return
    print(matrix.round(4).to_string())
    state.history.add("相关系数", f"{method} 相关系数矩阵", result=matrix.reset_index())


def section_stats(state):
    while True:
        _print_menu("统计分析", [
            (1, "描述性统计"),
            (2, "数值字段频数分布"),
            (3, "字段间相关系数"),
        ])
        choice = prompt_int("请选择功能编号：", 0, 3)
        if choice == 0:
            return
        df = _require_data(state)
        if df is None:
            continue
        if choice == 1:
            _stats_descriptive(state, df)
        elif choice == 2:
            _stats_distribution(state, df)
        elif choice == 3:
            _stats_correlation(state, df)


# ---------------------------------------------------------------- 数据拆分与导出
def _ask_output_dir():
    return prompt_text("请输入输出目录（直接回车默认 output）：", default="output")


def _ask_encoding():
    while True:
        raw = prompt_text("请输入 CSV 编码（直接回车默认 utf-8-sig）：", default="utf-8-sig")
        try:
            return exporter.validate_encoding(raw)
        except ValueError as exc:
            print(f"输入错误：{exc}")


def _export_split_preview(state, df):
    column = _ask_column(df, "请选择拆分字段编号：")
    if column is None:
        return
    try:
        groups = exporter.split_by_field(df, column)
    except ValueError as exc:
        print(f"错误：{exc}")
        return
    print(f"按字段“{column}”共拆分为 {len(groups)} 组：")
    for value, part in groups.items():
        print(f"  - {value}：{len(part)} 行")
    for notice in exporter.sheet_name_notices(groups):
        print(f"提示：{notice}")


def _export_split_excel(state, df):
    column = _ask_column(df, "请选择拆分字段编号：")
    if column is None:
        return
    use_rules = prompt_yes_no("是否应用已配置的格式化规则")
    output_dir = _ask_output_dir()
    try:
        groups = exporter.split_by_field(df, column)
        for notice in exporter.sheet_name_notices(groups):
            print(f"提示：{notice}")
        paths = exporter.export_split_excel(groups, output_dir,
                                            state.format_rules if use_rules else None)
    except (ValueError, OSError) as exc:
        print(f"错误：{exc}")
        return
    print(f"导出完成，共生成 {len(paths)} 个 Excel 文件：")
    for path in paths:
        print(f"  {path}")
    state.history.add("拆分导出Excel", f"字段“{column}”拆分为 {len(paths)} 个文件")


def _export_split_csv(state, df):
    column = _ask_column(df, "请选择拆分字段编号：")
    if column is None:
        return
    delimiter = _ask_delimiter()
    encoding = _ask_encoding()
    use_rules = prompt_yes_no("是否应用已配置的格式化规则")
    output_dir = _ask_output_dir()
    try:
        groups = exporter.split_by_field(df, column)
        paths = exporter.export_split_csv(groups, output_dir, delimiter, encoding,
                                          state.format_rules if use_rules else None)
    except (ValueError, OSError) as exc:
        print(f"错误：{exc}")
        return
    print(f"导出完成，共生成 {len(paths)} 个 CSV 文件：")
    for path in paths:
        print(f"  {path}")
    state.history.add("批量导出CSV", f"字段“{column}”拆分为 {len(paths)} 个 CSV 文件")


def _export_current(state, df):
    file_format = _ask_option("请选择导出格式：", {"1": "excel", "2": "csv"},
                              [("1", "Excel（.xlsx）"), ("2", "CSV")])
    if file_format == "excel":
        path = prompt_text("请输入导出文件路径（.xlsx）：")
        if not path.lower().endswith(".xlsx"):
            path += ".xlsx"
        delimiter, encoding = ",", "utf-8-sig"
    else:
        path = prompt_text("请输入导出文件路径（.csv）：")
        if not path.lower().endswith(".csv"):
            path += ".csv"
        delimiter = _ask_delimiter()
        encoding = _ask_encoding()
    use_rules = prompt_yes_no("是否应用已配置的格式化规则")
    try:
        exporter.export_dataframe(df, path, file_format, delimiter, encoding,
                                  state.format_rules if use_rules else None)
    except (ValueError, OSError) as exc:
        print(f"错误：{exc}")
        return
    print(f"导出成功：{path}")
    state.history.add("导出当前数据", f"导出到 {path}")


def section_export(state):
    while True:
        _print_menu("数据拆分与导出", [
            (1, "按字段拆分预览"),
            (2, "拆分导出为多个 Excel 文件"),
            (3, "批量导出为 CSV 文件"),
            (4, "导出当前数据"),
        ])
        choice = prompt_int("请选择功能编号：", 0, 4)
        if choice == 0:
            return
        df = _require_data(state)
        if df is None:
            continue
        if choice == 1:
            _export_split_preview(state, df)
        elif choice == 2:
            _export_split_excel(state, df)
        elif choice == 3:
            _export_split_csv(state, df)
        elif choice == 4:
            _export_current(state, df)


# ---------------------------------------------------------------- 操作历史
def _show_record_list(state):
    records = state.history.records()
    if not records:
        print("暂无操作历史记录。")
        return
    table = pd.DataFrame([
        {"编号": r["id"], "时间": r["time"], "操作": r["operation"], "摘要": r["summary"]}
        for r in records
    ])
    print(table.to_string(index=False))


def _history_view(state):
    if not len(state.history):
        print("暂无操作历史记录。")
        return
    record_id = prompt_int("请输入历史记录编号：", 1, len(state.history))
    record = state.history.get(record_id)
    result = record["result"]
    print(f"记录 {record_id}：{record['operation']}（{record['time']}）")
    if isinstance(result, pd.DataFrame):
        print(result.head(20).to_string(index=False))
    elif isinstance(result, dict):
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    else:
        print("该记录没有结果数据。")


def _history_save(state):
    if not len(state.history):
        print("暂无操作历史记录。")
        return
    record_id = prompt_int("请输入要保存结果的历史记录编号：", 1, len(state.history))
    path = prompt_text("请输入保存路径（表格 .xlsx/.csv，统计结果 .json）：")
    try:
        state.history.save_result(record_id, path)
    except (StateError, OSError) as exc:
        print(f"错误：{exc}")
        return
    print(f"结果已保存：{path}")


def _history_load(state):
    path = prompt_text("请输入要加载的结果文件路径（.xlsx/.csv）：")
    try:
        df = state.history.load_result(path)
    except StateError as exc:
        print(f"错误：{exc}")
        return
    print(f"加载成功，共 {len(df)} 行：")
    print(df.head(20).to_string(index=False))


def _history_export_log(state):
    path = prompt_text("请输入历史日志保存路径（.json）：")
    try:
        state.history.export_log(path)
    except OSError as exc:
        print(f"错误：{exc}")
        return
    print(f"历史日志已保存：{path}")


def _history_load_log(state):
    path = prompt_text("请输入历史日志文件路径（.json）：")
    try:
        entries = state.history.load_log(path)
    except StateError as exc:
        print(f"错误：{exc}")
        return
    if not entries:
        print("历史日志为空。")
        return
    table = pd.DataFrame(entries)
    print(table.to_string(index=False))


def section_history(state):
    while True:
        _print_menu("操作历史", [
            (1, "查看历史记录列表"),
            (2, "查看某条记录的结果"),
            (3, "保存某条记录的结果到文件"),
            (4, "加载结果文件"),
            (5, "保存历史日志（JSON）"),
            (6, "加载并显示历史日志"),
        ])
        choice = prompt_int("请选择功能编号：", 0, 6)
        if choice == 0:
            return
        if choice == 1:
            _show_record_list(state)
        elif choice == 2:
            _history_view(state)
        elif choice == 3:
            _history_save(state)
        elif choice == 4:
            _history_load(state)
        elif choice == 5:
            _history_export_log(state)
        elif choice == 6:
            _history_load_log(state)


# ---------------------------------------------------------------- 主程序
SECTIONS = {
    1: ("数据导入", section_import),
    2: ("数据格式操作", section_format),
    3: ("数据内容清洗", section_clean),
    4: ("统计分析", section_stats),
    5: ("数据拆分与导出", section_export),
    6: ("操作历史", section_history),
}


def _print_main_menu():
    print("\n===== 主菜单 =====")
    for number, (label, _) in SECTIONS.items():
        print(f"  {number}. {label}")
    print("  0. 退出程序")
    print("  （各功能菜单中可输入 j1~j6 直接切换功能，输入 m 返回主菜单）")


def run_app():
    """程序主循环：主菜单调度各功能，支持功能间直接跳转。"""
    state = SessionState()
    _print_title("命令行数据预处理与分析工具")
    target = None
    try:
        while True:
            try:
                if target is None:
                    _print_main_menu()
                    choice = prompt_int("请选择功能编号：", 0, len(SECTIONS))
                    if choice == 0:
                        break
                    target = choice
                SECTIONS[target][1](state)
                target = None
            except JumpTo as jump:
                target = jump.target
    except ExitProgram:
        pass
    except (KeyboardInterrupt, EOFError):
        print("\n程序已中断。")
    print("感谢使用，再见！")
