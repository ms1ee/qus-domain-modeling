"""Command-line lobby: main menu, battle selection, history, analysis and configuration."""
import datetime

from data.analytics import AnalyticsCenter
from data.csv_exporter import CSVExporter
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import Player, PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import DEFAULT_DB_PATH, ConfigManager

GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STATUS_NAMES = {"ongoing": "进行中", "finished": "已结束"}


def _format_time(timestamp):
    if not timestamp:
        return "-"
    return datetime.datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M")


class Lobby:
    def __init__(self, db_path=None, config_path=None):
        self.config_manager = ConfigManager(config_path)
        self.db_manager = DatabaseManager(db_path or DEFAULT_DB_PATH)
        self.player_manager = PlayerManager(self.db_manager)
        self.analytics = AnalyticsCenter(self.db_manager)

    # ----- input helpers -------------------------------------------------------
    @staticmethod
    def _input(prompt):
        return input(prompt).strip()

    def _read_choice(self, valid, prompt="请输入选项编号: "):
        while True:
            text = self._input(prompt)
            if text in valid:
                return text
            print(f"输入无效：'{text}' 不是有效选项，请输入 {' / '.join(valid)} 中的数字。")

    def _name_map(self):
        return {row["player_id"]: row["name"] for row in self.db_manager.query(
            "SELECT player_id, name FROM players")}

    def _load_player(self, player_id):
        player = self.player_manager.get_player(player_id)
        return player if player is not None else Player(player_id, f"{player_id}(已删除)")

    # ----- main loop --------------------------------------------------------------
    def run(self):
        print(self._banner())
        self._print_recovery_notice()
        try:
            while True:
                self._print_main_menu()
                choice = self._read_choice(["1", "2", "3", "4", "5"])
                if choice == "1":
                    self._start_new_battle()
                elif choice == "2":
                    self._continue_battle()
                elif choice == "3":
                    self._view_history()
                elif choice == "4":
                    self._analysis_center()
                elif choice == "5":
                    print("正在退出系统...")
                    break
        except (EOFError, KeyboardInterrupt):
            print("\n检测到退出信号，系统已退出。")
        finally:
            self.db_manager.close()
        print("感谢使用，再见！")

    @staticmethod
    def _banner():
        return "=" * 46 + "\n        棋类对战与数据统计系统\n" + "=" * 46

    @staticmethod
    def _print_main_menu():
        print(
            "\n主菜单 (Main Menu)\n"
            "  1. Start New Battle       开始新对局\n"
            "  2. Continue Battle        继续对局\n"
            "  3. View Historical Data   查看历史数据\n"
            "  4. Data Analysis Center   数据分析中心\n"
            "  5. Exit System            退出系统"
        )

    def _print_recovery_notice(self):
        state = self.config_manager.get_last_exit_state()
        unfinished = self.db_manager.get_unfinished_games()
        if state or unfinished:
            print(f"提示：检测到 {len(unfinished)} 场未完成的对局"
                  f"（上次退出状态：{state or '无'}），可选择“2. Continue Battle”恢复。")

    # ----- battles -------------------------------------------------------------------
    def _start_new_battle(self):
        print("\n--- 开始新对局 ---\n"
              "  1. 五子棋 (Gomoku)\n"
              "  2. 中国象棋 (Chinese Chess)\n"
              "  3. 系统配置 (System Configuration)\n"
              "  0. 返回主菜单")
        choice = self._read_choice(["0", "1", "2", "3"])
        if choice == "0":
            return
        if choice == "3":
            self._system_configuration()
            return
        player1 = self._choose_player("玩家一", None)
        if player1 is None:
            return
        player2 = self._choose_player("玩家二", player1)
        if player2 is None:
            return
        if choice == "1":
            game = GomokuGame(player1, player2, self.db_manager, self.config_manager)
        else:
            game = XiangqiGame(player1, player2, self.db_manager, self.config_manager)
        self._run_game(game)

    def _choose_player(self, label, exclude):
        while True:
            players = self.player_manager.list_players()
            print(f"\n选择{label}：")
            if not players:
                print("  （暂无玩家）")
            for index, player in enumerate(players, 1):
                print(f"  {index}. {player.name} ({player.player_id})")
            print("  n. 新建玩家    0. 取消")
            text = self._input("请输入编号: ").lower()
            if text == "0":
                return None
            if text == "n":
                created = self.player_manager.create_player(self._input("请输入新玩家名称(1-20字符): "))
                if created is None:
                    print("创建失败：名称为空、过长或已存在。")
                    continue
                print(f"已创建玩家 {created.name} ({created.player_id})")
                return created
            if text.isdigit() and 1 <= int(text) <= len(players):
                chosen = players[int(text) - 1]
                if exclude is not None and chosen.player_id == exclude.player_id:
                    print("两名玩家不能相同，请重新选择。")
                    continue
                return chosen
            print("输入无效，请重新选择。")

    def _run_game(self, game):
        status = game.run()
        if status == "finished":
            print("对局已结束，战绩已保存。")
        else:
            print("对局已暂存，可通过“2. Continue Battle”恢复。")

    def _continue_battle(self):
        unfinished = self.db_manager.get_unfinished_games()
        if not unfinished:
            print("没有未完成的对局。")
            return
        names = self._name_map()
        print("\n未完成的对局：")
        for index, row in enumerate(unfinished, 1):
            print(f"  {index}. #{row['game_id']} {GAME_NAMES.get(row['game_type'], row['game_type'])} "
                  f"{names.get(row['player1_id'], row['player1_id'])} vs "
                  f"{names.get(row['player2_id'], row['player2_id'])} "
                  f"已走 {row['total_moves']} 手 开始于 {_format_time(row['start_time'])}")
        print("  0. 返回")
        valid = ["0"] + [str(i) for i in range(1, len(unfinished) + 1)]
        choice = self._read_choice(valid)
        if choice == "0":
            return
        row = unfinished[int(choice) - 1]
        player1 = self._load_player(row["player1_id"])
        player2 = self._load_player(row["player2_id"])
        game_class = GomokuGame if row["game_type"] == "gomoku" else XiangqiGame
        game = game_class(player1, player2, self.db_manager, self.config_manager)
        records = self.db_manager.get_moves(row["game_id"])
        try:
            game.resume(row["game_id"], records, start_time=row["start_time"])
        except ValueError as exc:
            print(f"恢复失败：{exc}")
            return
        print(f"已恢复对局 #{row['game_id']}，共 {len(records)} 手已保存。")
        self._run_game(game)

    # ----- history ---------------------------------------------------------------------
    def _view_history(self):
        games = self.db_manager.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        names = self._name_map()
        print(f"\n{'ID':>4} {'类型':<8} {'玩家一':<12} {'玩家二':<12} {'开始时间':<17} "
              f"{'手数':>4} {'胜者':<12} {'状态':<6} 关键走法序列")
        for game in games:
            winner = names.get(game["winner_id"], game["winner_id"]) if game["winner_id"] else "-"
            sequence = game["move_sequence"] or "-"
            if len(sequence) > 40:
                sequence = sequence[:37] + "..."
            print(f"{game['game_id']:>4} {GAME_NAMES.get(game['game_type'], game['game_type']):<8} "
                  f"{names.get(game['player1_id'], game['player1_id']):<12} "
                  f"{names.get(game['player2_id'], game['player2_id']):<12} "
                  f"{_format_time(game['start_time']):<17} {game['total_moves']:>4} "
                  f"{winner:<12} {STATUS_NAMES.get(game['status'], game['status']):<6} {sequence}")

    # ----- analysis center -------------------------------------------------------------
    def _analysis_center(self):
        while True:
            print("\n数据分析中心 (Data Analysis Center)\n"
                  "  1. 近7日对局频率排行 (Activity Ranking)\n"
                  "  2. 胜率统计 (Win Rate Statistics)\n"
                  "  3. 开局热力图与高频走法 (Opening Heatmap)\n"
                  "  4. 查询玩家胜率 (Player Win Rate)\n"
                  "  5. 导出分析结果 CSV (Export)\n"
                  "  0. 返回主菜单")
            choice = self._read_choice(["0", "1", "2", "3", "4", "5"])
            if choice == "0":
                return
            if choice == "1":
                self._show_ranking()
            elif choice == "2":
                self._show_win_rates()
            elif choice == "3":
                self._show_heatmap()
            elif choice == "4":
                self._show_player_win_rate()
            elif choice == "5":
                self._export_analysis()

    def _show_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("近7日内没有对局记录。")
            return
        print("\n近7日对局频率排行：")
        for rank, (name, count) in enumerate(ranking, 1):
            print(f"  第{rank}名  {name:<20} {count} 场")

    def _select_game_type(self):
        print("  1. 五子棋  2. 中国象棋  0. 全部")
        choice = self._read_choice(["0", "1", "2"], "请选择游戏类型: ")
        return {"0": None, "1": "gomoku", "2": "xiangqi"}[choice]

    def _show_win_rates(self):
        game_type = self._select_game_type()
        print("  1. 按周  2. 按月")
        period = "weekly" if self._read_choice(["1", "2"], "请选择统计周期: ") == "1" else "monthly"
        stats = self.analytics.get_win_rate_statistics(game_type, period)
        if not stats:
            print("暂无已结束的对局数据。")
            return
        print(f"\n{'游戏':<8} {'周期':<10} {'对手等级':<14} {'胜率':>8} {'场次':>6}")
        for item in stats:
            print(f"{GAME_NAMES.get(item['game_type'], item['game_type']):<8} {item['period']:<10} "
                  f"{item['opponent_level']:<14} {item['win_rate'] * 100:>7.1f}% {item['appearances']:>6}")

    def _show_heatmap(self):
        game_type = self._select_game_type()
        if game_type is None:
            game_type = "gomoku"
            print("未指定类型，默认显示五子棋开局热力图。")
        heatmap = self.analytics.get_opening_heatmap(game_type)
        print(f"\n{GAME_NAMES[game_type]} 开局热力图（分析 {heatmap['games_analyzed']} 场，前 12 手）：")
        print(heatmap["ascii_grid"])
        patterns = self.analytics.get_frequent_sequences(game_type)[:10]
        print("\n高频走法序列 (Top 10)：")
        if not patterns:
            print("  暂无满足支持度的高频序列。")
        for pattern in patterns:
            print(f"  {pattern['sequence']}  (支持度 {pattern['support']})")

    def _show_player_win_rate(self):
        players = self.player_manager.list_players()
        if not players:
            print("暂无玩家。")
            return
        for index, player in enumerate(players, 1):
            print(f"  {index}. {player.name}")
        text = self._input("请输入玩家编号: ")
        if not (text.isdigit() and 1 <= int(text) <= len(players)):
            print("输入无效。")
            return
        player = players[int(text) - 1]
        rate = self.analytics.get_win_rate(player.player_id)
        print(f"{player.name} 的总胜率：{rate * 100:.1f}%")

    def _export_analysis(self):
        print("  1. 近7日对局频率排行  2. 胜率统计  3. 高频走法序列  0. 取消")
        choice = self._read_choice(["0", "1", "2", "3"], "请选择导出内容: ")
        if choice == "0":
            return
        path = self._input("导出文件路径 [analysis_export.csv]: ") or "analysis_export.csv"
        exporter = CSVExporter(path)
        if choice == "1":
            rows = [(rank, name, count) for rank, (name, count)
                    in enumerate(self.analytics.get_activity_ranking(7), 1)]
            count = exporter.export(
                "近7日对局频率排行 (7-day activity ranking)",
                [("rank", "排名（按对局次数降序）"),
                 ("player_name", "玩家名称"),
                 ("battle_count", "近7日参与对局次数")],
                rows,
            )
        elif choice == "2":
            stats = self.analytics.get_win_rate_statistics(None, "monthly")
            rows = [(s["game_type"], s["period"], s["opponent_level"],
                     round(s["win_rate"], 4), s["appearances"]) for s in stats]
            count = exporter.export(
                "胜率统计 (win rate statistics)",
                [("game_type", "游戏类型 gomoku/xiangqi"),
                 ("period", "统计周期（月度 YYYY-MM）"),
                 ("opponent_level", "对手等级 novice/intermediate/expert"),
                 ("win_rate", "胜率（0-1）"),
                 ("appearances", "统计的对局参与次数")],
                rows,
            )
        else:
            rows = []
            for game_type in ("gomoku", "xiangqi"):
                for pattern in self.analytics.get_frequent_sequences(game_type):
                    rows.append((game_type, pattern["sequence"], pattern["support"]))
            count = exporter.export(
                "高频走法序列 (frequent move sequences)",
                [("game_type", "游戏类型"),
                 ("sequence", "连续走法序列（坐标以空格分隔）"),
                 ("support", "支持度（包含该序列的对局数）")],
                rows,
            )
        print(f"已导出 {count} 条记录到 {path}")

    # ----- system configuration ---------------------------------------------------------
    def _system_configuration(self):
        while True:
            print("\n系统配置 (System Configuration)\n"
                  "  1. 玩家管理 (Player Management)\n"
                  "  2. 棋盘显示样式 (Board Display Style)\n"
                  "  3. 清空所有数据 (Clear All Data)\n"
                  "  0. 返回")
            choice = self._read_choice(["0", "1", "2", "3"])
            if choice == "0":
                return
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._change_display_style()
            elif choice == "3":
                self._clear_all_data()

    def _manage_players(self):
        while True:
            players = self.player_manager.list_players()
            print("\n玩家列表：")
            if not players:
                print("  （暂无玩家）")
            for index, player in enumerate(players, 1):
                print(f"  {index}. {player.name} ({player.player_id})")
            print("  c. 创建玩家    d. 删除玩家    0. 返回")
            choice = self._input("请输入选项: ").lower()
            if choice == "0":
                return
            if choice == "c":
                created = self.player_manager.create_player(self._input("请输入玩家名称(1-20字符): "))
                print(f"已创建玩家 {created.name}" if created else "创建失败：名称为空、过长或已存在。")
            elif choice == "d":
                text = self._input("请输入要删除的玩家编号: ")
                if text.isdigit() and 1 <= int(text) <= len(players):
                    target = players[int(text) - 1]
                    ok = self.player_manager.delete_player(target.player_id)
                    print(f"已删除玩家 {target.name}" if ok else "删除失败。")
                else:
                    print("输入无效。")
            else:
                print("输入无效，请输入 c、d 或 0。")

    def _change_display_style(self):
        current = self.config_manager.get_display_style()
        print(f"当前显示样式：{current}\n  1. compact（紧凑）  2. standard（标准）  3. expanded（扩展）")
        choice = self._read_choice(["1", "2", "3"])
        style = {"1": "compact", "2": "standard", "3": "expanded"}[choice]
        if self.config_manager.set_display_style(style):
            print(f"棋盘显示样式已切换为 {style}。")

    def _clear_all_data(self):
        answer = self._input("此操作将清空所有对局、玩家与配置数据，输入 YES 确认: ")
        if answer != "YES":
            print("已取消清空操作。")
            return
        self.db_manager.clear_all()
        self.config_manager.reset()
        print("所有数据已清空，系统已恢复默认状态。")
