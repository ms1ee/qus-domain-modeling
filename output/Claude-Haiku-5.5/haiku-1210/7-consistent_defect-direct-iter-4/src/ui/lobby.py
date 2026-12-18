"""Command line lobby: main menu, battle selection, history, analysis and system settings."""

import os
import time

from data.analytics import AnalyticsCenter
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import DATA_DIR, DISPLAY_STYLES, SESSION_CLEAN, SESSION_RUNNING

MAIN_MENU = [
    "Start New Battle",
    "Continue Battle",
    "View Historical Data",
    "Data Analysis Center",
    "Exit System",
]


def _format_time(timestamp):
    if not timestamp:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(timestamp))


class Lobby:
    """Main menu controller."""

    def __init__(self, db_manager, config_manager):
        self.db = db_manager
        self.config = config_manager
        self.players = PlayerManager(db_manager)
        self.analytics = AnalyticsCenter(db_manager)
        self.running = False

    # ----- input helpers -------------------------------------------------
    @staticmethod
    def _ask(prompt):
        """Returns the stripped input, or None when input ends (treated as exit/back)."""
        try:
            return input(prompt).strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return None

    def _player_name(self, player_id):
        player = self.players.get_player(player_id)
        return player.name if player else f"Deleted#{player_id}"

    # ----- main loop -----------------------------------------------------
    def run(self):
        self._recovery_notice()
        self.config.set_session_state(SESSION_RUNNING)
        self.running = True
        while self.running:
            self._print_main_menu()
            choice = self._ask("请选择功能 [1-5]: ")
            if choice is None:
                self.exit_system()
                break
            if choice == "1":
                self.start_new_battle()
            elif choice == "2":
                self.continue_battle()
            elif choice == "3":
                self.view_history()
            elif choice == "4":
                self.analysis_center()
            elif choice == "5":
                self.exit_system()
            else:
                print("输入无效，请输入 1 到 5 之间的数字。")

    def _print_main_menu(self):
        print()
        print("========== 棋类对战与数据统计系统 ==========")
        for index, label in enumerate(MAIN_MENU, start=1):
            print(f"  {index}. {label}")
        print("============================================")

    def _recovery_notice(self):
        if self.config.get_session_state() == SESSION_RUNNING:
            unfinished = self.db.get_unfinished_games()
            print("检测到上次未正常退出。")
            if unfinished:
                print(f"已为 {len(unfinished)} 个未完成对局保存了进度，可通过【继续对局】恢复。")

    def exit_system(self):
        self.config.set_session_state(SESSION_CLEAN)
        self.running = False
        print("感谢使用，再见！")

    # ----- player selection ----------------------------------------------
    def _select_player(self, title, exclude_id=None):
        while True:
            players = self.players.list_players()
            print(f"--- {title} ---")
            if not players:
                print("  （暂无玩家档案）")
            for index, player in enumerate(players, start=1):
                print(f"  {index}. {player.name} (ID {player.player_id})")
            print("  n. 新建玩家    0. 返回")
            choice = self._ask("请选择: ")
            if choice is None or choice == "0":
                return None
            if choice.lower() == "n":
                name = self._ask("请输入新玩家名称(1-20个可见字符): ")
                if name is None:
                    return None
                player = self.players.create_player(name)
                if player is None:
                    print("玩家名称无效或已存在。")
                    continue
                print(f"已创建玩家: {player.name} (ID {player.player_id})")
                if exclude_id is not None and player.player_id == exclude_id:
                    continue
                return player
            if choice.isdigit() and 1 <= int(choice) <= len(players):
                player = players[int(choice) - 1]
                if exclude_id is not None and player.player_id == exclude_id:
                    print("同一玩家不能同时参与对局，请选择其他玩家。")
                    continue
                return player
            print("输入无效，请重新选择。")

    # ----- battles -------------------------------------------------------
    def start_new_battle(self):
        print("--- 开始新对局 ---")
        print("  1. 五子棋")
        print("  2. 中国象棋")
        print("  3. 系统配置")
        print("  0. 返回")
        choice = self._ask("请选择: ")
        if choice is None or choice == "0":
            return
        if choice == "3":
            self.system_settings()
            return
        if choice == "1":
            game_class = GomokuGame
        elif choice == "2":
            game_class = XiangqiGame
        else:
            print("输入无效，请重新选择。")
            return
        player1 = self._select_player("选择玩家一（五子棋黑方 / 象棋红方，先手）")
        if player1 is None:
            return
        player2 = self._select_player("选择玩家二", exclude_id=player1.player_id)
        if player2 is None:
            return
        game = game_class(player1, player2, self.db, self.config)
        game.run()

    def continue_battle(self):
        records = self.db.get_unfinished_games()
        if not records:
            print("没有未完成的对局。")
            return
        print("--- 未完成对局 ---")
        for index, record in enumerate(records, start=1):
            game_name = "五子棋" if record["game_type"] == "gomoku" else "中国象棋"
            print(
                f"  {index}. [{game_name}] {self._player_name(record['player1_id'])} vs "
                f"{self._player_name(record['player2_id'])}  步数: {record['total_moves']}  "
                f"开始时间: {_format_time(record['start_time'])}"
            )
        print("  0. 返回")
        choice = self._ask("请选择要继续的对局: ")
        if choice is None or choice == "0":
            return
        if not (choice.isdigit() and 1 <= int(choice) <= len(records)):
            print("输入无效，请重新选择。")
            return
        record = records[int(choice) - 1]
        player1 = self.players.get_player(record["player1_id"])
        player2 = self.players.get_player(record["player2_id"])
        if player1 is None or player2 is None:
            print("玩家档案已被删除，无法恢复该对局。")
            return
        game_class = GomokuGame if record["game_type"] == "gomoku" else XiangqiGame
        try:
            game = game_class(
                player1, player2, self.db, self.config,
                game_id=record["game_id"], move_sequence=record["move_sequence"] or "",
            )
        except ValueError:
            print("对局数据损坏，无法恢复。")
            return
        print("对局已恢复。")
        game.run()

    # ----- history -------------------------------------------------------
    def view_history(self):
        games = self.db.get_all_games()
        if not games:
            print("暂无历史对局记录。")
            return
        print("--- 历史对局记录 ---")
        for game in games:
            game_name = "五子棋" if game["game_type"] == "gomoku" else "中国象棋"
            if game["winner_id"] is not None:
                result = f"胜者: {self._player_name(game['winner_id'])}"
            elif game["status"] == "finished":
                result = "平局/无胜者"
            else:
                result = "进行中"
            sequence = (game["move_sequence"] or "").split(",")
            key_moves = ",".join(move for move in sequence[:10] if move)
            print(f"ID {game['game_id']}  [{game_name}]  "
                  f"{self._player_name(game['player1_id'])} vs {self._player_name(game['player2_id'])}")
            print(f"    开始: {_format_time(game['start_time'])}  结束: {_format_time(game['end_time'])}")
            print(f"    总步数: {game['total_moves']}  结果: {result}  状态: {game['status']}")
            print(f"    关键走法(前10步): {key_moves or '-'}")

    # ----- analysis ------------------------------------------------------
    def analysis_center(self):
        while True:
            print("--- 数据分析中心 ---")
            print("  1. 7日活跃度排名（滑动窗口）")
            print("  2. 胜率统计")
            print("  3. 高频走法序列（序列模式挖掘）")
            print("  4. 开局热力图（五子棋）")
            print("  5. 导出分析结果为 CSV")
            print("  0. 返回")
            choice = self._ask("请选择: ")
            if choice is None or choice == "0":
                return
            if choice == "1":
                self._show_activity()
            elif choice == "2":
                self._show_win_rates()
            elif choice == "3":
                self._show_sequences()
            elif choice == "4":
                self._show_heatmap()
            elif choice == "5":
                self._export_csv()
            else:
                print("输入无效，请重新选择。")

    def _show_activity(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("最近7天内没有对战记录。")
            return
        print("最近7天对战频次排名:")
        for index, (name, count) in enumerate(ranking, start=1):
            print(f"  {index}. {name}: {count} 场")

    def _choose_game_type(self):
        print("  1. 全部  2. 五子棋  3. 中国象棋")
        choice = self._ask("请选择对局类型: ")
        if choice == "2":
            return "gomoku"
        if choice == "3":
            return "xiangqi"
        return None

    def _show_win_rates(self):
        players = self.players.list_players()
        if not players:
            print("暂无玩家档案。")
            return
        for index, player in enumerate(players, start=1):
            print(f"  {index}. {player.name}")
        choice = self._ask("请选择玩家编号: ")
        if not (choice and choice.isdigit() and 1 <= int(choice) <= len(players)):
            print("输入无效。")
            return
        player = players[int(choice) - 1]
        game_type = self._choose_game_type()
        rate = self.analytics.get_win_rate(player.player_id, game_type)
        print(f"{player.name} 总胜率: {rate:.2%}")
        print("按月统计:")
        for label, value, total in self.analytics.get_win_rate_by_period(player.player_id, "monthly", game_type):
            print(f"  {label}: {value:.2%} ({total} 场)")
        print("按对手等级统计:")
        levels = self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type)
        level_names = {"novice": "新手", "intermediate": "中级", "expert": "高手"}
        for level, (value, total) in levels.items():
            print(f"  {level_names[level]}: {value:.2%} ({total} 场)")

    def _show_sequences(self):
        print("选择对局类型（高频走法仅对已完成对局统计）:")
        print("  1. 五子棋  2. 中国象棋")
        choice = self._ask("请选择: ")
        game_type = "xiangqi" if choice == "2" else "gomoku"
        support_text = self._ask("最小支持度(默认2): ")
        min_support = int(support_text) if support_text and support_text.isdigit() else 2
        patterns = self.analytics.get_frequent_sequences(game_type, min_support=max(1, min_support))
        if not patterns:
            print("未发现满足条件的高频走法序列。")
            return
        print("高频走法序列 (序列 : 支持度):")
        for pattern, support in patterns[:30]:
            print(f"  {' -> '.join(pattern)} : {support}")

    def _show_heatmap(self):
        counts = self.analytics.get_opening_heatmap("gomoku")
        print(self.analytics.render_heatmap(counts))

    def _export_csv(self):
        default_path = os.path.join(DATA_DIR, "analysis_report.csv")
        path = self._ask(f"导出路径(默认 {default_path}): ")
        if path is None:
            return
        if not path:
            path = default_path
        try:
            self.analytics.export_report_csv(path)
            print(f"分析结果已导出到: {path}")
        except OSError as error:
            print(f"导出失败: {error}")

    # ----- system settings -----------------------------------------------
    def system_settings(self):
        while True:
            print("--- 系统配置 ---")
            print("  1. 新建玩家档案")
            print("  2. 删除玩家档案")
            print("  3. 查看玩家列表")
            print("  4. 切换棋盘显示模式")
            print("  5. 清空所有系统数据")
            print("  0. 返回")
            choice = self._ask("请选择: ")
            if choice is None or choice == "0":
                return
            if choice == "1":
                name = self._ask("请输入玩家名称: ")
                if name is None:
                    return
                player = self.players.create_player(name)
                if player is None:
                    print("玩家名称无效或已存在。")
                else:
                    print(f"已创建玩家: {player.name} (ID {player.player_id})")
            elif choice == "2":
                self._delete_player()
            elif choice == "3":
                players = self.players.list_players()
                if not players:
                    print("暂无玩家档案。")
                for player in players:
                    print(f"  ID {player.player_id}: {player.name}")
            elif choice == "4":
                self._change_display_style()
            elif choice == "5":
                self._clear_all_data()
            else:
                print("输入无效，请重新选择。")

    def _delete_player(self):
        players = self.players.list_players()
        if not players:
            print("暂无玩家档案。")
            return
        for index, player in enumerate(players, start=1):
            print(f"  {index}. {player.name} (ID {player.player_id})")
        choice = self._ask("请选择要删除的玩家编号(0返回): ")
        if not (choice and choice.isdigit() and 1 <= int(choice) <= len(players)):
            if choice != "0":
                print("输入无效。")
            return
        player = players[int(choice) - 1]
        confirm = self._ask(f"确认删除玩家 {player.name}？(y/N): ")
        if confirm and confirm.lower() == "y":
            self.players.delete_player(player.player_id)
            print("玩家档案已删除（历史对局记录保留）。")

    def _change_display_style(self):
        current = self.config.get_display_style()
        print(f"当前显示模式: {current}")
        print("  1. compact（紧凑）  2. standard（标准）  3. expanded（扩展）  0. 返回")
        choice = self._ask("请选择: ")
        mapping = {"1": "compact", "2": "standard", "3": "expanded"}
        if choice in mapping and mapping[choice] in DISPLAY_STYLES:
            self.config.set_display_style(mapping[choice])
            print(f"显示模式已切换为: {mapping[choice]}")
        elif choice != "0":
            print("输入无效。")

    def _clear_all_data(self):
        confirm = self._ask("此操作将清空所有对局与玩家数据，输入 YES 确认: ")
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset_to_defaults()
        print("系统数据已清空，配置已恢复默认状态。")
