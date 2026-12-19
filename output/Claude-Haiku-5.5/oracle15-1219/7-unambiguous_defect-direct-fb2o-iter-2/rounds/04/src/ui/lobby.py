"""Command line lobby: main menu, battle selection, history, analysis and settings."""

import os
import time

from game.gomoku import GomokuGame
from game.xiangqi import XiangqiGame
from utils.config import DATA_DIR, BOARD_STYLES

GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_NAMES = {"compact": "紧凑 compact", "standard": "标准 standard", "expanded": "扩展 expanded"}


def _fmt_time(timestamp):
    if not timestamp:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(timestamp))


class Lobby:
    """Top-level menu controller."""

    def __init__(self, db_manager, config_manager, player_manager, analytics_center):
        self.db = db_manager
        self.config = config_manager
        self.player_manager = player_manager
        self.analytics = analytics_center

    # ----- generic input helpers -----
    def _read_choice(self, prompt, options):
        while True:
            raw = input(prompt).strip()
            if raw in options:
                return raw
            if raw == "":
                print("输入不能为空，请重新输入。")
            elif raw.isdigit():
                print(f"选项超出范围，请输入 {options[0]}-{options[-1]} 之间的数字。")
            else:
                print("输入无效，请输入数字选项。")

    @staticmethod
    def _confirm(prompt):
        return input(prompt).strip().lower() in ("y", "yes")

    def _player_names(self):
        return {p["player_id"]: p["name"] for p in self.db.get_players()}

    # ----- main flow -----
    def run(self):
        print("=" * 56)
        print("  棋类对战与数据统计系统 / Board Game Battle & Statistics System")
        print("=" * 56)
        self._report_unfinished_games()
        while True:
            self._print_main_menu()
            choice = self._read_choice("请选择 / Select [1-5]: ", ["1", "2", "3", "4", "5"])
            if choice == "1":
                self.start_new_battle()
            elif choice == "2":
                self.continue_battle()
            elif choice == "3":
                self.view_history()
            elif choice == "4":
                self.analysis_center()
            elif choice == "5":
                if self._confirm("确认退出系统? (y/n): "):
                    print("感谢使用，再见！")
                    return

    def _report_unfinished_games(self):
        ongoing = self.db.get_ongoing_games()
        if ongoing:
            print(f"检测到 {len(ongoing)} 场未完成的对局（已缓存至最近一次检查点），"
                  f"可通过'继续对局'恢复。")

    @staticmethod
    def _print_main_menu():
        print("\n----------------- 主菜单 Main Menu -----------------")
        print("1. Start New Battle / 开始新对局")
        print("2. Continue Battle / 继续对局")
        print("3. View Historical Data / 查看历史数据")
        print("4. Data Analysis Center / 数据分析中心")
        print("5. Exit System / 退出系统")

    # ----- battles -----
    def start_new_battle(self):
        print("\n1. 五子棋 Gomoku")
        print("2. 中国象棋 Chinese Chess")
        print("3. 系统配置 System Settings")
        print("0. 返回 Back")
        choice = self._read_choice("请选择 / Select: ", ["0", "1", "2", "3"])
        if choice == "0":
            return
        if choice == "3":
            self.system_settings()
            return
        game_type = "gomoku" if choice == "1" else "xiangqi"
        player1 = self._select_player("选择第一位玩家（五子棋黑子 / 象棋红方）")
        if player1 is None:
            return
        player2 = self._select_player("选择第二位玩家（五子棋白子 / 象棋黑方）",
                                      exclude_id=player1.player_id)
        if player2 is None:
            return
        game = self._build_game(game_type, player1, player2)
        game.run()

    def _build_game(self, game_type, player1, player2):
        if game_type == "gomoku":
            return GomokuGame(player1, player2, self.db, self.config)
        return XiangqiGame(player1, player2, self.db, self.config)

    def _select_player(self, title, exclude_id=None):
        while True:
            print(f"\n{title}")
            players = self.player_manager.list_players()
            if not players:
                print("  （暂无玩家）")
            for player in players:
                print(f"  {player.player_id}. {player.name}")
            print("输入玩家编号选择；N 新建玩家；0 返回")
            raw = input("请输入: ").strip()
            if raw == "0":
                return None
            if raw.upper() == "N":
                name = input("请输入玩家名称(1-12个字符): ").strip()
                player = self.player_manager.create_player(name)
                if player is None:
                    print("创建失败：名称无效、重复或已达玩家数量上限。")
                    continue
                print(f"已创建玩家 {player.name} (编号 {player.player_id})")
                return player
            if raw.isdigit():
                player = self.player_manager.get_player(int(raw))
                if player is None:
                    print("不存在该编号的玩家，请重新选择。")
                    continue
                if exclude_id is not None and player.player_id == exclude_id:
                    print("两位玩家不能相同，请重新选择。")
                    continue
                return player
            print("输入无效，请输入玩家编号、N 或 0。")

    def continue_battle(self):
        games = self.db.get_ongoing_games()
        if not games:
            print("暂无未完成的对局。")
            return
        names = self._player_names()
        print("\n未完成的对局 / Unfinished battles:")
        for index, game in enumerate(games, 1):
            print(f"{index}. #{game['game_id']} {GAME_NAMES.get(game['game_type'], game['game_type'])}"
                  f"  {names.get(game['player1_id'], '?')} vs {names.get(game['player2_id'], '?')}"
                  f"  步数 {game['total_moves']}  开始 {_fmt_time(game['start_time'])}")
        raw = self._read_choice(f"选择对局序号 (0-{len(games)}，0 返回): ",
                                [str(i) for i in range(0, len(games) + 1)])
        if raw == "0":
            return
        record = games[int(raw) - 1]
        player1 = self.player_manager.get_player(record["player1_id"])
        player2 = self.player_manager.get_player(record["player2_id"])
        if player1 is None or player2 is None:
            print("对局玩家数据缺失，无法恢复该对局。")
            return
        game = self._build_game(record["game_type"], player1, player2)
        try:
            game.resume(record["game_id"])
        except ValueError as error:
            print(f"恢复失败：{error}")
            return
        print(f"已恢复对局 #{record['game_id']}，共 {record['total_moves']} 步。")
        game.run()

    # ----- history -----
    def view_history(self):
        games = self.db.get_finished_games()
        if not games:
            print("暂无历史对局记录。")
            return
        names = self._player_names()
        print(f"\n{'ID':<6}{'类型':<10}{'玩家1':<12}{'玩家2':<12}"
              f"{'开始时间':<18}{'结束时间':<18}{'步数':<6}胜者")
        for game in games:
            winner = names.get(game["winner_id"], "-") if game["winner_id"] else "平局"
            print(f"{game['game_id']:<6}{GAME_NAMES.get(game['game_type'], '?'):<10}"
                  f"{names.get(game['player1_id'], '?'):<12}{names.get(game['player2_id'], '?'):<12}"
                  f"{_fmt_time(game['start_time']):<18}{_fmt_time(game['end_time']):<18}"
                  f"{game['total_moves']:<6}{winner}")
        raw = input("输入对局 ID 查看完整走法（回车返回）: ").strip()
        if raw.isdigit():
            match = next((g for g in games if g["game_id"] == int(raw)), None)
            if match is None:
                print("未找到该对局。")
            else:
                print(f"走法序列: {match['move_sequence'] or '（无）'}")

    # ----- analysis -----
    def analysis_center(self):
        while True:
            print("\n----------- 数据分析中心 Data Analysis Center -----------")
            print("1. 7日对战频率排行 / 7-day battle frequency ranking")
            print("2. 胜率统计 / Win rate statistics")
            print("3. 开局热力图与序列模式 / Opening heatmap & sequence patterns")
            print("4. 导出CSV / Export CSV")
            print("0. 返回 Back")
            choice = self._read_choice("请选择 / Select: ", ["0", "1", "2", "3", "4"])
            if choice == "0":
                return
            if choice == "1":
                self._show_ranking()
            elif choice == "2":
                self._show_win_rate()
            elif choice == "3":
                self._show_openings()
            elif choice == "4":
                self._export_menu()

    def _show_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("最近7天暂无对战记录。")
            return
        print(f"\n{'排名':<6}{'玩家':<16}对战次数")
        for index, (name, count) in enumerate(ranking, 1):
            print(f"{index:<6}{name:<16}{count}")

    def _choose_game_type(self):
        """Returns None for all games, a game type string, or 'back'."""
        print("1. 全部 All  2. 五子棋 Gomoku  3. 中国象棋 Chinese Chess  0. 返回")
        choice = self._read_choice("请选择类型 / Select: ", ["0", "1", "2", "3"])
        if choice == "0":
            return "back"
        return {"1": None, "2": "gomoku", "3": "xiangqi"}[choice]

    def _input_player_id(self):
        raw = input("请输入玩家编号: ").strip()
        if not raw.isdigit():
            print("玩家编号必须为数字。")
            return None
        player = self.player_manager.get_player(int(raw))
        if player is None:
            print("玩家不存在。")
            return None
        return player

    def _show_win_rate(self):
        player = self._input_player_id()
        if player is None:
            return
        game_type = self._choose_game_type()
        if game_type == "back":
            return
        rate = self.analytics.get_win_rate(player.player_id, game_type)
        print(f"\n{player.name} 总胜率: {rate:.2%}")
        for period in ("weekly", "monthly"):
            data = self.analytics.get_win_rate_by_period(player.player_id, period, game_type)
            label = "按周 weekly" if period == "weekly" else "按月 monthly"
            print(f"  {label}:")
            if not data:
                print("    （无数据）")
            for key, value in data.items():
                print(f"    {key}: {value:.2%}")
        levels = self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type)
        print("  按对手水平 by opponent level:")
        for level in ("high", "medium", "low"):
            print(f"    {level}: {levels[level]:.2%}")

    def _show_openings(self):
        game_type = self._choose_game_type()
        if game_type == "back":
            return
        game_type = game_type or "gomoku"
        counts = self.analytics.get_opening_heatmap(game_type, opening_moves=5)
        print(self.analytics.render_heatmap(game_type, counts))
        patterns = self.analytics.mine_sequence_patterns(game_type=game_type)
        print(f"\n高频开局序列 / Frequent opening sequences ({GAME_NAMES[game_type]}):")
        if not patterns:
            print("  （暂无满足支持度的序列）")
        for pattern, support in patterns:
            print(f"  {' -> '.join(pattern)}  (support={support})")

    def _export_menu(self):
        export_dir = os.path.join(DATA_DIR, "exports")
        stamp = time.strftime("%Y%m%d_%H%M%S")
        print("1. 活跃度排行 CSV  2. 胜率统计 CSV  3. 开局序列 CSV  0. 返回")
        choice = self._read_choice("请选择 / Select: ", ["0", "1", "2", "3"])
        if choice == "0":
            return
        if choice == "1":
            path = os.path.join(export_dir, f"activity_ranking_{stamp}.csv")
            self.analytics.export_activity_ranking_csv(path, 7)
        elif choice == "2":
            path = os.path.join(export_dir, f"win_rate_{stamp}.csv")
            self.analytics.export_win_rate_csv(path)
        else:
            path = os.path.join(export_dir, f"opening_patterns_{stamp}.csv")
            self.analytics.export_patterns_csv(path, "gomoku")
        print(f"已导出至: {path}")

    # ----- system settings -----
    def system_settings(self):
        while True:
            print("\n----------- 系统配置 System Settings -----------")
            print(f"当前棋盘样式 / Board style: {STYLE_NAMES.get(self.config.get_board_style())}")
            print("1. 玩家管理 / Player management")
            print("2. 切换棋盘样式 / Switch board style")
            print("3. 清空所有数据 / Clear all data")
            print("0. 返回 Back")
            choice = self._read_choice("请选择 / Select: ", ["0", "1", "2", "3"])
            if choice == "0":
                return
            if choice == "1":
                self.manage_players()
            elif choice == "2":
                self.change_board_style()
            elif choice == "3":
                self.clear_all_data()

    def manage_players(self):
        while True:
            print("\n----------- 玩家管理 Player Management -----------")
            players = self.player_manager.list_players()
            if not players:
                print("  （暂无玩家）")
            for player in players:
                print(f"  {player.player_id}. {player.name}")
            print(f"已有 {len(players)} / 上限 {self.player_manager.max_players} 名玩家")
            print("1. 新建玩家  2. 删除玩家  0. 返回")
            choice = self._read_choice("请选择 / Select: ", ["0", "1", "2"])
            if choice == "0":
                return
            if choice == "1":
                name = input("请输入玩家名称(1-12个字符): ").strip()
                player = self.player_manager.create_player(name)
                if player is None:
                    print("创建失败：名称无效、重复或已达玩家数量上限。")
                else:
                    print(f"已创建玩家 {player.name} (编号 {player.player_id})")
            else:
                raw = input("请输入要删除的玩家编号: ").strip()
                if not raw.isdigit():
                    print("玩家编号必须为数字。")
                    continue
                if self.player_manager.delete_player(int(raw)):
                    print("玩家已删除。")
                else:
                    print("删除失败：玩家不存在或正在参与未完成的对局。")

    def change_board_style(self):
        print("1. compact 紧凑  2. standard 标准  3. expanded 扩展  0. 返回")
        choice = self._read_choice("请选择 / Select: ", ["0", "1", "2", "3"])
        if choice == "0":
            return
        style = BOARD_STYLES[int(choice) - 1]
        if self.config.set_board_style(style):
            print(f"棋盘样式已切换为 {STYLE_NAMES[style]}")

    def clear_all_data(self):
        print("警告：此操作将删除所有玩家与对局记录，并恢复默认设置。")
        if input("请输入 YES 确认清空: ").strip() != "YES":
            print("已取消。")
            return
        self.db.clear_all_data()
        self.config.reset_to_defaults()
        print("所有数据已清空，系统已恢复默认状态。")
