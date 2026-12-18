"""Command line user interface: main menu, lobby, settings and analysis center."""

import time

from data.analytics import AnalyticsCenter
from game.gomoku import GomokuGame
from game.player import Player, PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import BOARD_STYLES

ACTIVITY_WINDOW_DAYS = 7
DEFAULT_EXPORT_PATH = "analysis_report.csv"

MAIN_MENU = (
    "\n=========== 棋类对战与数据统计系统 ===========\n"
    "1. 开始新对局 (Start New Battle)\n"
    "2. 继续对局 (Continue Battle)\n"
    "3. 查看历史数据 (View Historical Data)\n"
    "4. 数据分析中心 (Data Analysis Center)\n"
    "5. 退出系统 (Exit System)\n"
    "=============================================="
)

GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_NAMES = {"1": "compact", "2": "standard", "3": "expanded"}


def _time_text(timestamp):
    if timestamp is None:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(timestamp))


class MainMenu:
    """Top-level menu controller."""

    def __init__(self, db_manager, config_manager):
        self.db = db_manager
        self.config = config_manager
        self.players = PlayerManager(db_manager)
        self.analytics = AnalyticsCenter(db_manager)

    # ----- main loop -----
    def run(self):
        self._report_unfinished()
        while True:
            print(MAIN_MENU)
            choice = input("请输入功能编号 [1-5]: ").strip()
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
                print("输入错误：请输入 1 到 5 之间的数字。")

    def _report_unfinished(self):
        rows = self.db.get_unfinished_games()
        if rows:
            print(f"检测到 {len(rows)} 个未完成的对局，可通过“继续对局”恢复。")

    def _player_names(self):
        return {player.player_id: player.name for player in self.players.list_players()}

    def _report_result(self, game):
        if game.finished:
            print("对局已结束并记录到数据库。")
        elif game.suspended:
            print("对局已暂停，可在“继续对局”中恢复。")

    # ----- new battle -----
    def start_new_battle(self):
        while True:
            print("\n--- 开始新对局 ---\n1. 五子棋\n2. 中国象棋\n3. 系统设置\n0. 返回主菜单")
            choice = input("请选择: ").strip()
            if choice == "0":
                return
            if choice == "3":
                self.system_settings()
                continue
            if choice in ("1", "2"):
                game_type = "gomoku" if choice == "1" else "xiangqi"
                self._setup_and_play(game_type)
                return
            print("输入错误，请重新选择。")

    def _setup_and_play(self, game_type):
        player1 = self.select_player("第一玩家（五子棋为黑方/象棋为红方）")
        if player1 is None:
            return
        player2 = self.select_player("第二玩家", exclude_id=player1.player_id)
        if player2 is None:
            return
        game = GAME_CLASSES[game_type](player1, player2, self.db, self.config)
        game.run()
        self._report_result(game)

    def select_player(self, label, exclude_id=None):
        """Let the user pick an existing player or create a new one. Returns Player or None."""
        while True:
            players = self.players.list_players()
            if players:
                print("\n已有玩家:")
                for player in players:
                    print(f"  [{player.player_id}] {player.name}")
            else:
                print("暂无玩家档案，请先新建。")
            text = input(f"选择{label}编号（n=新建玩家, b=返回）: ").strip().lower()
            if text == "b":
                return None
            if text == "n":
                name = input("请输入新玩家名称: ").strip()
                player = self.players.create_player(name)
                if player is None:
                    print("玩家名称无效（不能为空，最长16个字符）。")
                    continue
                print(f"已创建玩家 [{player.player_id}] {player.name}")
                return player
            if text.isdigit():
                player = self.players.get_player(int(text))
                if player is None:
                    print("没有该编号的玩家。")
                    continue
                if exclude_id is not None and player.player_id == exclude_id:
                    print("两名玩家不能相同。")
                    continue
                return player
            print("输入错误，请重新输入。")

    # ----- continue battle -----
    def _player_or_placeholder(self, player_id):
        player = self.players.get_player(player_id)
        return player if player is not None else Player(player_id, f"玩家{player_id}(已删除)")

    def _restore_game(self, row):
        player1 = self._player_or_placeholder(row["player1_id"])
        player2 = self._player_or_placeholder(row["player2_id"])
        game = GAME_CLASSES[row["game_type"]](player1, player2, self.db, self.config)
        game.restore(row["game_id"], self.db.get_moves(row["game_id"]), row["start_time"])
        return game

    def continue_battle(self):
        rows = self.db.get_unfinished_games()
        if not rows:
            print("没有未完成的对局。")
            return
        names = self._player_names()
        print("\n未完成的对局:")
        for row in rows:
            print(f"  [{row['game_id']}] {GAME_NAMES[row['game_type']]}  "
                  f"{names.get(row['player1_id'], '?')} vs {names.get(row['player2_id'], '?')}  "
                  f"开始于 {_time_text(row['start_time'])}  已走 {row['total_moves']} 步")
        text = input("输入要继续的对局编号（b=返回）: ").strip()
        if text.lower() == "b":
            return
        if not text.isdigit():
            print("输入错误。")
            return
        matched = [row for row in rows if row["game_id"] == int(text)]
        if not matched:
            print("没有该编号的未完成对局。")
            return
        try:
            game = self._restore_game(matched[0])
        except ValueError as exc:
            print(f"对局数据损坏，无法恢复：{exc}")
            return
        if game.finished:
            print("该对局已经分出胜负。")
            return
        game.run()
        self._report_result(game)

    # ----- history -----
    def view_history(self):
        rows = self.db.list_games()
        if not rows:
            print("暂无历史对局记录。")
            return
        names = self._player_names()
        print("\n编号  类型      玩家1 vs 玩家2            开始时间              结束时间              步数  胜者        状态")
        for row in rows:
            winner = names.get(row["winner_id"], "-") if row["winner_id"] is not None else "-"
            print(f"{row['game_id']:>4}  {GAME_NAMES[row['game_type']]:<8}  "
                  f"{names.get(row['player1_id'], '?')} vs {names.get(row['player2_id'], '?')}  "
                  f"{_time_text(row['start_time'])}  {_time_text(row['end_time'])}  "
                  f"{row['total_moves']:>4}  {winner:<10}  {row['status']}")
        text = input("输入对局编号查看完整走法（回车返回）: ").strip()
        if text.isdigit():
            moves = self.db.get_moves(int(text))
            print(" ".join(moves) if moves else "该对局没有走法记录。")

    # ----- analysis center -----
    def analysis_center(self):
        while True:
            print("\n--- 数据分析中心 ---\n1. 近7日活跃度排行\n2. 胜率统计\n"
                  "3. 开局序列挖掘与热力图（五子棋）\n4. 导出分析结果(CSV)\n0. 返回")
            choice = input("请选择: ").strip()
            if choice == "0":
                return
            if choice == "1":
                ranking = self.analytics.get_activity_ranking(ACTIVITY_WINDOW_DAYS)
                if not ranking:
                    print("近7日无对局记录。")
                else:
                    print(f"\n近{ACTIVITY_WINDOW_DAYS}日对局频率排行:")
                    for rank, (name, count) in enumerate(ranking, start=1):
                        print(f"  {rank}. {name}: {count} 局")
            elif choice == "2":
                self._win_rate_menu()
            elif choice == "3":
                self._opening_menu()
            elif choice == "4":
                path = input(f"导出文件路径 [{DEFAULT_EXPORT_PATH}]: ").strip() or DEFAULT_EXPORT_PATH
                self.analytics.export_csv(path, days=ACTIVITY_WINDOW_DAYS)
                print(f"分析结果已导出到 {path}")
            else:
                print("输入错误，请重新选择。")

    def _win_rate_menu(self):
        players = self.players.list_players()
        if not players:
            print("暂无玩家。")
            return
        for player in players:
            print(f"  [{player.player_id}] {player.name}")
        text = input("选择玩家编号: ").strip()
        if not text.isdigit() or not any(p.player_id == int(text) for p in players):
            print("无效的玩家编号。")
            return
        player_id = int(text)
        game_type = input("对局类型 (0=全部, 1=五子棋, 2=中国象棋) [0]: ").strip() or "0"
        types = {"0": None, "1": "gomoku", "2": "xiangqi"}
        if game_type not in types:
            print("输入错误。")
            return
        selected = types[game_type]
        print(f"\n总胜率: {self.analytics.get_win_rate(player_id, selected):.2%}")
        monthly = self.analytics.get_win_rate_by_period(player_id, "monthly", selected)
        weekly = self.analytics.get_win_rate_by_period(player_id, "weekly", selected)
        print("按月胜率:" if monthly else "按月胜率: 无数据")
        for label, rate in monthly.items():
            print(f"  {label}: {rate:.2%}")
        print("按周胜率:" if weekly else "按周胜率: 无数据")
        for label, rate in weekly.items():
            print(f"  {label}: {rate:.2%}")
        print("按对手等级胜率:")
        for level, rate in self.analytics.get_win_rate_by_opponent_level(player_id, selected).items():
            print(f"  {level}: {rate:.2%}")

    def _opening_menu(self):
        print("\n五子棋开局热力图（每个位置被下过的次数）:")
        print(self.analytics.render_opening_heatmap("gomoku"))
        patterns = self.analytics.mine_frequent_sequences("gomoku")
        print("\n高频开局走法序列（SPMF 风格序列模式挖掘）:")
        if not patterns:
            print("  暂无满足最小支持度的序列。")
        for pattern, support in patterns:
            print(f"  {' -> '.join(pattern)}  (支持度 {support})")

    # ----- system settings -----
    def system_settings(self):
        while True:
            print(f"\n--- 系统设置 ---\n1. 玩家档案管理\n2. 棋盘显示样式（当前: {self.config.board_style}）"
                  "\n3. 清空所有数据\n0. 返回")
            choice = input("请选择: ").strip()
            if choice == "0":
                return
            if choice == "1":
                self._player_management()
            elif choice == "2":
                style_choice = input("选择样式 1=compact 2=standard 3=expanded: ").strip()
                style = STYLE_NAMES.get(style_choice)
                if style and self.config.set_board_style(style):
                    self.config.save()
                    print(f"棋盘样式已切换为 {style}。")
                else:
                    print("输入错误，样式未修改。")
            elif choice == "3":
                confirm = input("此操作将删除所有对局与玩家数据，输入 YES 确认: ").strip()
                if confirm == "YES":
                    self.db.clear_all_data()
                    self.config.reset_to_defaults()
                    self.config.save()
                    print("所有数据已清空，系统已恢复默认状态。")
                else:
                    print("已取消。")
            else:
                print("输入错误，请重新选择。")

    def _player_management(self):
        while True:
            players = self.players.list_players()
            print("\n--- 玩家档案管理 ---")
            if players:
                for player in players:
                    print(f"  [{player.player_id}] {player.name}")
            else:
                print("  暂无玩家档案。")
            print("1. 新建玩家\n2. 删除玩家\n0. 返回")
            choice = input("请选择: ").strip()
            if choice == "0":
                return
            if choice == "1":
                name = input("请输入玩家名称: ").strip()
                player = self.players.create_player(name)
                print(f"已创建玩家 [{player.player_id}] {player.name}" if player
                      else "玩家名称无效（不能为空，最长16个字符）。")
            elif choice == "2":
                text = input("输入要删除的玩家编号: ").strip()
                if text.isdigit() and self.players.delete_player(int(text)):
                    print("玩家已删除（历史对局记录保留）。")
                else:
                    print("删除失败：没有该编号的玩家。")
            else:
                print("输入错误，请重新选择。")
