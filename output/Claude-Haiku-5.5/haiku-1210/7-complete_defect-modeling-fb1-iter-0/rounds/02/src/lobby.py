"""Command line front end: main menu, battle setup, history, system configuration and analysis center."""
import os
import time

from game.gomoku import GomokuGame
from game.xiangqi import XiangqiGame
from utils.config import BOARD_STYLES, DATA_DIR

GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_LABELS = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_LABELS = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}


def _fmt_time(ts):
    if not ts:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))


class Lobby:
    """Top-level interactive controller."""

    def __init__(self, db_manager, config_manager, player_manager, analytics):
        self.db = db_manager
        self.config = config_manager
        self.players = player_manager
        self.analytics = analytics

    # ------------------------------------------------------------------ main
    def run(self):
        self._print_startup_notice()
        try:
            while True:
                self._print_main_menu()
                choice = input("请选择功能 (1-5): ").strip()
                if choice == "1":
                    self._start_new_battle()
                elif choice == "2":
                    self._continue_battle()
                elif choice == "3":
                    self._view_history()
                elif choice == "4":
                    self._analysis_menu()
                elif choice == "5":
                    print("感谢使用，再见！")
                    break
                else:
                    print("输入无效，请输入 1 到 5 之间的数字。")
        except (EOFError, KeyboardInterrupt):
            print("\n检测到中断，正在保存系统状态...")
        finally:
            self.config.mark_exit()

    def _print_startup_notice(self):
        if self.config.unfinished_battle_id is not None:
            print(f"检测到上次未完成的对战（编号 {self.config.unfinished_battle_id}），可通过菜单 2 继续。")

    @staticmethod
    def _print_main_menu():
        print("\n========== 棋类对战系统 ==========")
        print("1. 开始新对战")
        print("2. 继续对战")
        print("3. 查看历史数据")
        print("4. 数据分析中心")
        print("5. 退出系统")

    # ---------------------------------------------------------- battle setup
    def _start_new_battle(self):
        game_type = None
        while game_type is None:
            print("\n--- 开始新对战 ---")
            print("1. 五子棋")
            print("2. 中国象棋")
            print("3. 系统配置")
            print("0. 返回")
            choice = input("请选择: ").strip()
            if choice == "1":
                game_type = "gomoku"
            elif choice == "2":
                game_type = "xiangqi"
            elif choice == "3":
                self._system_config()
            elif choice == "0":
                return
            else:
                print("输入无效，请重新选择。")

        if self.config.unfinished_battle_id is not None:
            answer = input("已有未完成的对战，开始新对战将放弃该对战，是否继续？(y/n): ").strip().lower()
            if answer not in ("y", "yes"):
                return
            self.db.update_game_status(self.config.unfinished_battle_id, "abandoned")
            self.config.set_unfinished_battle(None)

        player1 = self._select_player("请选择黑方/红方(先手)玩家")
        if player1 is None:
            return
        player2 = self._select_player("请选择白方/黑方(后手)玩家", exclude_id=player1.player_id)
        if player2 is None:
            return
        game = self._build_game(game_type, player1, player2)
        self._run_game(game)

    def _select_player(self, prompt, exclude_id=None):
        while True:
            players = self.players.list_players()
            if players:
                print("现有玩家：")
                for player in players:
                    print(f"  {player.player_id}. {player.name}")
            else:
                print("暂无玩家，请输入新玩家名称。")
            text = input(f"{prompt}（输入编号选择，或输入新名称；回车取消）: ").strip()
            if not text:
                return None
            if text.isdigit() and self.players.find_player_by_name(text) is None:
                player = self.players.get_player(int(text))
                if player is None:
                    print(f"未找到编号为 {text} 的玩家。")
                    continue
            else:
                player = self.players.find_player_by_name(text)
                if player is None:
                    player = self.players.create_player(text)
                    if player is None:
                        print("创建玩家失败：名称不合法（1-16 个字符，不可为空）或已存在。")
                        continue
                    print(f"已创建新玩家：{player.name}")
            if exclude_id is not None and player.player_id == exclude_id:
                print("两名玩家不能相同，请重新选择。")
                continue
            return player

    def _build_game(self, game_type, player1, player2):
        return GAME_CLASSES[game_type](player1, player2, self.db, self.config)

    def _run_game(self, game):
        try:
            result = game.run()
        except (EOFError, KeyboardInterrupt):
            game.suspend()
            raise
        if result == "suspended":
            print("对战已暂存，可通过 '继续对战' 恢复。")

    def _continue_battle(self):
        game_id = self.config.unfinished_battle_id
        if game_id is None:
            print("当前没有未完成的对战。")
            return
        row = self.db.get_game(game_id)
        if row is None or row["status"] != "in_progress":
            print("未完成的对战记录已失效，已清除。")
            self.config.set_unfinished_battle(None)
            return
        player1 = self.players.get_player(row["player1_id"])
        player2 = self.players.get_player(row["player2_id"])
        if player1 is None or player2 is None:
            print("对战玩家数据缺失，无法恢复该对战。")
            return
        game = self._build_game(row["game_type"], player1, player2)
        tokens = self.db.get_moves(game_id)
        try:
            game.resume(game_id, row["start_time"], tokens)
        except ValueError as exc:
            print(f"恢复对战失败：{exc}")
            return
        print(f"已恢复对战 #{game_id}，共 {len(tokens)} 手。")
        self._run_game(game)

    # --------------------------------------------------------------- history
    def _view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对战记录。")
            return
        names = {p["player_id"]: p["name"] for p in self.db.list_players()}
        print("\n编号  类型      先手(红/黑)   后手(白/黑)   开始时间             结束时间             手数  胜者        状态")
        for g in games:
            p1 = names.get(g["player1_id"], "?")
            p2 = names.get(g["player2_id"], "?")
            winner = names.get(g["winner_id"], "-") if g["winner_id"] is not None else "-"
            print(f"{g['game_id']:<6}{GAME_LABELS.get(g['game_type'], g['game_type']):<10}"
                  f"{p1:<14}{p2:<14}{_fmt_time(g['start_time']):<21}{_fmt_time(g['end_time']):<21}"
                  f"{g['total_moves']:<6}{winner:<12}{g['status']}")

    # -------------------------------------------------------------- analysis
    def _analysis_menu(self):
        while True:
            print("\n--- 数据分析中心 ---")
            print("1. 7 日活跃度排名")
            print("2. 胜率统计")
            print("3. 开局热力图")
            print("4. 导出分析结果 (CSV)")
            print("0. 返回")
            choice = input("请选择: ").strip()
            if choice == "1":
                self._show_ranking()
            elif choice == "2":
                self._show_win_rate()
            elif choice == "3":
                self._show_heatmap()
            elif choice == "4":
                self._export_csv()
            elif choice == "0":
                return
            else:
                print("输入无效，请输入 0 到 4 之间的数字。")

    def _show_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("近 7 日暂无对战数据。")
            return
        print("近 7 日对战频次排名：")
        for index, (name, count) in enumerate(ranking, start=1):
            print(f"  {index}. {name}  对战 {count} 场")

    def _find_existing_player(self):
        text = input("请输入玩家名称或编号: ").strip()
        if not text:
            return None
        player = self.players.find_player_by_name(text)
        if player is None and text.isdigit():
            player = self.players.get_player(int(text))
        if player is None:
            print("未找到该玩家。")
        return player

    def _show_win_rate(self):
        player = self._find_existing_player()
        if player is None:
            return
        game_type = input("游戏类型 (gomoku/xiangqi，回车为全部): ").strip().lower() or None
        if game_type not in (None, "gomoku", "xiangqi"):
            print("游戏类型无效。")
            return
        rate = self.analytics.get_win_rate(player.player_id, game_type)
        print(f"{player.name} 的总胜率: {rate:.2%}")
        period = input("统计周期 (weekly/monthly，回车跳过): ").strip().lower()
        if period in ("weekly", "monthly"):
            for label, name, value, total in self.analytics.get_period_win_rates(game_type, period):
                if name == player.name:
                    print(f"  {label}: 胜率 {value:.2%} ({total} 场)")
        levels = self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type)
        print("按对手等级的胜率：")
        for level, value in levels.items():
            print(f"  {level}: {value:.2%}")

    def _show_heatmap(self):
        game_type = input("游戏类型 (gomoku/xiangqi，默认 gomoku): ").strip().lower() or "gomoku"
        if game_type not in ("gomoku", "xiangqi"):
            print("游戏类型无效。")
            return
        ascii_map, patterns = self.analytics.build_opening_heatmap(game_type)
        print(f"\n{GAME_LABELS[game_type]} 开局热力图（前 10 手落点）：")
        print(ascii_map)
        print("高频走法序列：")
        if not patterns:
            print("  暂无满足最小支持度的序列。")
        for seq, support in patterns:
            print(f"  {seq}  (支持度 {support})")

    def _export_csv(self):
        default_path = os.path.join(DATA_DIR, "analysis_export.csv")
        path = input(f"导出路径 (回车默认 {default_path}): ").strip() or default_path
        try:
            saved = self.analytics.export_analysis_csv(path, days=7)
        except OSError as exc:
            print(f"导出失败：{exc}")
            return
        print(f"分析结果已导出到：{saved}")

    # ----------------------------------------------------------- system config
    def _system_config(self):
        while True:
            style_label = STYLE_LABELS.get(self.config.board_style, self.config.board_style)
            print("\n--- 系统配置 ---")
            print("1. 玩家管理")
            print(f"2. 切换棋盘显示模式 (当前: {style_label})")
            print("3. 清空所有数据")
            print("0. 返回")
            choice = input("请选择: ").strip()
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._switch_style()
            elif choice == "3":
                self._clear_all_data()
            elif choice == "0":
                return
            else:
                print("输入无效，请重新选择。")

    def _manage_players(self):
        while True:
            players = self.players.list_players()
            print("\n--- 玩家管理 ---")
            if players:
                for player in players:
                    print(f"  {player.player_id}. {player.name}")
            else:
                print("  (暂无玩家)")
            print("a. 新建玩家    d. 删除玩家    0. 返回")
            choice = input("请选择: ").strip().lower()
            if choice == "a":
                name = input("请输入新玩家名称: ").strip()
                player = self.players.create_player(name)
                if player is None:
                    print("创建失败：名称不合法（1-16 个字符）或已存在。")
                else:
                    print(f"已创建玩家 {player.name}（编号 {player.player_id}）。")
            elif choice == "d":
                text = input("请输入要删除的玩家编号: ").strip()
                if not text.isdigit():
                    print("编号必须为数字。")
                    continue
                if self._player_in_unfinished_battle(int(text)):
                    print("该玩家正参与未完成的对战，无法删除。")
                    continue
                if self.players.delete_player(int(text)):
                    print("玩家已删除。")
                else:
                    print("未找到该玩家。")
            elif choice == "0":
                return
            else:
                print("输入无效。")

    def _player_in_unfinished_battle(self, player_id):
        for game in self.db.list_games(status="in_progress"):
            if player_id in (game["player1_id"], game["player2_id"]):
                return True
        return False

    def _switch_style(self):
        print("1. 紧凑模式 (compact)  2. 标准模式 (standard)  3. 扩展模式 (expanded)")
        choice = input("请选择: ").strip()
        mapping = {"1": "compact", "2": "standard", "3": "expanded"}
        style = mapping.get(choice)
        if style is None or style not in BOARD_STYLES:
            print("输入无效。")
            return
        self.config.set_board_style(style)
        print(f"棋盘显示模式已切换为：{STYLE_LABELS[style]}")

    def _clear_all_data(self):
        answer = input("此操作将清空全部数据并恢复默认状态，输入 YES 确认: ").strip()
        if answer != "YES":
            print("已取消。")
            return
        self.db.clear_all()
        self.config.reset()
        print("所有数据已清空，系统已恢复默认状态。")
