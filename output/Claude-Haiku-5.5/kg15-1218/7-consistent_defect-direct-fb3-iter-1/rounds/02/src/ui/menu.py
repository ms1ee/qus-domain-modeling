"""Command line menus: lobby, battle start/resume, history, analysis center and system configuration."""
import os
import time

from data.analytics import AnalyticsCenter
from game.gomoku import GomokuGame
from game.player import Player, PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import BOARD_STYLES, DATA_DIR

GAME_TYPE_NAMES = {"gomoku": "五子棋", "xiangqi": "象棋"}
STATUS_NAMES = {"ongoing": "进行中", "finished": "已结束"}


def fmt_time(ts):
    if ts is None:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))


class MainMenu:
    def __init__(self, db_manager, config_manager):
        self.db = db_manager
        self.config = config_manager
        self.players = PlayerManager(db_manager)
        self.analytics = AnalyticsCenter(db_manager)

    # ---- lobby -----------------------------------------------------------
    def run(self):
        self._report_recoverable()
        while True:
            self._print_main_menu()
            choice = input("请输入功能编号 (1-5)，输入 C 进入系统配置: ").strip()
            if choice.lower() == "c":
                self.system_config()
                continue
            if choice not in ("1", "2", "3", "4", "5"):
                print("输入无效：请输入 1 到 5 之间的数字。")
                continue
            if choice == "1":
                self.start_new_battle()
            elif choice == "2":
                self.continue_battle()
            elif choice == "3":
                self.view_history()
            elif choice == "4":
                self.analysis_center()
            else:
                print("系统已退出，感谢使用。")
                return

    @staticmethod
    def _print_main_menu():
        print("\n========== 棋类对战与数据统计系统 ==========")
        print("1. 开始新对战 (Start New Battle)")
        print("2. 继续对战 (Continue Battle)")
        print("3. 查看历史数据 (View Historical Data)")
        print("4. 数据分析中心 (Data Analysis Center)")
        print("5. 退出系统 (Exit System)")

    def _report_recoverable(self):
        unfinished = self.db.get_unfinished_games()
        if unfinished:
            print(f"检测到 {len(unfinished)} 场未完成的对局（可能因上次异常退出），可通过'继续对战'恢复。")

    # ---- players ---------------------------------------------------------
    def _select_player(self, title, exclude_id=None):
        while True:
            players = self.players.list_players()
            print(f"\n请选择{title}：")
            if not players:
                print("  （暂无玩家档案，请先创建）")
            for p in players:
                print(f"  [{p.player_id}] {p.name}")
            choice = input("输入玩家ID选择，N 新建玩家，0 返回: ").strip().lower()
            if choice == "0":
                return None
            if choice == "n":
                name = input("请输入新玩家名称: ").strip()
                player = self.players.create_player(name)
                if player is None:
                    print("玩家名称无效（不能为空，且不超过20个字符）。")
                    continue
                print(f"已创建玩家 [{player.player_id}] {player.name}")
                return player
            if not choice.isdigit():
                print("输入无效，请输入玩家ID、N 或 0。")
                continue
            player = self.players.get_player(int(choice))
            if player is None:
                print("未找到该玩家ID。")
                continue
            if exclude_id is not None and player.player_id == exclude_id:
                print("玩家二不能与玩家一相同。")
                continue
            return player

    def _player_or_placeholder(self, player_id):
        player = self.players.get_player(player_id)
        return player if player is not None else Player(player_id, f"玩家{player_id}")

    # ---- battles ---------------------------------------------------------
    def start_new_battle(self):
        print("\n请选择对战类型：\n1. 五子棋 (Gomoku)\n2. 中国象棋 (Chinese Chess)\n0. 返回")
        choice = input("请输入编号: ").strip()
        if choice == "0":
            return
        if choice not in ("1", "2"):
            print("输入无效：请输入 0、1 或 2。")
            return
        player1 = self._select_player("玩家一（五子棋为黑方，象棋为红方）")
        if player1 is None:
            return
        player2 = self._select_player("玩家二", exclude_id=player1.player_id)
        if player2 is None:
            return
        if choice == "1":
            game = GomokuGame(player1, player2, self.db, self.config)
        else:
            game = XiangqiGame(player1, player2, self.db, self.config)
        game.play()

    def continue_battle(self):
        games = self.db.get_unfinished_games()
        if not games:
            print("当前没有可恢复的未完成对局。")
            return
        print("\n未完成的对局：")
        for g in games:
            print(f"  ID {g['game_id']} | {GAME_TYPE_NAMES.get(g['game_type'], g['game_type'])} | "
                  f"步数 {g['total_moves']} | 开始于 {fmt_time(g['start_time'])}")
        choice = input("请输入要继续的对局ID（回车返回）: ").strip()
        if not choice:
            return
        if not choice.isdigit():
            print("输入无效。")
            return
        row = self.db.get_game(int(choice))
        if row is None or row["status"] != "ongoing":
            print("未找到可恢复的未完成对局。")
            return
        p1 = self._player_or_placeholder(row["player1_id"])
        p2 = self._player_or_placeholder(row["player2_id"])
        game_cls = GomokuGame if row["game_type"] == "gomoku" else XiangqiGame
        game = game_cls(p1, p2, self.db, self.config)
        try:
            game.play(int(choice))
        except ValueError as exc:
            print(f"恢复失败：{exc}")

    # ---- history ---------------------------------------------------------
    def view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对战记录。")
            return
        names = {p.player_id: p.name for p in self.players.list_players()}
        print("\n%-5s %-6s %-10s %-10s %-19s %-19s %-6s %-10s %-8s" % (
            "ID", "类型", "玩家一", "玩家二", "开始时间", "结束时间", "步数", "胜者", "状态"))
        for g in games:
            winner = names.get(g["winner_id"], "-") if g["winner_id"] is not None else "-"
            print("%-5s %-6s %-10s %-10s %-19s %-19s %-6s %-10s %-8s" % (
                g["game_id"], GAME_TYPE_NAMES.get(g["game_type"], g["game_type"]),
                names.get(g["player1_id"], "?"), names.get(g["player2_id"], "?"),
                fmt_time(g["start_time"]), fmt_time(g["end_time"]), g["total_moves"],
                winner, STATUS_NAMES.get(g["status"], g["status"])))
            if g["move_sequence"]:
                print(f"      关键走法: {g['move_sequence'][:120]}")
        choice = input("\n输入对局ID查看详情，回车返回: ").strip()
        if choice.isdigit():
            self._show_game_detail(int(choice), names)

    def _show_game_detail(self, game_id, names):
        g = self.db.get_game(game_id)
        if g is None:
            print("未找到该对局。")
            return
        print(f"\n对局 {game_id}（{GAME_TYPE_NAMES.get(g['game_type'])}）"
              f" 状态: {STATUS_NAMES.get(g['status'], g['status'])}")
        moves = self.db.get_moves(game_id)
        for index, player_id, text in moves:
            print(f"  第{index + 1:>3}步 {names.get(player_id, '?'):<10} {text}")
        logs = self.db.get_logs(game_id)
        if logs:
            print("操作日志:")
            for row in logs:
                print(f"  [{fmt_time(row['logged_at'])}] {row['message']}")

    # ---- analysis --------------------------------------------------------
    def analysis_center(self):
        while True:
            print("\n========== 数据分析中心 ==========")
            print("1. 7日对战频率排行")
            print("2. 胜率统计")
            print("3. 开局热力图与高频走法序列")
            print("4. 导出分析结果 (CSV)")
            print("0. 返回主菜单")
            choice = input("请输入编号: ").strip()
            if choice == "0":
                return
            if choice == "1":
                self._show_activity()
            elif choice == "2":
                self._show_win_rate()
            elif choice == "3":
                self._show_heatmap()
            elif choice == "4":
                self._export_menu()
            else:
                print("输入无效：请输入 0 到 4 之间的数字。")

    def _show_activity(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("最近7天没有对战记录。")
            return
        print("排名  玩家            近7日对战次数")
        for i, (name, count) in enumerate(ranking, 1):
            print(f"{i:<5} {name:<15} {count}")

    @staticmethod
    def _ask_game_type_filter():
        choice = input("对战类型 (1 五子棋 / 2 象棋 / 回车 全部): ").strip()
        return {"1": "gomoku", "2": "xiangqi"}.get(choice)

    def _show_win_rate(self):
        player_id_text = input("请输入玩家ID: ").strip()
        if not player_id_text.isdigit():
            print("输入无效：玩家ID必须为数字。")
            return
        player = self.players.get_player(int(player_id_text))
        if player is None:
            print("未找到该玩家。")
            return
        game_type = self._ask_game_type_filter()
        print(f"\n{player.name} 总胜率: {self.analytics.get_win_rate(player.player_id, game_type) * 100:.1f}%")
        period = input("按周(W)或月(M)统计时段胜率，回车跳过: ").strip().lower()
        if period in ("w", "m"):
            name = "weekly" if period == "w" else "monthly"
            for label, rate, total in self.analytics.get_win_rate_by_period(player.player_id, name, game_type):
                print(f"  {label}: {rate * 100:.1f}%（{total}局）")
        print("按对手水平:")
        levels = {"novice": "新手", "intermediate": "中级", "expert": "高手"}
        for level, (rate, total) in self.analytics.get_win_rate_by_opponent_level(
                player.player_id, game_type).items():
            print(f"  {levels[level]}: {rate * 100:.1f}%（{total}局）")

    def _show_heatmap(self):
        game_type = input("选择类型 (1 五子棋 / 2 象棋): ").strip()
        if game_type not in ("1", "2"):
            print("输入无效。")
            return
        game_type = "gomoku" if game_type == "1" else "xiangqi"
        grid = self.analytics.get_opening_heatmap(game_type)
        print(AnalyticsCenter.render_heatmap(grid, game_type))
        for length in (2, 3):
            patterns = self.analytics.mine_frequent_sequences(game_type, length, min_support=2)
            print(f"\n高频走法序列（长度 {length}，支持度>=2，前10项）：")
            if not patterns:
                print("  暂无满足条件的序列。")
            for seq, support in patterns[:10]:
                print(f"  {' -> '.join(seq)}  (出现于 {support} 局)")

    def _export_menu(self):
        print("1. 7日对战频率排行  2. 胜率（按月）  3. 热力图  4. 高频序列")
        choice = input("请选择导出内容: ").strip()
        os.makedirs(DATA_DIR, exist_ok=True)
        stamp = time.strftime("%Y%m%d_%H%M%S")
        try:
            if choice == "1":
                path = input(f"导出路径（回车默认 {DATA_DIR}/activity_{stamp}.csv）: ").strip() or \
                    os.path.join(DATA_DIR, f"activity_{stamp}.csv")
                count = self.analytics.export_activity_csv(path, 7)
            elif choice == "2":
                pid = input("玩家ID: ").strip()
                if not pid.isdigit():
                    print("输入无效。")
                    return
                path = input(f"导出路径（回车默认 {DATA_DIR}/winrate_{stamp}.csv）: ").strip() or \
                    os.path.join(DATA_DIR, f"winrate_{stamp}.csv")
                count = self.analytics.export_win_rate_csv(path, int(pid), None, "monthly")
            elif choice == "3":
                path = input(f"导出路径（回车默认 {DATA_DIR}/heatmap_{stamp}.csv）: ").strip() or \
                    os.path.join(DATA_DIR, f"heatmap_{stamp}.csv")
                count = self.analytics.export_heatmap_csv(path, "gomoku")
            elif choice == "4":
                path = input(f"导出路径（回车默认 {DATA_DIR}/sequences_{stamp}.csv）: ").strip() or \
                    os.path.join(DATA_DIR, f"sequences_{stamp}.csv")
                count = self.analytics.export_sequences_csv(path, "gomoku", 2, 2)
            else:
                print("输入无效。")
                return
        except OSError as exc:
            print(f"导出失败：{exc}")
            return
        print(f"导出完成：{path}（{count} 行数据）")

    # ---- system configuration -------------------------------------------
    def system_config(self):
        while True:
            print("\n========== 系统配置 ==========")
            print(f"当前棋盘显示样式: {self.config.get_board_style()}")
            print("1. 切换棋盘显示样式 (compact/standard/expanded)")
            print("2. 玩家档案管理")
            print("3. 清空所有系统数据")
            print("0. 返回主菜单")
            choice = input("请输入编号: ").strip()
            if choice == "0":
                return
            if choice == "1":
                self._switch_style()
            elif choice == "2":
                self._manage_players()
            elif choice == "3":
                self._clear_all()
            else:
                print("输入无效：请输入 0 到 3 之间的数字。")

    def _switch_style(self):
        print("1. compact（紧凑）  2. standard（标准）  3. expanded（扩展）")
        choice = input("请选择样式编号: ").strip()
        if choice not in ("1", "2", "3"):
            print("输入无效。")
            return
        style = BOARD_STYLES[int(choice) - 1]
        if self.config.set_board_style(style):
            print(f"棋盘显示样式已切换为 {style}。")
        else:
            print("切换失败。")

    def _manage_players(self):
        while True:
            players = self.players.list_players()
            print("\n玩家档案:")
            if not players:
                print("  （暂无）")
            for p in players:
                print(f"  [{p.player_id}] {p.name}")
            choice = input("输入 N 新建，D 删除，回车返回: ").strip().lower()
            if not choice:
                return
            if choice == "n":
                name = input("玩家名称: ").strip()
                player = self.players.create_player(name)
                print(f"已创建 [{player.player_id}] {player.name}" if player else "名称无效。")
            elif choice == "d":
                pid = input("要删除的玩家ID: ").strip()
                if pid.isdigit() and self.players.delete_player(int(pid)):
                    print("玩家已删除。")
                else:
                    print("删除失败：未找到该玩家。")
            else:
                print("输入无效。")

    def _clear_all(self):
        answer = input("此操作将清空全部对战数据、玩家和设置，输入 YES 确认: ").strip()
        if answer != "YES":
            print("已取消。")
            return
        self.db.clear_all_data()
        self.config.reset()
        print("系统数据已清空并恢复默认设置。")
