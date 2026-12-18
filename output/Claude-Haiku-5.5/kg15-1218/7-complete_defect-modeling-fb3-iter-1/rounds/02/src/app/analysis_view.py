"""Data analysis center menu."""

ANALYSIS_MENU = """
--- 数据分析中心 ---
1. 7日对局频率排行
2. 胜率统计
3. 高频走法序列挖掘
4. 开局热力图
5. 导出分析结果(CSV)
0. 返回"""

GAME_TYPE_OPTIONS = {"1": "gomoku", "2": "xiangqi", "3": None}


class AnalysisMenu:
    def __init__(self, app):
        self.app = app
        self.analytics = app.analytics

    def run(self):
        handlers = {
            "1": self._activity,
            "2": self._win_rate,
            "3": self._patterns,
            "4": self._heatmap,
            "5": self._export,
        }
        while True:
            print(ANALYSIS_MENU)
            choice = input("请输入功能编号: ").strip()
            if choice == "0":
                return
            handler = handlers.get(choice)
            if handler is None:
                print("输入错误：请输入 0-5 之间的编号。")
                continue
            handler()

    @staticmethod
    def _select_game_type(allow_all=True):
        options = "1. 五子棋  2. 中国象棋" + ("  3. 全部" if allow_all else "")
        print(options)
        choice = input("请选择对局类型: ").strip()
        if choice not in GAME_TYPE_OPTIONS or (not allow_all and choice == "3"):
            print("输入错误：选项无效。")
            return False, None
        return True, GAME_TYPE_OPTIONS[choice]

    def _activity(self):
        ranking = self.analytics.get_activity_ranking(7)
        print("\n近7日对局频率排行:")
        if not ranking:
            print("  (暂无玩家)")
        for rank, (name, count) in enumerate(ranking, 1):
            print(f"  第{rank}名  {name}  {count} 场")

    def _win_rate(self):
        players = self.app.players.list_players()
        if not players:
            print("暂无玩家数据。")
            return
        ok, game_type = self._select_game_type()
        if not ok:
            return
        print("\n各玩家胜率:")
        for player in players:
            rate = self.analytics.get_win_rate(player.player_id, game_type)
            print(f"  {player.name}: {rate:.2%}")
        print("1. 按周统计  2. 按月统计")
        period = {"1": "weekly", "2": "monthly"}.get(input("请选择统计周期: ").strip())
        if period is None:
            print("输入错误：选项无效。")
            return
        stats = self.analytics.get_win_rate_by_period(game_type, period)
        print(f"\n按{'周' if period == 'weekly' else '月'}统计:")
        for stat in stats:
            print(f"  {stat.game_type} {stat.period}: {stat.win_rate:.2%}")
        for index, player in enumerate(players, 1):
            print(f"  {index}. {player.name}")
        choice = input("选择玩家查看按对手等级的胜率（回车跳过）: ").strip()
        if choice.isdigit() and 1 <= int(choice) <= len(players):
            player = players[int(choice) - 1]
            print(f"\n{player.name} 按对手等级胜率:")
            level_stats = self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type)
            if not level_stats:
                print("  (暂无数据)")
            for stat in level_stats:
                print(f"  {stat.opponent_level}: {stat.win_rate:.2%}")

    def _patterns(self):
        ok, game_type = self._select_game_type(allow_all=False)
        if not ok:
            return
        patterns = self.analytics.mine_frequent_sequences(game_type, min_support=2,
                                                          max_length=3, opening_moves=10)
        print("\n高频走法序列（前10手内的频繁子序列）:")
        if not patterns:
            print("  (暂无满足最小支持度的序列)")
        for pattern in patterns[:20]:
            print(f"  {pattern.sequence}  (支持度 {pattern.support})")

    def _heatmap(self):
        heatmap = self.analytics.build_opening_heatmap("gomoku", opening_moves=10)
        print(heatmap.render_ascii())

    def _export(self):
        print("1. 近7日活跃度排行  2. 胜率统计  3. 高频走法序列")
        choice = input("请选择导出内容: ").strip()
        if choice == "1":
            path = input("导出文件路径（默认 activity_export.csv）: ").strip() or "activity_export.csv"
            report = self.analytics.export_activity_csv(path, days=7)
        elif choice == "2":
            ok, game_type = self._select_game_type()
            if not ok:
                return
            path = input("导出文件路径（默认 winrate_export.csv）: ").strip() or "winrate_export.csv"
            report = self.analytics.export_win_rate_csv(path, game_type, "monthly")
        elif choice == "3":
            ok, game_type = self._select_game_type(allow_all=False)
            if not ok:
                return
            path = input("导出文件路径（默认 patterns_export.csv）: ").strip() or "patterns_export.csv"
            report = self.analytics.export_patterns_csv(path, game_type)
        else:
            print("输入错误：选项无效。")
            return
        print(f"导出完成：{report.file_path}（格式 {report.format}，含字段说明表头）")
