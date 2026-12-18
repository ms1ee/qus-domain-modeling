"""Interactive console application: main menu, lobby, system configuration."""
import os
from datetime import datetime

from data.analytics import AnalyticsCenter, render_heatmap
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import MAX_PLAYERS, PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import BOARD_STYLES, ConfigManager

GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_LABELS = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
MENU_ITEMS = ("开始新对局", "继续对局", "查看历史数据", "数据分析中心", "退出系统")
STYLE_LABELS = {"compact": "紧凑模式", "standard": "标准模式", "expanded": "扩展模式"}
LEVEL_LABELS = {"strong": "强", "medium": "中", "weak": "弱"}


def _format_time(timestamp):
    if not timestamp:
        return "-"
    return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S")


class App:
    def __init__(self, config_manager=None, db_manager=None):
        self.config = config_manager or ConfigManager()
        self.db = db_manager or DatabaseManager(self.config.db_path)
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)

    # ---- entry
    def run(self):
        print("=" * 44)
        print("        棋类对战与数据统计系统")
        print("=" * 44)
        if self.config.load_unfinished_game():
            print("提示：检测到未完成的对局，可通过“继续对局”恢复。")
        try:
            while True:
                self._print_menu()
                choice = self._read_choice(1, len(MENU_ITEMS))
                if choice is None or choice == 5:
                    break
                if choice == 1:
                    self._start_new_battle()
                elif choice == 2:
                    self._continue_battle()
                elif choice == 3:
                    self._view_history()
                elif choice == 4:
                    self._analysis_center()
        except KeyboardInterrupt:
            print()
        finally:
            self.db.close()
        print("感谢使用，再见！")

    def _print_menu(self):
        print("\n========== 主菜单 ==========")
        for index, item in enumerate(MENU_ITEMS, 1):
            print("%d. %s" % (index, item))

    def _read_choice(self, low, high):
        while True:
            try:
                raw = input("请输入选项（%d-%d）: " % (low, high)).strip()
            except EOFError:
                return None
            if raw.isdigit() and low <= int(raw) <= high:
                return int(raw)
            print("输入无效，请输入 %d 到 %d 之间的数字。" % (low, high))

    # ---- player selection
    def _select_player(self, title, exclude_id=None):
        while True:
            players = [p for p in self.players.list_players() if p.player_id != exclude_id]
            print("\n%s" % title)
            if not players:
                print("  （暂无可用玩家）")
            for player in players:
                print("  %d. %s" % (player.player_id, player.name))
            print("  n. 新建玩家    0. 取消")
            raw = input("请输入玩家编号: ").strip().lower()
            if raw == "0":
                return None
            if raw == "n":
                created = self._create_player_interactive()
                if created is not None:
                    return created
                continue
            if raw.isdigit():
                for player in players:
                    if player.player_id == int(raw):
                        return player
            print("输入无效，请输入列表中的玩家编号。")

    def _create_player_interactive(self):
        if len(self.players.list_players()) >= MAX_PLAYERS:
            print("玩家数量已达上限（%d 人）。" % MAX_PLAYERS)
            return None
        name = input("请输入新玩家名称（1-20 个字符）: ").strip()
        if not name:
            print("名称不能为空。")
            return None
        player = self.players.create_player(name)
        if player is None:
            print("创建失败：名称已存在或格式不合法。")
            return None
        print("已创建玩家：%s（编号 %d）" % (player.name, player.player_id))
        return player

    # ---- battles
    def _start_new_battle(self):
        print("\n请选择游戏类型：1. 五子棋  2. 中国象棋  3. 系统配置  0. 返回")
        choice = self._read_choice(0, 3)
        if choice in (None, 0):
            return
        if choice == 3:
            self._system_config()
            return
        game_type = "gomoku" if choice == 1 else "xiangqi"
        if self.config.load_unfinished_game():
            answer = input("已有未完成的对局，开始新对局将放弃它，是否继续？(y/n): ").strip().lower()
            if answer not in ("y", "yes", "是"):
                return
            self._abandon_unfinished()
        player1 = self._select_player("请选择玩家一（先手；五子棋为黑方，象棋为红方）")
        if player1 is None:
            return
        player2 = self._select_player("请选择玩家二", exclude_id=player1.player_id)
        if player2 is None:
            return
        game = GAME_CLASSES[game_type](player1, player2, self.db, self.config)
        result = game.start()
        self._after_game(result)

    def _continue_battle(self):
        state = self.config.load_unfinished_game()
        if not state:
            print("没有可恢复的未完成对局。")
            return
        game_cls = GAME_CLASSES.get(state.get("game_type"))
        player1 = self.players.get_player(state.get("player1_id"))
        player2 = self.players.get_player(state.get("player2_id"))
        if game_cls is None or player1 is None or player2 is None or state.get("game_id") is None:
            print("对局数据不完整或玩家已删除，无法恢复。")
            self._abandon_unfinished()
            return
        game = game_cls(player1, player2, self.db, self.config)
        try:
            game.resume(state["game_id"], state.get("moves", []))
        except ValueError as error:
            print("对局恢复失败：%s" % error)
            self._abandon_unfinished()
            return
        print("已恢复 %s 对局（共 %d 手）。" % (GAME_LABELS.get(state.get("game_type")), len(game.moves)))
        result = game.start()
        self._after_game(result)

    def _after_game(self, result):
        if result == "suspended":
            print("对局已保存，可通过“继续对局”恢复。")

    def _abandon_unfinished(self):
        state = self.config.load_unfinished_game()
        if state and state.get("game_id") is not None:
            self.db.mark_game_abandoned(state["game_id"])
        self.config.clear_unfinished_game()

    # ---- history
    def _view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        status_text = {"ongoing": "进行中", "abandoned": "已放弃"}
        print("\n========== 历史对局 ==========")
        for game in games:
            if game["status"] == "finished":
                result = "胜者：%s" % (game["winner_name"] or "和棋") if game["winner_id"] else "和棋"
            else:
                result = status_text.get(game["status"], game["status"])
            label = GAME_LABELS.get(game["game_type"], game["game_type"])
            p1 = game["player1_name"] or "已删除玩家"
            p2 = game["player2_name"] or "已删除玩家"
            print(
                "#%d [%s] %s vs %s | 开始 %s | 结束 %s | 总步数 %d | %s"
                % (
                    game["game_id"],
                    label,
                    p1,
                    p2,
                    _format_time(game["start_time"]),
                    _format_time(game["end_time"]),
                    game["total_moves"],
                    result,
                )
            )
            key_moves = " ".join((game["move_sequence"] or "").split()[:10]) or "-"
            print("    关键走法（前10手）: %s" % key_moves)

    # ---- analysis center
    def _analysis_center(self):
        print("\n========== 数据分析中心 ==========")
        print("1. 7日对战频次排行")
        print("2. 胜率统计")
        print("3. 开局热力图与高频走法")
        print("4. 导出分析结果（CSV）")
        print("0. 返回")
        choice = self._read_choice(0, 4)
        if choice in (None, 0):
            return
        if choice == 1:
            self._show_ranking()
        elif choice == 2:
            self._show_win_rate()
        elif choice == 3:
            self._show_opening()
        else:
            self._export()

    def _show_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("暂无玩家数据。")
            return
        print("\n最近 7 天对战频次排行：")
        for index, (name, count) in enumerate(ranking, 1):
            print("  %d. %s  （%d 场）" % (index, name, count))

    def _pick_player_id(self):
        players = self.players.list_players()
        if not players:
            print("暂无玩家数据。")
            return None
        for player in players:
            print("  %d. %s" % (player.player_id, player.name))
        raw = input("请输入玩家编号: ").strip()
        if raw.isdigit() and any(p.player_id == int(raw) for p in players):
            return int(raw)
        print("输入无效。")
        return None

    def _show_win_rate(self):
        player_id = self._pick_player_id()
        if player_id is None:
            return
        print("游戏类型：1. 全部  2. 五子棋  3. 中国象棋")
        choice = self._read_choice(1, 3)
        game_type = {1: None, 2: "gomoku", 3: "xiangqi"}[choice]
        print("总胜率：%.1f%%" % (self.analytics.get_win_rate(player_id, game_type) * 100))
        weekly = self.analytics.get_win_rate_by_period(player_id, "weekly", game_type)
        monthly = self.analytics.get_win_rate_by_period(player_id, "monthly", game_type)
        print("按周胜率：")
        for label, rate in weekly.items():
            print("  %s: %.1f%%" % (label, rate * 100))
        print("按月胜率：")
        for label, rate in monthly.items():
            print("  %s: %.1f%%" % (label, rate * 100))
        print("按对手等级胜率：")
        levels = self.analytics.get_win_rate_by_opponent_level(player_id, game_type)
        for level in ("strong", "medium", "weak"):
            if level in levels:
                print("  %s对手: %.1f%%" % (LEVEL_LABELS[level], levels[level] * 100))

    def _show_opening(self):
        print("请选择游戏类型：1. 五子棋  2. 中国象棋")
        choice = self._read_choice(1, 2)
        game_type = "gomoku" if choice == 1 else "xiangqi"
        grid = self.analytics.get_opening_heatmap(game_type, first_n=10)
        print("\n开局（前10手）落点热力图：")
        print(render_heatmap(grid, game_type))
        patterns = self.analytics.get_opening_patterns(game_type, min_support=2, max_len=3)
        print("\n高频开局走法序列（Top 10）：")
        if not patterns:
            print("  （无满足支持度的高频序列）")
        for pattern, support in patterns[:10]:
            print("  %s （支持度 %d）" % (">".join(pattern), support))

    def _export(self):
        default_path = os.path.join(self.config.data_dir, "analysis_export.csv")
        raw = input("导出路径（直接回车使用默认路径 %s）: " % default_path).strip()
        path = raw or default_path
        try:
            self.analytics.export_csv(path)
            print("分析结果已导出：%s" % path)
        except OSError as error:
            print("导出失败：%s" % error)

    # ---- system configuration
    def _system_config(self):
        print("\n========== 系统配置 ==========")
        print("1. 玩家管理")
        print("2. 棋盘显示模式")
        print("3. 清空全部数据")
        print("0. 返回")
        choice = self._read_choice(0, 3)
        if choice in (None, 0):
            return
        if choice == 1:
            self._manage_players()
        elif choice == 2:
            self._switch_style()
        else:
            self._clear_all_data()

    def _manage_players(self):
        players = self.players.list_players()
        print("\n当前玩家（%d/%d）：" % (len(players), MAX_PLAYERS))
        for player in players:
            print("  %d. %s" % (player.player_id, player.name))
        print("1. 新建玩家  2. 删除玩家  0. 返回")
        choice = self._read_choice(0, 2)
        if choice in (None, 0):
            return
        if choice == 1:
            self._create_player_interactive()
        else:
            raw = input("请输入要删除的玩家编号: ").strip()
            if raw.isdigit() and self.players.delete_player(int(raw)):
                print("玩家已删除。")
            else:
                print("删除失败：编号不存在。")

    def _switch_style(self):
        print("当前模式：%s" % STYLE_LABELS.get(self.config.get_board_style(), "标准模式"))
        print("1. 紧凑模式  2. 标准模式  3. 扩展模式  0. 返回")
        choice = self._read_choice(0, 3)
        if choice in (None, 0):
            return
        style = list(BOARD_STYLES)[choice - 1]
        if self.config.set_board_style(style):
            print("已切换为：%s" % STYLE_LABELS[style])

    def _clear_all_data(self):
        answer = input("该操作将清空所有玩家与对局数据，输入 YES 确认: ").strip()
        if answer != "YES":
            print("已取消。")
            return
        self.db.clear_all()
        self.config.reset_to_default()
        print("系统数据已清空，配置已恢复默认。")
