"""Command line lobby: main menu, system configuration and the analysis center."""

import os
from datetime import datetime

from data.analytics import AnalyticsCenter
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import Player, PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import DATA_DIR, VALID_DISPLAY_STYLES, ConfigManager

MAIN_MENU = [
    "Start New Battle（开始新对局）",
    "Continue Battle（继续对局）",
    "View Historical Data（查看历史数据）",
    "Data Analysis Center（数据分析中心）",
    "Exit System（退出系统）",
]


def format_time(timestamp):
    if not timestamp:
        return "-"
    return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S")


class Lobby:
    """Top-level interactive controller."""

    def __init__(self, config_manager=None, db_manager=None):
        self.config = config_manager or ConfigManager()
        self.db = db_manager or DatabaseManager(self.config.get_db_path())
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)

    # ----- session -----
    def run(self):
        was_clean = self.config.last_exit_clean
        self.config.mark_session_started()
        try:
            if not was_clean:
                self._report_recovery()
            self._main_loop()
        except (EOFError, KeyboardInterrupt):
            print("\n检测到输入中断，系统已安全退出。")
        finally:
            self.config.mark_session_ended()
            self.db.close()

    def _report_recovery(self):
        unfinished = self.db.list_unfinished_games()
        print("检测到上次异常退出。")
        if unfinished:
            print(f"已为您保留 {len(unfinished)} 局未完成对局，可通过 Continue Battle 恢复。")

    def _ask(self, prompt):
        return input(prompt).strip()

    def _main_loop(self):
        while True:
            self._print_main_menu()
            choice = self._ask("请输入功能编号: ")
            if choice == "1":
                self.start_new_battle()
            elif choice == "2":
                self.continue_battle()
            elif choice == "3":
                self.view_history()
            elif choice == "4":
                self.analysis_center()
            elif choice == "5":
                print("感谢使用，再见！")
                return
            else:
                print("输入无效，请输入 1-5 之间的数字。")

    def _print_main_menu(self):
        unfinished = len(self.db.list_unfinished_games())
        print("\n==== 棋类对战与数据统计系统 ====")
        for index, label in enumerate(MAIN_MENU, start=1):
            print(f"{index}. {label}")
        print(f"（未完成对局: {unfinished} 局）")

    def _player_name(self, player_id):
        player = self.players.get_player(player_id)
        return player.name if player else f"{player_id}(已删除)"

    # ----- battles -----
    def start_new_battle(self):
        while True:
            print("\n=== 开始新对局 ===")
            print("1. 五子棋 (Gomoku)")
            print("2. 中国象棋 (Chinese Chess)")
            print("3. 系统配置 (System Configuration)")
            print("0. 返回主菜单")
            choice = self._ask("请选择: ")
            if choice == "0":
                return
            if choice == "3":
                self.system_configuration()
                continue
            if choice not in ("1", "2"):
                print("输入无效，请输入菜单中的数字选项。")
                continue
            player1 = self._select_player("请选择玩家一（五子棋黑棋 / 象棋红方，先手）")
            if player1 is None:
                continue
            player2 = self._select_player("请选择玩家二", exclude=player1.player_id)
            if player2 is None:
                continue
            if choice == "1":
                game = GomokuGame(player1, player2, self.db, self.config)
            else:
                game = XiangqiGame(player1, player2, self.db, self.config)
            result = game.run()
            self._after_game(game, result)
            return

    def _select_player(self, title, exclude=None):
        while True:
            print(f"\n{title}")
            players = self.players.list_players()
            if not players:
                print("（暂无玩家档案）")
            for player in players:
                print(f"  {player.player_id}  {player.name}")
            raw = self._ask("输入玩家ID选择，new 创建新玩家，0 取消: ")
            if raw == "0":
                return None
            if raw.lower() == "new":
                name = self._ask("请输入新玩家名称: ")
                player = self.players.create_player(name)
                if player is None:
                    print("玩家名称不能为空或过长，请重新输入。")
                    continue
                print(f"已创建玩家 {player.name}，ID: {player.player_id}")
                if player.player_id == exclude:
                    continue
                return player
            player = self.players.get_player(raw.upper())
            if player is None:
                print("未找到该玩家ID，请重新输入。")
                continue
            if player.player_id == exclude:
                print("两名玩家不能相同，请重新选择。")
                continue
            return player

    def _after_game(self, game, result):
        if result == "suspended":
            print("对局已暂停并保存，可通过 Continue Battle 恢复。")
        elif game.winner is not None:
            print(f"对局已结束，胜者：{game.winner.name}（{game.result_text}）")
        else:
            print("对局已结束，和棋。")

    def continue_battle(self):
        unfinished = self.db.list_unfinished_games()
        if not unfinished:
            print("当前没有未完成的对局。")
            return
        print("\n=== 未完成对局 ===")
        for index, row in enumerate(unfinished, start=1):
            print(f"{index}. [{row['game_type']}] {self._player_name(row['player1_id'])} vs "
                  f"{self._player_name(row['player2_id'])}  开始: {format_time(row['start_time'])}  "
                  f"已走: {row['total_moves']} 手")
        choice = self._ask("请选择对局编号（0 返回）: ")
        if choice == "0":
            return
        if not choice.isdigit() or not (1 <= int(choice) <= len(unfinished)):
            print("输入无效，请输入列表中的编号。")
            return
        row = unfinished[int(choice) - 1]
        player1 = self.players.get_player(row["player1_id"]) or Player(row["player1_id"], "未知玩家")
        player2 = self.players.get_player(row["player2_id"]) or Player(row["player2_id"], "未知玩家")
        moves = self.db.load_moves(row["game_id"])
        try:
            if row["game_type"] == "gomoku":
                game = GomokuGame.resume(player1, player2, self.db, self.config,
                                         row["game_id"], row["start_time"], moves)
            else:
                game = XiangqiGame.resume(player1, player2, self.db, self.config,
                                          row["game_id"], row["start_time"], moves)
        except ValueError as error:
            print(f"对局数据损坏，无法恢复：{error}")
            return
        print(f"已恢复对局，共 {len(moves)} 手。")
        result = game.run()
        self._after_game(game, result)

    def view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        print("\n=== 历史对局 ===")
        print(f"{'ID':>4} {'类型':<9} {'玩家一':<12} {'玩家二':<12} {'开始时间':<20} "
              f"{'结束时间':<20} {'手数':>4} {'结果':<12} {'状态'}")
        for row in games:
            if row["status"] == "finished":
                result = "平局" if not row["winner_id"] else f"{self._player_name(row['winner_id'])} 胜"
            else:
                result = "进行中"
            print(f"{row['game_id']:>4} {row['game_type']:<9} {self._player_name(row['player1_id']):<12} "
                  f"{self._player_name(row['player2_id']):<12} {format_time(row['start_time']):<20} "
                  f"{format_time(row['end_time']):<20} {row['total_moves']:>4} {result:<12} {row['status']}")
        choice = self._ask("输入对局ID查看详细走法（回车返回）: ")
        if not choice:
            return
        if not choice.isdigit():
            print("对局ID必须为数字。")
            return
        game = self.db.get_game(int(choice))
        if game is None:
            print("未找到该对局。")
            return
        print(f"走法序列: {game['move_sequence'] or '(无)'}")
        for log in self.db.get_operation_logs(game["game_id"]):
            print(f"  [{format_time(log['timestamp'])}] {log['operation_type']}: {log['detail']}")

    # ----- analysis center -----
    def analysis_center(self):
        while True:
            print("\n=== 数据分析中心 ===")
            print("1. 7 日对战频率排行（滑动窗口）")
            print("2. 胜率统计")
            print("3. 开局热力图与高频走法序列")
            print("4. 导出分析结果 (CSV)")
            print("0. 返回主菜单")
            choice = self._ask("请选择: ")
            if choice == "0":
                return
            if choice == "1":
                self._show_ranking()
            elif choice == "2":
                self._show_win_rate()
            elif choice == "3":
                self._show_heatmap()
            elif choice == "4":
                self._export()
            else:
                print("输入无效，请输入菜单中的数字选项。")

    def _choose_game_type(self, allow_all=False):
        prompt = "游戏类型 1=五子棋 2=中国象棋"
        if allow_all:
            prompt += " 0=全部"
        choice = self._ask(prompt + ": ")
        mapping = {"1": "gomoku", "2": "xiangqi"}
        if allow_all and choice == "0":
            return None, True
        if choice in mapping:
            return mapping[choice], True
        print("输入无效，请输入菜单中的数字选项。")
        return None, False

    def _show_ranking(self):
        ranking = self.analytics.get_frequency_ranking(7)
        if not ranking:
            print("最近 7 天没有对战记录。")
            return
        print("\n最近 7 天对战频率排行")
        for entry in ranking:
            print(f"第{entry['rank']:>3} 名  {entry['name']:<20} 对战 {entry['battleCount']} 场")

    def _show_win_rate(self):
        player_id = self._ask("请输入玩家ID: ").upper()
        player = self.players.get_player(player_id)
        if player is None:
            print("未找到该玩家ID。")
            return
        game_type, ok = self._choose_game_type(allow_all=True)
        if not ok:
            return
        print(f"\n{player.name} 总胜率: {self.analytics.get_win_rate(player.player_id, game_type):.2%}")
        period = self._ask("时间维度 1=周 2=月（回车跳过）: ")
        if period in ("1", "2"):
            period_type = "weekly" if period == "1" else "monthly"
            for row in self.analytics.get_win_rate_by_period(player.player_id, period_type, game_type):
                print(f"  {row['period']}: {row['wins']}/{row['totalGames']} 胜率 {row['winRate']:.2%}")
        levels = self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type)
        print("按对手等级:")
        for level, data in levels.items():
            print(f"  {level}: {data['wins']}/{data['totalGames']} 胜率 {data['winRate']:.2%}")

    def _show_heatmap(self):
        game_type, ok = self._choose_game_type()
        if not ok:
            return
        print()
        print(self.analytics.render_heatmap(game_type))
        patterns = self.analytics.get_move_sequence_patterns(game_type, top_n=10)
        print("\n高频走法序列 (Top 10):")
        if not patterns:
            print("  （暂无满足支持度的序列）")
        for sequence, support in patterns:
            print(f"  {sequence}  (支持度 {support})")

    def _export(self):
        print("导出类型: 1=7日排行 2=玩家胜率 3=高频序列 4=开局热力图")
        choice = self._ask("请选择: ")
        kinds = {"1": "ranking", "2": "win_rate", "3": "patterns", "4": "heatmap"}
        if choice not in kinds:
            print("输入无效，请输入菜单中的数字选项。")
            return
        kind = kinds[choice]
        game_type = None
        player_id = None
        if kind in ("patterns", "heatmap"):
            game_type, ok = self._choose_game_type()
            if not ok:
                return
        if kind == "win_rate":
            player_id = self._ask("请输入玩家ID: ").upper()
            game_type, ok = self._choose_game_type(allow_all=True)
            if not ok:
                return
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        default_path = os.path.join(DATA_DIR, "exports", f"{kind}_{stamp}.csv")
        path = self._ask(f"导出文件路径（回车使用 {default_path}）: ") or default_path
        try:
            result = self.analytics.export_csv(kind, path, game_type=game_type or "gomoku",
                                               player_id=player_id)
        except ValueError as error:
            print(f"导出失败：{error}")
            return
        print(f"已导出到 {result.filePath}（格式 {result.format}）")

    # ----- system configuration -----
    def system_configuration(self):
        while True:
            print("\n=== 系统配置 ===")
            print("1. 管理玩家档案")
            print("2. 切换棋盘显示风格（当前: " + self.config.get_display_style() + "）")
            print("3. 清空所有数据")
            print("0. 返回")
            choice = self._ask("请选择: ")
            if choice == "0":
                return
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._change_display_style()
            elif choice == "3":
                self._clear_all_data()
            else:
                print("输入无效，请输入菜单中的数字选项。")

    def _manage_players(self):
        while True:
            players = self.players.list_players()
            print("\n=== 玩家档案 ===")
            if not players:
                print("（暂无玩家）")
            for index, player in enumerate(players, start=1):
                marker = "*" if index <= self.config.get_max_player_profiles() else " "
                print(f"{marker}{player.player_id}  {player.name}")
            print("c. 创建玩家  d. 删除玩家  0. 返回")
            choice = self._ask("请选择: ").lower()
            if choice == "0":
                return
            if choice == "c":
                name = self._ask("请输入玩家名称: ")
                player = self.players.create_player(name)
                if player is None:
                    print("玩家名称不能为空或过长。")
                else:
                    print(f"已创建玩家 {player.name}，ID: {player.player_id}")
            elif choice == "d":
                player_id = self._ask("请输入要删除的玩家ID: ").upper()
                if self.players.delete_player(player_id):
                    print("玩家档案已删除。")
                else:
                    print("未找到该玩家ID。")
            else:
                print("输入无效，请输入菜单中的选项。")

    def _change_display_style(self):
        print("可选风格: " + " / ".join(VALID_DISPLAY_STYLES))
        style = self._ask("请输入风格名称: ").lower()
        if self.config.set_display_style(style):
            print(f"棋盘显示风格已切换为 {style}。")
        else:
            print("风格名称无效。")

    def _clear_all_data(self):
        answer = self._ask("此操作将删除所有对局与玩家数据，输入 YES 确认: ")
        if answer != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all()
        self.config.reset_to_defaults()
        print("所有数据已清空，系统已恢复默认设置。")
