"""Command-line application: main menu, battle selection, history, analysis and system configuration."""

import time

from data.database import DatabaseManager
from data.analytics import AnalyticsCenter
from game.player import PlayerManager
from game.gomoku import GomokuGame
from game.xiangqi import XiangqiGame
from utils.config import ConfigManager, VALID_BOARD_STYLES

MAIN_MENU_ITEMS = (
    "Start New Battle",
    "Continue Battle",
    "View Historical Data",
    "Data Analysis Center",
    "Exit System",
)
GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_LABELS = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_LABELS = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}


def _fmt_time(ts):
    if not ts:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))


class App:
    def __init__(self, db_path=None, config=None):
        self.config = config if config is not None else ConfigManager()
        self.db = DatabaseManager(db_path if db_path else self.config.get_db_path())
        self.player_manager = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)

    # ------------------------------------------------------- main loop
    def run(self):
        try:
            self._check_recovery()
            while True:
                self._print_main_menu()
                choice = input("请输入功能编号 (1-5): ").strip()
                if choice == "1":
                    self.start_new_battle()
                elif choice == "2":
                    self.continue_battle()
                elif choice == "3":
                    self.view_history()
                elif choice == "4":
                    self.analysis_center()
                elif choice == "5":
                    if self.exit_system():
                        break
                elif choice.lower() in ("c", "config"):
                    self.system_config()
                else:
                    print("输入无效：请输入 1 到 5 之间的数字。")
        except (EOFError, KeyboardInterrupt):
            print("\n检测到输入中断，系统退出。")
        finally:
            self.close()

    def close(self):
        if self.db is not None:
            self.db.close()

    def _print_main_menu(self):
        print("\n==== 棋类对战与数据统计系统 ====")
        for idx, label in enumerate(MAIN_MENU_ITEMS, start=1):
            print(f"{idx}. {label}")
        print("c. System Configuration")

    def _check_recovery(self):
        unfinished = self.db.list_unfinished_games()
        if unfinished:
            print(f"检测到 {len(unfinished)} 局未完成的对局（可能因异常退出），"
                  "可选择 Continue Battle 恢复。")

    def exit_system(self):
        unfinished = self.db.list_unfinished_games()
        print(f"已记录 {len(unfinished)} 局未完成的对局，感谢使用，再见！")
        return True

    # ------------------------------------------------------ battles
    def _player_by_id(self, player_id):
        return self.player_manager.get_player(player_id)

    def _print_players(self, players):
        print("玩家列表：")
        for p in players:
            print(f"  [{p.player_id}] {p.name}")

    def _select_two_players(self):
        players = self.player_manager.list_players()
        if len(players) < 2:
            print("玩家数量不足两人，请先通过系统配置（c）创建玩家。")
            return None
        self._print_players(players)
        raw = input("请输入两位玩家的ID（空格分隔，第一位为红方/黑方先手）: ").split()
        if len(raw) != 2 or not all(x.isdigit() for x in raw):
            print("输入无效：请输入两个玩家ID。")
            return None
        ids = [int(x) for x in raw]
        if ids[0] == ids[1]:
            print("两名玩家不能相同。")
            return None
        p1 = self._player_by_id(ids[0])
        p2 = self._player_by_id(ids[1])
        if p1 is None or p2 is None:
            print("玩家ID不存在。")
            return None
        return p1, p2

    def start_new_battle(self):
        print("选择对战类型: 1. 五子棋  2. 中国象棋  0. 返回")
        choice = input("请输入编号: ").strip()
        if choice == "0":
            return
        if choice not in ("1", "2"):
            print("输入无效：请输入 0、1 或 2。")
            return
        game_type = "gomoku" if choice == "1" else "xiangqi"
        pair = self._select_two_players()
        if pair is None:
            return
        p1, p2 = pair
        game = GAME_CLASSES[game_type](p1, p2, self.db, self.config)
        game.start()

    def continue_battle(self):
        rows = self.db.list_unfinished_games()
        if not rows:
            print("当前没有未完成的对局。")
            return
        for idx, row in enumerate(rows, start=1):
            p1 = self._player_by_id(row["player1_id"])
            p2 = self._player_by_id(row["player2_id"])
            names = f"{p1.name if p1 else '?'} vs {p2.name if p2 else '?'}"
            print(f"{idx}. 对局#{row['game_id']} {GAME_LABELS.get(row['game_type'], row['game_type'])} "
                  f"{names} 开始于 {_fmt_time(row['start_time'])} 已走 {row['total_moves']} 步")
        choice = input("请选择要继续的对局编号（0 返回）: ").strip()
        if choice == "0" or not choice:
            return
        if not choice.isdigit() or not 1 <= int(choice) <= len(rows):
            print("输入无效：编号不存在。")
            return
        row = rows[int(choice) - 1]
        p1 = self._player_by_id(row["player1_id"])
        p2 = self._player_by_id(row["player2_id"])
        if p1 is None or p2 is None:
            print("对局玩家信息缺失，无法恢复。")
            return
        game = GAME_CLASSES[row["game_type"]](p1, p2, self.db, self.config)
        game.resume(row["game_id"])

    # ------------------------------------------------------- history
    def view_history(self):
        rows = self.db.list_games()
        if not rows:
            print("暂无历史对局记录。")
            return
        print(f"{'ID':>4} {'类型':<8} {'对局双方':<24} {'开始时间':<20} {'结束时间':<20} "
              f"{'手数':>4} {'胜者':<10} {'状态':<8}")
        for row in rows:
            p1 = self._player_by_id(row["player1_id"])
            p2 = self._player_by_id(row["player2_id"])
            winner = self._player_by_id(row["winner_id"]) if row["winner_id"] else None
            names = f"{p1.name if p1 else '?'} vs {p2.name if p2 else '?'}"
            print(f"{row['game_id']:>4} {GAME_LABELS.get(row['game_type'], row['game_type']):<8} "
                  f"{names:<24} {_fmt_time(row['start_time']):<20} {_fmt_time(row['end_time']):<20} "
                  f"{row['total_moves']:>4} {(winner.name if winner else '-'):<10} {row['status']:<8}")
        choice = input("输入对局编号查看详情（回车返回）: ").strip()
        if not choice:
            return
        selected = next((r for r in rows if str(r["game_id"]) == choice), None)
        if selected is None:
            print("未找到该对局编号。")
            return
        self._print_game_detail(selected)

    def _print_game_detail(self, row):
        p1 = self._player_by_id(row["player1_id"])
        p2 = self._player_by_id(row["player2_id"])
        winner = self._player_by_id(row["winner_id"]) if row["winner_id"] else None
        print("---------- 对局详情 ----------")
        print(f"对局编号 (battle ID): {row['game_id']}")
        print(f"游戏类型 (game type): {GAME_LABELS.get(row['game_type'], row['game_type'])}")
        print(f"玩家1 ID (player1 id): {row['player1_id']}  {p1.name if p1 else ''}")
        print(f"玩家2 ID (player2 id): {row['player2_id']}  {p2.name if p2 else ''}")
        print(f"开始时间 (start time): {_fmt_time(row['start_time'])}")
        print(f"结束时间 (end time): {_fmt_time(row['end_time'])}")
        print(f"总手数 (total moves): {row['total_moves']}")
        print(f"胜者 ID (winner id): {row['winner_id'] if row['winner_id'] else '-'}"
              f"  {winner.name if winner else ''}")
        print(f"对局状态 (status): {row['status']}")
        print(f"创建时间 (created at): {_fmt_time(row['created_at'])}")
        print(f"更新时间 (updated at): {_fmt_time(row['updated_at'])}")
        print(f"走法序列 (move sequence): {row['move_sequence'] or '-'}")
        logs = self.db.list_logs(row["game_id"])
        print(f"操作日志 (operation log): {len(logs)} 条")
        for log in logs[-20:]:
            print(f"  [{_fmt_time(log['timestamp'])}] {log['action']} {log['detail']}")

    # ----------------------------------------------------- analysis
    def analysis_center(self):
        while True:
            print("\n==== 数据分析中心 ====")
            print("1. 7-day battle frequency ranking")
            print("2. Win rate statistics")
            print("3. Opening sequences & heatmap (gomoku)")
            print("4. Export analysis to CSV")
            print("0. 返回")
            choice = input("请输入编号: ").strip()
            if choice == "0":
                return
            if choice == "1":
                self._show_ranking()
            elif choice == "2":
                self._show_win_rate()
            elif choice == "3":
                self._show_openings()
            elif choice == "4":
                self._export_csv()
            else:
                print("输入无效：请输入 0 到 4 之间的数字。")

    def _show_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("近7天没有对局记录。")
            return
        print("近7天对战频次排行：")
        for idx, (name, count) in enumerate(ranking, start=1):
            print(f"  {idx}. {name}: {count} 局")

    def _show_win_rate(self):
        self._print_players_or_hint()
        pid_text = input("请输入玩家ID: ").strip()
        if not pid_text.isdigit():
            print("输入无效：玩家ID必须为数字。")
            return
        player = self._player_by_id(int(pid_text))
        if player is None:
            print("玩家不存在。")
            return
        game_type = input("游戏类型 (gomoku/xiangqi，回车为全部): ").strip() or None
        if game_type not in (None, "gomoku", "xiangqi"):
            print("输入无效：游戏类型不存在。")
            return
        print(f"{player.name} 总胜率: {self.analytics.get_win_rate(player.player_id, game_type):.2%}")
        weekly = self.analytics.get_win_rate_by_period(player.player_id, "weekly", game_type)
        monthly = self.analytics.get_win_rate_by_period(player.player_id, "monthly", game_type)
        print("按周胜率:")
        for label, rate in weekly.items():
            print(f"  {label}: {rate:.2%}")
        print("按月胜率:")
        for label, rate in monthly.items():
            print(f"  {label}: {rate:.2%}")
        print("按对手水平胜率 (expert>=60%, intermediate>=40%, novice):")
        for level, rate in self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type).items():
            print(f"  {level}: {rate:.2%}")

    def _print_players_or_hint(self):
        players = self.player_manager.list_players()
        if not players:
            print("暂无玩家。")
        else:
            self._print_players(players)

    def _show_openings(self):
        sequences = self.analytics.get_opening_sequences("gomoku")
        if sequences:
            print("高频开局序列（PrefixSpan）:")
            for pattern, support in sequences[:10]:
                print(f"  {' -> '.join(pattern)}  (支持度 {support})")
        else:
            print("暂无足够的开局序列数据。")
        grid = self.analytics.get_opening_heatmap("gomoku")
        print("开局热力图（前10手）:")
        print(self.analytics.render_heatmap(grid))

    def _export_csv(self):
        path = input("请输入导出路径（回车默认 data/analysis_report.csv）: ").strip()
        if not path:
            import os
            from utils.config import DEFAULT_DATA_DIR
            path = os.path.join(DEFAULT_DATA_DIR, "analysis_report.csv")
        try:
            self.analytics.export_csv(path)
            print(f"分析结果已导出到: {path}")
        except OSError as exc:
            print(f"导出失败: {exc}")

    # ------------------------------------------------ system config
    def system_config(self):
        while True:
            style = self.config.get_board_style()
            print("\n==== 系统配置 ====")
            print("1. 创建玩家")
            print("2. 删除玩家")
            print("3. 查看玩家列表")
            print(f"4. 切换棋盘显示模式（当前: {STYLE_LABELS.get(style, style)}）")
            print("5. 清空所有数据（恢复默认状态）")
            print("0. 返回")
            choice = input("请输入编号: ").strip()
            if choice == "0":
                return
            if choice == "1":
                name = input("请输入玩家名称: ")
                player = self.player_manager.create_player(name)
                if player is None:
                    print("创建失败：名称为空、重复或已达到玩家数量上限。")
                else:
                    print(f"已创建玩家 [{player.player_id}] {player.name}")
            elif choice == "2":
                pid_text = input("请输入要删除的玩家ID: ").strip()
                if not pid_text.isdigit():
                    print("输入无效：玩家ID必须为数字。")
                elif self.player_manager.delete_player(int(pid_text)):
                    print("玩家已删除。")
                else:
                    print("玩家不存在。")
            elif choice == "3":
                players = self.player_manager.list_players()
                if players:
                    self._print_players(players)
                else:
                    print("暂无玩家。")
            elif choice == "4":
                print("1. compact（紧凑）  2. standard（标准）  3. expanded（扩展）")
                sel = input("请选择显示模式: ").strip()
                mapping = {"1": "compact", "2": "standard", "3": "expanded"}
                if sel in mapping and mapping[sel] in VALID_BOARD_STYLES:
                    self.config.set_board_style(mapping[sel])
                    self.config.save()
                    print(f"棋盘显示模式已切换为 {STYLE_LABELS[mapping[sel]]}。")
                else:
                    print("输入无效。")
            elif choice == "5":
                confirm = input("此操作将删除所有数据，确认请输入 YES: ").strip()
                if confirm == "YES":
                    self.db.clear_all()
                    self.config.reset_to_default()
                    print("系统数据已清空，恢复默认状态。")
                else:
                    print("已取消。")
            else:
                print("输入无效：请输入 0 到 5 之间的数字。")
