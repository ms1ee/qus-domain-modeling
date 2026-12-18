"""Command line application: main menu and orchestration of all modules."""

import os
import time

from data.analytics import AnalyticsCenter
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import Player, PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import BOARD_STYLES, ConfigManager

PROJECT_DIR = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
DATA_DIR = os.path.join(PROJECT_DIR, "data")
DB_PATH = os.path.join(DATA_DIR, "boardgame.db")
CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
DEFAULT_EXPORT_PATH = os.path.join(DATA_DIR, "analysis_export.csv")

GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}


def _fmt_ts(ts):
    if ts is None:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))


class BoardGameApp:
    """Top-level controller for the command line application."""

    def __init__(self, db_path=DB_PATH, config_path=CONFIG_PATH):
        if db_path != ":memory:":
            os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        self.db = DatabaseManager(db_path)
        self.config = ConfigManager()
        self.config_path = config_path
        self.config.load(config_path)
        self.player_manager = PlayerManager(self.db, self.config.get_max_players())
        self.analytics = AnalyticsCenter(self.db)

    # ------------------------------------------------------------------
    # main loop
    # ------------------------------------------------------------------
    def run(self):
        print("=" * 56)
        print("  棋类对战与数据统计系统 (Board Game Battle & Analytics)")
        print("=" * 56)
        self._report_unfinished()
        try:
            while True:
                choice = self._read_main_menu_choice()
                if choice == 1:
                    self.start_new_battle()
                elif choice == 2:
                    self.continue_battle()
                elif choice == 3:
                    self.view_history()
                elif choice == 4:
                    self.analysis_center()
                else:
                    print("感谢使用，再见！")
                    break
        except (KeyboardInterrupt, EOFError):
            print("\n检测到退出信号，正在保存数据并退出...")
        finally:
            self._shutdown()

    def _shutdown(self):
        self.config.save(self.config_path)
        self.db.close()

    def _print_main_menu(self):
        print("\n==================== 主菜单 ====================")
        print("1. 开始新对局 (Start New Battle)")
        print("2. 继续对局 (Continue Battle)")
        print("3. 查看历史数据 (View Historical Data)")
        print("4. 数据分析中心 (Data Analysis Center)")
        print("5. 退出系统 (Exit System)")
        print("================================================")

    def _read_main_menu_choice(self):
        self._print_main_menu()
        while True:
            text = input("请输入功能编号 (1-5): ").strip()
            if text.isdigit() and 1 <= int(text) <= 5:
                return int(text)
            print("输入无效：请输入 1 到 5 之间的数字。")

    def _report_unfinished(self):
        unfinished = self.db.get_unfinished_games()
        if unfinished:
            print("检测到 %d 场未完成的对局，可通过【2. 继续对局】恢复。" % len(unfinished))

    # ------------------------------------------------------------------
    # player helpers
    # ------------------------------------------------------------------
    def _player_or_placeholder(self, player_id):
        player = self.player_manager.get_player(player_id)
        if player is None:
            player = Player(player_id, player_id)
        return player

    def _create_player_interactive(self):
        name = input("请输入玩家昵称(1-20 个字符): ").strip()
        player = self.player_manager.create_player(name)
        if player is None:
            print("创建失败：昵称为空、超过长度限制或玩家数量已达上限。")
        else:
            print("创建成功：%s (%s)" % (player.name, player.player_id))
        return player

    def _select_player(self, title, exclude=None, allow_create=True):
        while True:
            players = self.player_manager.list_players()
            print("\n%s" % title)
            if not players:
                print("  (暂无玩家)")
            for index, player in enumerate(players, 1):
                print("  %d. %s (%s)" % (index, player.name, player.player_id))
            options = "  n. 新建玩家    " if allow_create else "  "
            print(options + "b. 返回")
            text = input("请输入编号或玩家ID: ").strip()
            if text.lower() == "b":
                return None
            if text.lower() == "n" and allow_create:
                created = self._create_player_interactive()
                if created is not None and created.player_id != exclude:
                    return created
                continue
            chosen = None
            if text.isdigit() and 1 <= int(text) <= len(players):
                chosen = players[int(text) - 1]
            else:
                for player in players:
                    if player.player_id.lower() == text.lower():
                        chosen = player
                        break
            if chosen is None:
                print("输入无效：请输入列表中的编号或玩家ID。")
                continue
            if exclude is not None and chosen.player_id == exclude:
                print("同一玩家不能同时作为双方，请重新选择。")
                continue
            return chosen

    def _select_two_players(self):
        first = self._select_player("请选择玩家一（先手/红方/黑棋）")
        if first is None:
            return None
        second = self._select_player("请选择玩家二（后手/黑方/白棋）", exclude=first.player_id)
        if second is None:
            return None
        return first, second

    # ------------------------------------------------------------------
    # game flows
    # ------------------------------------------------------------------
    def _run_game(self, game):
        try:
            game.run()
        except (KeyboardInterrupt, EOFError):
            game.suspend()
            raise

    def start_new_battle(self):
        game_type = None
        while game_type is None:
            print("\n==================== 开始新对局 ====================")
            print("1. 五子棋 (Gomoku)")
            print("2. 中国象棋 (Chinese Chess)")
            print("3. 系统配置 (System Configuration)")
            print("0. 返回主菜单")
            choice = input("请选择: ").strip()
            if choice == "0":
                return
            if choice == "3":
                self.system_configuration()
                continue
            if choice == "1":
                game_type = "gomoku"
            elif choice == "2":
                game_type = "xiangqi"
            else:
                print("输入无效：请输入 0-3 之间的数字。")
        pair = self._select_two_players()
        if pair is None:
            return
        player1, player2 = pair
        if game_type == "gomoku":
            game = GomokuGame(player1, player2, self.db, self.config)
        else:
            game = XiangqiGame(player1, player2, self.db, self.config)
        self._run_game(game)

    def continue_battle(self):
        unfinished = self.db.get_unfinished_games()
        if not unfinished:
            print("当前没有未完成的对局。")
            return
        print("\n==================== 未完成对局 ====================")
        for index, record in enumerate(unfinished, 1):
            p1 = self._player_or_placeholder(record["player1_id"]).name
            p2 = self._player_or_placeholder(record["player2_id"]).name
            print("%d. [#%d] %s  %s vs %s  开始于 %s  已走 %d 手" % (
                index, record["battle_id"], GAME_NAMES.get(record["game_type"], record["game_type"]),
                p1, p2, _fmt_ts(record["start_time"]), record["total_moves"]))
        print("b. 返回")
        while True:
            text = input("请选择要继续的对局编号: ").strip()
            if text.lower() == "b":
                return
            if text.isdigit() and 1 <= int(text) <= len(unfinished):
                record = unfinished[int(text) - 1]
                break
            print("输入无效：请输入列表中的编号。")
        player1 = self._player_or_placeholder(record["player1_id"])
        player2 = self._player_or_placeholder(record["player2_id"])
        tokens = record["move_sequence"].split()
        if record["game_type"] == "gomoku":
            game = GomokuGame(player1, player2, self.db, self.config)
        else:
            game = XiangqiGame(player1, player2, self.db, self.config)
        try:
            game.resume(record["battle_id"], tokens, record["start_time"])
        except ValueError as exc:
            print("恢复失败：%s" % exc)
            return
        print("对局已恢复，共 %d 手。" % len(tokens))
        self._run_game(game)

    # ------------------------------------------------------------------
    # history
    # ------------------------------------------------------------------
    def view_history(self):
        battles = self.db.list_battles()
        if not battles:
            print("暂无历史对局记录。")
            return
        names = {p.player_id: p.name for p in self.player_manager.list_players()}
        print("\n==================== 历史对局记录 ====================")
        for record in battles:
            p1 = names.get(record["player1_id"], record["player1_id"])
            p2 = names.get(record["player2_id"], record["player2_id"])
            winner = names.get(record["winner_id"], record["winner_id"]) if record["winner_id"] else "-"
            key_moves = " ".join(record["move_sequence"].split()[:6]) or "-"
            print("ID: %d | 类型: %s | 玩家: %s vs %s" % (
                record["battle_id"], GAME_NAMES.get(record["game_type"], record["game_type"]), p1, p2))
            print("    开始: %s | 结束: %s | 总步数: %d" % (
                _fmt_ts(record["start_time"]), _fmt_ts(record["end_time"]), record["total_moves"]))
            print("    结果: %s | 状态: %s | 关键走法: %s" % (winner, record["status"], key_moves))
        print("共 %d 场对局。" % len(battles))

    # ------------------------------------------------------------------
    # analysis center
    # ------------------------------------------------------------------
    def analysis_center(self):
        while True:
            print("\n==================== 数据分析中心 ====================")
            print("1. 7日对局频率排行 (Activity Ranking)")
            print("2. 胜率统计 (Win Rate)")
            print("3. 开局热力图与高频走法 (Opening Heatmap)")
            print("4. 导出分析结果 CSV (Export)")
            print("0. 返回主菜单")
            choice = input("请选择: ").strip()
            if choice == "0":
                return
            if choice == "1":
                self._show_activity_ranking()
            elif choice == "2":
                self._show_win_rate()
            elif choice == "3":
                self._show_heatmap()
            elif choice == "4":
                self._export_analysis()
            else:
                print("输入无效：请输入 0-4 之间的数字。")

    def _show_activity_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("最近 7 天没有对局记录。")
            return
        print("排名 | 玩家 | 近7日对局数")
        for rank, (name, count) in enumerate(ranking, 1):
            print("%4d | %s | %d" % (rank, name, count))

    def _pick_game_type(self):
        print("1. 五子棋  2. 中国象棋  0. 全部/返回")
        text = input("请选择游戏类型: ").strip()
        if text == "1":
            return "gomoku"
        if text == "2":
            return "xiangqi"
        return None

    def _show_win_rate(self):
        player = self._select_player("请选择要统计的玩家", allow_create=False)
        if player is None:
            return
        print("\n玩家 %s 胜率统计:" % player.name)
        print("  总胜率: %.2f%%" % (self.analytics.get_win_rate(player.player_id) * 100))
        for game_type in ("gomoku", "xiangqi"):
            rate = self.analytics.get_win_rate(player.player_id, game_type)
            print("  %s胜率: %.2f%%" % (GAME_NAMES[game_type], rate * 100))
        for period in ("weekly", "monthly"):
            label = "周" if period == "weekly" else "月"
            stats = self.analytics.get_win_rate_statistics(player.player_id, period)
            print("  按%s统计:" % label)
            for row in stats:
                print("    %s: %d/%d (%.2f%%)" % (
                    row["period"], row["wins"], row["totalGames"], row["winRate"] * 100))
        print("  按对手等级统计:")
        for row in self.analytics.get_win_rate_by_opponent_level(player.player_id):
            print("    等级 %d: %d/%d (%.2f%%)" % (
                row["opponentLevel"], row["wins"], row["totalGames"], row["winRate"] * 100))

    def _show_heatmap(self):
        game_type = self._pick_game_type()
        if game_type is None:
            return
        depth_text = input("统计前几手 (默认 6): ").strip()
        depth = int(depth_text) if depth_text.isdigit() and int(depth_text) > 0 else 6
        print(self.analytics.get_opening_heatmap(game_type, depth))
        for length in (2, 3):
            patterns = self.analytics.mine_frequent_sequences(game_type, length=length)
            print("\n高频走法序列 (长度 %d):" % length)
            if not patterns:
                print("  暂无满足支持度阈值的序列。")
            for sequence, support in patterns:
                print("  %s  (支持度 %d 局)" % (sequence, support))

    def _export_analysis(self):
        path = input("导出路径 (默认 %s): " % DEFAULT_EXPORT_PATH).strip() or DEFAULT_EXPORT_PATH
        try:
            result = self.analytics.export_analysis_csv(path)
        except OSError as exc:
            print("导出失败：%s" % exc)
            return
        print("分析结果已导出至: %s" % result)

    # ------------------------------------------------------------------
    # system configuration
    # ------------------------------------------------------------------
    def system_configuration(self):
        while True:
            print("\n==================== 系统配置 ====================")
            print("当前棋盘显示样式: %s" % STYLE_NAMES.get(self.config.get_board_display_style()))
            print("1. 玩家管理")
            print("2. 切换棋盘显示样式")
            print("3. 清空所有数据并恢复默认状态")
            print("0. 返回")
            choice = input("请选择: ").strip()
            if choice == "0":
                return
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._switch_board_style()
            elif choice == "3":
                self._clear_all_data()
            else:
                print("输入无效：请输入 0-3 之间的数字。")

    def _manage_players(self):
        while True:
            players = self.player_manager.list_players()
            print("\n---------- 玩家管理 ----------")
            for player in players:
                print("  %s  %s (等级 %d)" % (player.player_id, player.name, player.level))
            if not players:
                print("  (暂无玩家)")
            print("1. 新建玩家  2. 删除玩家  0. 返回")
            choice = input("请选择: ").strip()
            if choice == "0":
                return
            if choice == "1":
                self._create_player_interactive()
            elif choice == "2":
                pid = input("请输入要删除的玩家ID: ").strip()
                if self.player_manager.delete_player(pid):
                    print("玩家 %s 已删除。" % pid)
                else:
                    print("未找到玩家 %s。" % pid)
            else:
                print("输入无效。")

    def _switch_board_style(self):
        print("1. 紧凑 (compact)  2. 标准 (standard)  3. 扩展 (expanded)")
        mapping = {"1": "compact", "2": "standard", "3": "expanded"}
        choice = input("请选择显示样式: ").strip()
        if choice in mapping and self.config.set_board_display_style(mapping[choice]):
            print("棋盘显示样式已切换为: %s" % STYLE_NAMES[mapping[choice]])
            self.config.save(self.config_path)
        else:
            print("输入无效，可选样式: %s" % ", ".join(BOARD_STYLES))

    def _clear_all_data(self):
        confirm = input("该操作将删除全部玩家与对局数据，输入 YES 确认: ").strip()
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all()
        self.config.reset_to_defaults()
        self.player_manager.max_players = self.config.get_max_players()
        self.config.save(self.config_path)
        print("所有数据已清空，系统已恢复默认状态。")
