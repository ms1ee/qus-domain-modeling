"""Command-line lobby: main menu, battle flow, history, analysis centre and system configuration."""
import time

from data.analytics import AnalyticsCenter
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import BOARD_STYLES

MAIN_MENU = ["开始新对局", "继续对局", "查看历史数据", "数据分析中心", "退出系统"]
GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
REASON_TEXT = {
    "five": "五连",
    "forfeit": "认输",
    "checkmate": "将死",
    "stalemate": "困毙",
}
STYLE_CHOICES = {"1": "compact", "2": "standard", "3": "expanded"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}


def read_choice(prompt, options):
    """Repeat the prompt until the input is one of the allowed options."""
    while True:
        text = input(prompt).strip()
        if text in options:
            return text
        print(f"输入无效，请输入 {' / '.join(options)} 中的编号。")


def read_yes_no(prompt):
    while True:
        text = input(prompt).strip().lower()
        if text in ("y", "yes", "是"):
            return True
        if text in ("n", "no", "否"):
            return False
        print("输入无效，请输入 y 或 n。")


def _format_time(timestamp):
    if not timestamp:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(timestamp))


class GameLobby:
    """Top-level controller for the command-line application."""

    def __init__(self, db_manager, config_manager):
        self.db = db_manager
        self.config = config_manager
        self.players = PlayerManager(db_manager)
        self.analytics = AnalyticsCenter(db_manager)

    # ----- main menu -----------------------------------------------------
    def run(self):
        self._notify_unfinished()
        while True:
            self._print_main_menu()
            choice = read_choice("请输入功能编号 (1-5): ", ["1", "2", "3", "4", "5"])
            if choice == "1":
                self.start_new_battle()
            elif choice == "2":
                self.continue_battle()
            elif choice == "3":
                self.view_history()
            elif choice == "4":
                self.analysis_center()
            else:
                print("系统已退出。未完成的对局已保存，可在下次启动时继续。")
                return

    def _print_main_menu(self):
        print("\n========== 棋类对战与数据统计系统 ==========")
        for index, title in enumerate(MAIN_MENU, 1):
            print(f"  {index}. {title}")

    # ----- unfinished battle handling -----------------------------------
    def _get_unfinished(self):
        info = self.config.get_unfinished_battle()
        if info:
            record = self.db.get_game(info.get("game_id"))
            if record is not None and record["status"] == "ongoing":
                return info
        rows = self.db.get_unfinished_games()
        if rows:
            row = rows[-1]
            return {
                "game_type": row["game_type"],
                "game_id": row["game_id"],
                "player1_id": row["player1_id"],
                "player2_id": row["player2_id"],
            }
        return None

    def _notify_unfinished(self):
        info = self._get_unfinished()
        if info:
            print(f"检测到未完成的对局（编号 {info['game_id']}），可通过'继续对局'恢复。")

    def _abandon_unfinished(self):
        for row in self.db.get_unfinished_games():
            self.db.mark_game_status(row["game_id"], "abandoned")
        self.config.set_unfinished_battle(None)
        self.config.save()

    # ----- battles -------------------------------------------------------
    def start_new_battle(self):
        while True:
            print("\n---- 开始新对局 ----")
            print("  1. 五子棋 (Gomoku)")
            print("  2. 中国象棋 (Xiangqi)")
            print("  3. 系统配置")
            print("  0. 返回主菜单")
            choice = read_choice("请输入选项: ", ["0", "1", "2", "3"])
            if choice == "0":
                return
            if choice == "3":
                self.system_config()
                continue
            game_type = "gomoku" if choice == "1" else "xiangqi"
            break

        if self._get_unfinished() is not None:
            if not read_yes_no("存在未完成的对局，开始新对局将放弃它，是否继续？(y/n): "):
                return
            self._abandon_unfinished()

        player1 = self._select_player("请选择先手玩家（五子棋：黑方；象棋：红方）", None)
        if player1 is None:
            return
        player2 = self._select_player("请选择后手玩家", player1.player_id)
        if player2 is None:
            return
        game = GAME_CLASSES[game_type](player1, player2, self.db, self.config)
        result = game.run()
        self._report_result(game, result)

    def continue_battle(self):
        info = self._get_unfinished()
        if info is None:
            print("当前没有未完成的对局。")
            return
        player1 = self.players.get_player(info["player1_id"])
        player2 = self.players.get_player(info["player2_id"])
        if player1 is None or player2 is None:
            print("对局玩家信息缺失，无法恢复。")
            return
        game_class = GAME_CLASSES.get(info["game_type"])
        if game_class is None:
            print("未知的对局类型，无法恢复。")
            return
        game = game_class(player1, player2, self.db, self.config)
        try:
            game.resume(info["game_id"], self.db.get_cached_moves(info["game_id"]))
        except ValueError as exc:
            print(f"恢复失败：{exc}")
            return
        print(f"已恢复对局 #{info['game_id']}，已记录 {len(game.moves)} 步。")
        result = game.run()
        self._report_result(game, result)

    def _report_result(self, game, result):
        if result == "finished":
            if game.winner is not None:
                reason = REASON_TEXT.get(game.result_reason, game.result_reason)
                print(f"对局结束：{game.winner.name} 获胜（{reason}）。")
            else:
                print("对局结束。")
        else:
            print("对局已暂存，可在主菜单选择'继续对局'恢复。")

    def _select_player(self, title, exclude_id):
        while True:
            print(f"\n{title}")
            players = self.players.list_players()
            if not players:
                print("  （暂无玩家）")
            for player in players:
                if player.player_id != exclude_id:
                    print(f"  {player.player_id}. {player.name}")
            print("  n. 新建玩家")
            print("  0. 返回")
            text = input("请输入选项: ").strip().lower()
            if text == "0":
                return None
            if text == "n":
                player = self._create_player()
                if player is not None:
                    return player
                continue
            if text.isdigit():
                player = self.players.get_player(int(text))
                if player is None:
                    print("玩家不存在，请重新选择。")
                    continue
                if player.player_id == exclude_id:
                    print("对手不能是同一玩家，请重新选择。")
                    continue
                return player
            print("输入无效，请输入玩家编号、n 或 0。")

    def _create_player(self):
        name = input("请输入新玩家名称: ")
        player = self.players.create_player(name)
        if player is None:
            print("创建失败：名称为空、名称已存在，或已达到 10 个玩家档案上限。")
        else:
            print(f"已创建玩家 {player.name}（编号 {player.player_id}）。")
        return player

    # ----- history -------------------------------------------------------
    def view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        names = {p.player_id: p.name for p in self.players.list_players()}
        print("\n编号  类型    先手        后手        开始时间             结束时间             步数  胜者        状态")
        for g in games:
            winner = names.get(g["winner_id"], "-") if g["winner_id"] is not None else "-"
            game_name = "五子棋" if g["game_type"] == "gomoku" else "象棋"
            print(f"{g['game_id']:<6}{game_name:<8}{names.get(g['player1_id'], '?'):<12}"
                  f"{names.get(g['player2_id'], '?'):<12}{_format_time(g['start_time']):<21}"
                  f"{_format_time(g['end_time']):<21}{g['total_moves']:<6}{winner:<12}{g['status']}")
        text = input("\n输入对局编号查看走法详情，直接回车返回: ").strip()
        if not text:
            return
        if not text.isdigit():
            print("输入无效。")
            return
        game = self.db.get_game(int(text))
        if game is None:
            print("对局不存在。")
            return
        print(f"对局 #{game['game_id']} 走法序列（共 {game['total_moves']} 步）：")
        print(game["move_sequence"] or "（无）")

    # ----- analysis centre ----------------------------------------------
    def analysis_center(self):
        while True:
            print("\n---- 数据分析中心 ----")
            print("  1. 7日对战活跃度排行")
            print("  2. 胜率统计")
            print("  3. 开局热力图与高频走法（五子棋）")
            print("  4. 导出分析结果 (CSV)")
            print("  0. 返回主菜单")
            choice = read_choice("请输入选项: ", ["0", "1", "2", "3", "4"])
            if choice == "0":
                return
            if choice == "1":
                self._show_activity_ranking()
            elif choice == "2":
                self._show_win_rates()
            elif choice == "3":
                self._show_heatmap()
            elif choice == "4":
                self._export_csv()

    def _show_activity_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("最近 7 天没有对战记录。")
            return
        print("最近 7 天对战频次排行：")
        for index, (name, count) in enumerate(ranking, 1):
            print(f"  {index}. {name}  {count} 场")

    def _show_win_rates(self):
        players = self.players.list_players()
        if not players:
            print("暂无玩家。")
            return
        for p in players:
            print(f"  {p.player_id}. {p.name}")
        text = input("请输入要统计的玩家编号: ").strip()
        if not text.isdigit() or self.players.get_player(int(text)) is None:
            print("玩家编号无效。")
            return
        pid = int(text)
        print("游戏类型 1. 全部  2. 五子棋  3. 中国象棋")
        type_choice = read_choice("请选择: ", ["1", "2", "3"])
        game_type = {"1": None, "2": "gomoku", "3": "xiangqi"}[type_choice]
        overall = self.analytics.get_win_rate(pid, game_type)
        print(f"总胜率：{overall * 100:.1f}%")
        weekly = self.analytics.get_win_rate_by_period(pid, "weekly", game_type)
        for key, rate in weekly.items():
            print(f"  周 {key}: {rate * 100:.1f}%")
        monthly = self.analytics.get_win_rate_by_period(pid, "monthly", game_type)
        for key, rate in monthly.items():
            print(f"  月 {key}: {rate * 100:.1f}%")
        levels = {"advanced": "高手", "intermediate": "中等", "beginner": "新手"}
        by_level = self.analytics.get_win_rate_by_opponent_level(pid, game_type)
        for key, rate in by_level.items():
            print(f"  对手水平[{levels.get(key, key)}]: {rate * 100:.1f}%")

    def _show_heatmap(self):
        grid = self.analytics.get_opening_heatmap("gomoku")
        print(self.analytics.render_heatmap(grid))
        sequences = self.analytics.get_high_frequency_sequences("gomoku", length=2, min_support=2, max_moves=10)
        if not sequences:
            print("暂无高频走法序列。")
            return
        print("开局高频走法（前10步，连续两步）：")
        for pattern, support in sequences[:10]:
            print(f"  {' -> '.join(pattern)}  出现于 {support} 局")

    def _export_csv(self):
        path = input("导出文件路径 (默认 analysis_export.csv): ").strip() or "analysis_export.csv"
        try:
            self.analytics.export_csv(path)
        except OSError as exc:
            print(f"导出失败：{exc}")
            return
        print(f"分析结果已导出至 {path}")

    # ----- system configuration -----------------------------------------
    def system_config(self):
        while True:
            print("\n---- 系统配置 ----")
            print("  1. 玩家管理")
            print(f"  2. 棋盘显示样式（当前：{STYLE_NAMES.get(self.config.get_board_style(), '标准')}）")
            print("  3. 清空所有系统数据")
            print("  0. 返回")
            choice = read_choice("请输入选项: ", ["0", "1", "2", "3"])
            if choice == "0":
                return
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                print("  1. 紧凑 (compact)  2. 标准 (standard)  3. 扩展 (expanded)")
                style_choice = read_choice("请选择样式: ", ["1", "2", "3"])
                self.config.set_board_style(STYLE_CHOICES[style_choice])
                print("棋盘样式已更新。")
            elif choice == "3":
                if read_yes_no("此操作将清空所有对局、玩家与配置数据，是否继续？(y/n): "):
                    self.db.clear_all()
                    self.config.clear_all()
                    print("所有系统数据已清空，已恢复默认状态。")

    def _manage_players(self):
        while True:
            print("\n---- 玩家管理 ----")
            players = self.players.list_players()
            if not players:
                print("  （暂无玩家档案）")
            for p in players:
                print(f"  {p.player_id}. {p.name}")
            print("  1. 创建玩家  2. 删除玩家  0. 返回")
            choice = read_choice("请输入选项: ", ["0", "1", "2"])
            if choice == "0":
                return
            if choice == "1":
                self._create_player()
            else:
                text = input("请输入要删除的玩家编号: ").strip()
                if not text.isdigit():
                    print("输入无效。")
                    continue
                if not read_yes_no("确认删除该玩家档案？(y/n): "):
                    continue
                if self.players.delete_player(int(text)):
                    print("玩家已删除。")
                else:
                    print("玩家不存在。")
