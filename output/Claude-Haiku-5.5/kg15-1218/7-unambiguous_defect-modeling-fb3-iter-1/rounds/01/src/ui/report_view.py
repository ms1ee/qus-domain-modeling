"""Data Analysis Center screens."""
from data.analytics import GAME_LABELS, DEFAULT_ACTIVITY_DAYS
from utils.config import DEFAULT_EXPORT_PATH
from ui.console import read_line, read_choice, print_table

GAME_OPTIONS = {"0": None, "1": "gomoku", "2": "xiangqi"}


def run_analysis_center(analytics, db):
    while True:
        print("\n=== 数据分析中心 ===")
        print("1. 近7天对局活跃度排名")
        print("2. 胜率统计（棋种 / 周月 / 对手等级）")
        print("3. 开局高频序列挖掘与热力图")
        print("4. 导出统计结果为 CSV")
        print("0. 返回主菜单")
        choice = read_choice("请选择 [0-4]: ", ("0", "1", "2", "3", "4"))
        if choice == "0":
            return
        if choice == "1":
            _show_activity(analytics)
        elif choice == "2":
            _show_win_rates(analytics, db)
        elif choice == "3":
            _show_opening_analysis(analytics)
        else:
            _export(analytics)


def _show_activity(analytics):
    ranking = analytics.get_activity_ranking(DEFAULT_ACTIVITY_DAYS)
    print(f"\n--- 近 {DEFAULT_ACTIVITY_DAYS} 天对局频次排名（滑动窗口） ---")
    if not ranking:
        print("近 7 天内没有对局记录。")
        return
    rows = [[rank, name, count] for rank, (name, count) in enumerate(ranking, start=1)]
    print_table(["排名", "玩家", "对局数"], rows)


def _choose_game_type():
    print("棋种：0 全部  1 五子棋  2 中国象棋")
    return GAME_OPTIONS[read_choice("请选择 [0-2]: ", ("0", "1", "2"))]


def _show_win_rates(analytics, db):
    game_type = _choose_game_type()
    players = db.list_player_rows()
    names = {row["player_id"]: row["name"] for row in players}
    label = GAME_LABELS.get(game_type, "全部棋种")
    print(f"\n--- 总体胜率（{label}） ---")
    if not players:
        print("暂无玩家档案。")
        return
    rows = [[row["name"], f"{analytics.get_win_rate(row['player_id'], game_type):.2%}"] for row in players]
    print_table(["玩家", "胜率"], rows)

    print("\n周期统计：1. 按周  2. 按月")
    period = "weekly" if read_choice("请选择 [1-2]: ", ("1", "2")) == "1" else "monthly"
    items = analytics.get_win_rate_by_period(period, game_type)
    print(f"\n--- {'周' if period == 'weekly' else '月'}度胜率 ---")
    if not items:
        print("暂无已完成的对局。")
    else:
        rows = [[i["periodLabel"], i["gameType"], i["playerName"], i["games"], i["wins"], f"{i['winRate']:.2%}"]
                for i in items]
        print_table(["周期", "棋种", "玩家", "场次", "胜场", "胜率"], rows)

    print("\n对手等级胜率：输入玩家序号查看（0 跳过）")
    for index, row in enumerate(players, start=1):
        print(f"  {index}. {names[row['player_id']]}")
    value = read_line("请输入序号: ").strip()
    if value.isdigit() and 1 <= int(value) <= len(players):
        player = players[int(value) - 1]
        levels = analytics.get_win_rate_by_opponent_level(player["player_id"], game_type)
        print(f"\n--- {player['name']} 对不同等级对手的胜率 ---")
        if not levels:
            print("暂无数据。")
        else:
            print_table(["对手等级", "胜率"], [[lvl, f"{rate:.2%}"] for lvl, rate in levels.items()])


def _show_opening_analysis(analytics):
    print("棋种：1 五子棋  2 中国象棋")
    choice = read_choice("请选择 [1-2]: ", ("1", "2"))
    game_type = "gomoku" if choice == "1" else "xiangqi"
    patterns = analytics.mine_opening_patterns(game_type)
    print(f"\n--- {GAME_LABELS[game_type]} 高频开局序列（SPMF/PrefixSpan 风格挖掘） ---")
    if not patterns:
        print("暂无足够的已完成对局用于挖掘高频序列。")
    else:
        rows = [[p["sequence"], p["length"], p["support"]] for p in patterns[:15]]
        print_table(["序列", "长度", "支持度"], rows)
    heatmap = analytics.generate_opening_heatmap(game_type)
    print(f"\n生成时间：{heatmap['generatedAt']}")
    print(heatmap["heatmap"])


def _export(analytics):
    print(f"默认导出路径：{DEFAULT_EXPORT_PATH}")
    path = read_line("请输入导出路径（回车使用默认路径）: ").strip() or DEFAULT_EXPORT_PATH
    try:
        result = analytics.export_statistics_csv(path)
    except OSError as error:
        print(f"导出失败：{error}")
        return
    print(f"导出成功：{result['filePath']}（共 {result['rows']} 条记录）")
