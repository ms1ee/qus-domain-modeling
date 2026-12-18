"""Command line menus: lobby, battle management, history, analytics and system settings."""
from data.analytics import AnalyticsCenter
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from ui.battle import run_battle
from utils.config import ConfigManager
from utils.helpers import format_timestamp, shorten

GAME_TYPE_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
STATUS_NAMES = {"ongoing": "进行中", "finished": "已结束", "abandoned": "已放弃"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}


class GameApplication:
    """Top-level application controller for the command line system."""

    MAIN_MENU_ITEMS = ("开始新对局", "继续对局", "查看历史数据", "数据分析中心", "退出系统")

    def __init__(self, db_path=None):
        self.config = ConfigManager()
        self.db = DatabaseManager(db_path or self.config.get("db_path"))
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)
        self.active_game = None

    # ----- input helpers -----
    @staticmethod
    def _read_choice(prompt, low, high):
        while True:
            raw = input(prompt).strip()
            if raw.isdigit() and low <= int(raw) <= high:
                return int(raw)
            print(f"输入错误：请输入 {low}-{high} 之间的数字。")

    @staticmethod
    def _confirm(prompt):
        return input(prompt).strip().lower() in ("y", "yes", "是")

    # ----- lifecycle -----
    def run(self):
        try:
            self._print_unfinished_notice()
            while True:
                self._print_main_menu()
                choice = self._read_choice("请输入功能编号: ", 1, 5)
                if choice == 1:
                    self.start_new_battle()
                elif choice == 2:
                    self.continue_battle()
                elif choice == 3:
                    self.view_history()
                elif choice == 4:
                    self.analytics_menu()
                else:
                    print("感谢使用，系统已退出。")
                    break
        except (EOFError, KeyboardInterrupt):
            print("\n检测到中断，系统正在退出...")
        finally:
            self.shutdown()

    def shutdown(self):
        if self.active_game is not None and not self.active_game.finished:
            self.active_game.suspend()
            self.active_game = None
        self.db.close()

    def _print_unfinished_notice(self):
        ongoing = self.db.fetch_ongoing_games()
        if ongoing:
            print(f"检测到 {len(ongoing)} 场未完成对局，可选择【继续对局】恢复。")

    def _print_main_menu(self):
        print("\n==============================")
        print("  棋类对战与数据统计系统")
        print("==============================")
        for index, item in enumerate(self.MAIN_MENU_ITEMS, start=1):
            print(f"  {index}. {item}")
        print("==============================")

    # ----- 1. new battle -----
    def start_new_battle(self):
        print("\n----- 开始新对局 -----")
        print("1. 五子棋")
        print("2. 中国象棋")
        print("3. 系统设置")
        print("0. 返回主菜单")
        choice = self._read_choice("请选择: ", 0, 3)
        if choice == 0:
            return
        if choice == 3:
            self.system_settings()
            return
        game_type = "gomoku" if choice == 1 else "xiangqi"
        first = self._select_player("请选择先手玩家（五子棋为黑方，象棋为红方）", exclude=None)
        if first is None:
            return
        second = self._select_player("请选择后手玩家", exclude=first)
        if second is None:
            return
        game = GAME_CLASSES[game_type](first, second, self.db, self.config)
        game.start()
        self._play(game)

    def _select_player(self, title, exclude=None):
        while True:
            players = self.players.list_players()
            print(f"\n{title}")
            for index, player in enumerate(players, start=1):
                print(f"  {index}. {player.name} (ID {player.player_id})")
            print("  n. 新建玩家")
            print("  0. 取消")
            raw = input("请输入选择: ").strip().lower()
            if raw == "0":
                return None
            if raw == "n":
                created = self._create_player_interactive()
                if created is not None:
                    if exclude is not None and created.player_id == exclude.player_id:
                        continue
                    return created
                continue
            if raw.isdigit() and 1 <= int(raw) <= len(players):
                player = players[int(raw) - 1]
                if exclude is not None and player.player_id == exclude.player_id:
                    print("两名玩家不能相同，请重新选择。")
                    continue
                return player
            print("输入无效，请输入列表中的编号。")

    def _create_player_interactive(self):
        name = input("请输入新玩家名称（最多20字符）: ").strip()
        player = self.players.create_player(name)
        if player is None:
            print("创建失败：名称为空、已存在、过长，或玩家数量已达上限(50)。")
        else:
            print(f"玩家 {player.name} 创建成功。")
        return player

    def _play(self, game):
        self.active_game = game
        try:
            result = run_battle(game)
        finally:
            self.active_game = None
        if result == "suspended":
            print("对局已暂存。")
        return result

    # ----- 2. continue battle -----
    def continue_battle(self):
        ongoing = self.db.fetch_ongoing_games()
        if not ongoing:
            print("当前没有未完成的对局。")
            return
        print("\n----- 未完成对局 -----")
        for index, row in enumerate(ongoing, start=1):
            p1 = self._player_name(row["player1_id"])
            p2 = self._player_name(row["player2_id"])
            print(f"  {index}. #{row['game_id']} {GAME_TYPE_NAMES.get(row['game_type'], '')} "
                  f"{p1} vs {p2} | 开始于 {format_timestamp(row['start_time'])} | 已走 {row['total_moves']} 步")
        print("  0. 返回")
        choice = self._read_choice("请选择要继续的对局: ", 0, len(ongoing))
        if choice == 0:
            return
        row = ongoing[choice - 1]
        player1 = self.players.get_player(row["player1_id"])
        player2 = self.players.get_player(row["player2_id"])
        if player1 is None or player2 is None:
            print("无法恢复：对局中的玩家数据已缺失。")
            self.db.abandon_game(row["game_id"])
            return
        game = GAME_CLASSES[row["game_type"]](player1, player2, self.db, self.config)
        moves = row["move_sequence"].split() if row["move_sequence"] else []
        ok, msg = game.resume(row["game_id"], row["start_time"], moves)
        if not ok:
            print(f"恢复失败：{msg}，该对局已标记为放弃。")
            self.db.abandon_game(row["game_id"])
            return
        print(msg)
        self._play(game)

    def _player_name(self, player_id):
        player = self.players.get_player(player_id)
        return player.name if player else f"#{player_id}"

    # ----- 3. history -----
    def view_history(self):
        games = self.db.fetch_all_games()
        if not games:
            print("暂无历史对局记录。")
            return
        print("\n----- 历史对局列表 -----")
        for g in games:
            winner = self._player_name(g["winner_id"]) if g["winner_id"] is not None else "-"
            print(f"[#{g['game_id']}] 类型:{GAME_TYPE_NAMES.get(g['game_type'], g['game_type'])} | "
                  f"玩家1:{self._player_name(g['player1_id'])} | 玩家2:{self._player_name(g['player2_id'])}")
            print(f"    开始:{format_timestamp(g['start_time'])} | 结束:{format_timestamp(g['end_time'])} | "
                  f"步数:{g['total_moves']} | 胜者:{winner} | 状态:{STATUS_NAMES.get(g['status'], g['status'])}")
            print(f"    关键走法: {shorten(g['move_sequence'], 60) or '-'}")

    # ----- 4. analytics -----
    def analytics_menu(self):
        while True:
            print("\n----- 数据分析中心 -----")
            print("1. 7日对局活跃度排行")
            print("2. 胜率统计")
            print("3. 开局热力图与高频走法模式")
            print("4. 导出CSV分析结果")
            print("0. 返回主菜单")
            choice = self._read_choice("请选择: ", 0, 4)
            if choice == 0:
                return
            if choice == 1:
                self._show_activity_ranking()
            elif choice == 2:
                self._show_win_rates()
            elif choice == 3:
                self._show_heatmap()
            else:
                self._export_csv()

    def _show_activity_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("最近7天没有对局记录。")
            return
        print("最近7天对局频次排行：")
        for index, (name, count) in enumerate(ranking, start=1):
            print(f"  {index}. {name} —— {count} 场")

    def _choose_player_for_stats(self):
        players = self.players.list_players()
        if not players:
            print("暂无玩家。")
            return None
        for index, player in enumerate(players, start=1):
            print(f"  {index}. {player.name}")
        choice = self._read_choice("请选择玩家: ", 1, len(players))
        return players[choice - 1]

    def _show_win_rates(self):
        player = self._choose_player_for_stats()
        if player is None:
            return
        print("游戏类型: 1. 全部  2. 五子棋  3. 中国象棋")
        type_choice = self._read_choice("请选择: ", 1, 3)
        game_type = {1: None, 2: "gomoku", 3: "xiangqi"}[type_choice]
        print(f"{player.name} 总胜率: {self.analytics.get_win_rate(player.player_id, game_type):.2%}")
        weekly = self.analytics.get_win_rate_by_period(player.player_id, "weekly", game_type)
        monthly = self.analytics.get_win_rate_by_period(player.player_id, "monthly", game_type)
        print("按周胜率:")
        for key, rate in weekly.items():
            print(f"  {key}: {rate:.2%}")
        print("按月胜率:")
        for key, rate in monthly.items():
            print(f"  {key}: {rate:.2%}")
        print("按对手等级胜率:")
        for level, rate in self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type).items():
            print(f"  {level}: {rate:.2%}")

    def _show_heatmap(self):
        print(self.analytics.render_opening_heatmap("gomoku"))
        patterns = self.analytics.mine_opening_patterns("gomoku", min_support=2, max_length=3)
        print("\n高频开局走法模式（PrefixSpan，支持度≥2）：")
        if not patterns:
            print("  暂无满足条件的模式。")
        for pattern, support in patterns[:20]:
            print(f"  {' -> '.join(pattern)}  (支持度 {support})")

    def _export_csv(self):
        stats_path = input("玩家统计导出路径（默认 player_statistics.csv）: ").strip() or "player_statistics.csv"
        pattern_path = input("开局模式导出路径（默认 opening_patterns.csv）: ").strip() or "opening_patterns.csv"
        try:
            rows = self.analytics.export_player_statistics(stats_path)
            print(f"已导出 {rows} 条玩家统计到 {stats_path}")
            rows = self.analytics.export_opening_patterns(pattern_path)
            print(f"已导出 {rows} 条开局模式到 {pattern_path}")
        except OSError as exc:
            print(f"导出失败：{exc}")

    # ----- 5. system settings -----
    def system_settings(self):
        while True:
            print("\n----- 系统设置 -----")
            print("1. 玩家管理")
            print("2. 棋盘显示样式")
            print("3. 清空所有数据")
            print("0. 返回")
            choice = self._read_choice("请选择: ", 0, 3)
            if choice == 0:
                return
            if choice == 1:
                self._manage_players()
            elif choice == 2:
                self._set_display_style()
            else:
                self._clear_all_data()

    def _manage_players(self):
        while True:
            print("\n----- 玩家管理 -----")
            print("1. 查看玩家列表")
            print("2. 创建玩家")
            print("3. 删除玩家")
            print("0. 返回")
            choice = self._read_choice("请选择: ", 0, 3)
            if choice == 0:
                return
            if choice == 1:
                players = self.players.list_players()
                if not players:
                    print("暂无玩家。")
                for player in players:
                    print(f"  ID {player.player_id}: {player.name}")
            elif choice == 2:
                self._create_player_interactive()
            else:
                players = self.players.list_players()
                if not players:
                    print("暂无玩家。")
                    continue
                for index, player in enumerate(players, start=1):
                    print(f"  {index}. {player.name}")
                pick = self._read_choice("请选择要删除的玩家（0 取消）: ", 0, len(players))
                if pick == 0:
                    continue
                target = players[pick - 1]
                if not self._confirm(f"确认删除玩家 {target.name}？(y/n): "):
                    continue
                if self.players.delete_player(target.player_id):
                    print("删除成功。")
                else:
                    print("删除失败：该玩家正参与未完成的对局。")

    def _set_display_style(self):
        current = self.config.get_display_style()
        print(f"当前棋盘样式：{STYLE_NAMES.get(current, current)}")
        print("1. 紧凑 (compact)")
        print("2. 标准 (standard)")
        print("3. 扩展 (expanded)")
        choice = self._read_choice("请选择: ", 1, 3)
        style = ("compact", "standard", "expanded")[choice - 1]
        if self.config.set_display_style(style):
            print(f"棋盘样式已切换为：{STYLE_NAMES[style]}")
        else:
            print("切换失败。")

    def _clear_all_data(self):
        print("警告：此操作将删除所有玩家与对局数据，并恢复默认设置。")
        raw = input("请输入 YES 确认清空: ").strip()
        if raw != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all()
        self.config.reset_to_defaults()
        print("所有数据已清空，系统已恢复默认状态。")
