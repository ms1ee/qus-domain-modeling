"""Command line lobby: main menu, battle flows, historical data and analysis views."""

import time

from data.analytics import AnalyticsCenter
from game.gomoku import GomokuGame
from game.player import Player, PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import VALID_BOARD_STYLES

GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_CHOICES = {"1": "compact", "2": "standard", "3": "expanded"}
MAIN_MENU_ITEMS = [
    "Start New Battle（开始新对局）",
    "Continue Battle（继续对局）",
    "View Historical Data（查看历史数据）",
    "Data Analysis Center（数据分析中心）",
    "Exit System（退出系统）",
]


def fmt_time(timestamp):
    if not timestamp:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(timestamp))


class Lobby:
    def __init__(self, db_manager, config_manager):
        self.db = db_manager
        self.config = config_manager
        self.players = PlayerManager(db_manager, config_manager.max_profiles)
        self.analytics = AnalyticsCenter(db_manager)

    # ----- input helpers -----
    def _read_choice(self, valid, prompt="请输入选项编号: "):
        while True:
            raw = input(prompt).strip()
            if raw in valid:
                return raw
            print(f"输入无效，请输入 {valid[0]} 到 {valid[-1]} 之间的数字。")

    def _load_player(self, player_id, name=None):
        player = self.players.get_player(player_id)
        if player is None:
            player = Player(player_id, name or f"玩家{player_id}")
        return player

    def _make_game(self, game_type, p1, p2):
        if game_type == "gomoku":
            return GomokuGame(p1, p2, self.db, self.config)
        return XiangqiGame(p1, p2, self.db, self.config)

    # ----- main loop -----
    def run(self):
        self._recovery_notice()
        try:
            while True:
                self._print_main_menu()
                choice = self._read_choice(["1", "2", "3", "4", "5"])
                if choice == "1":
                    self.start_new_battle()
                elif choice == "2":
                    self.continue_battle()
                elif choice == "3":
                    self.view_history()
                elif choice == "4":
                    self.analysis_center()
                else:
                    print("正在退出，未完成的对局已保存。")
                    break
        except (EOFError, KeyboardInterrupt):
            print("\n检测到中断，未完成的对局已保存。")
        finally:
            self.config.save()

    def _print_main_menu(self):
        print("\n==== 棋类对战与数据统计系统 ====")
        for index, item in enumerate(MAIN_MENU_ITEMS, 1):
            print(f"{index}. {item}")

    def _recovery_notice(self):
        ongoing = self.db.list_games(status="ongoing")
        if ongoing:
            print(f"检测到 {len(ongoing)} 局未完成的对局，可在“继续对局”中恢复。")

    # ----- battle flows -----
    def start_new_battle(self):
        print("选择对局类型：1. 五子棋  2. 中国象棋  0. 返回")
        choice = self._read_choice(["0", "1", "2"])
        if choice == "0":
            return
        game_type = "gomoku" if choice == "1" else "xiangqi"
        p1 = self._select_player("请选择玩家1（五子棋为●黑方/象棋为红方，先手）")
        if p1 is None:
            return
        p2 = self._select_player("请选择玩家2", exclude=p1.player_id)
        if p2 is None:
            return
        game = self._make_game(game_type, p1, p2)
        self._run_game(game)

    def continue_battle(self):
        games = self.db.list_games(status="ongoing")
        if not games:
            print("没有未完成的对局。")
            return
        print("未完成的对局：")
        for index, g in enumerate(games, 1):
            print(f"{index}. [ID {g['game_id']}] {GAME_NAMES.get(g['game_type'])}  "
                  f"{g['player1_name']} vs {g['player2_name']}  "
                  f"已走 {g['total_moves']} 步  开始于 {fmt_time(g['start_time'])}")
        print("0. 返回")
        valid = ["0"] + [str(i) for i in range(1, len(games) + 1)]
        choice = int(self._read_choice(valid))
        if choice == 0:
            return
        record = games[choice - 1]
        p1 = self._load_player(record["player1_id"], record["player1_name"])
        p2 = self._load_player(record["player2_id"], record["player2_name"])
        game = self._make_game(record["game_type"], p1, p2)
        game.attach_record(record["game_id"])
        game.start_time = record["start_time"]
        try:
            game.replay(self.db.load_moves(record["game_id"]))
        except ValueError as exc:
            print(f"恢复失败：{exc}")
            return
        print(f"已恢复对局 ID {record['game_id']}。")
        self._run_game(game)

    def _run_game(self, game):
        winner = game.play()
        if game.finished and winner is not None:
            print(f"对局结束，胜者：{winner.name}")
        elif not game.finished:
            print("对局已暂存，可在“继续对局”中恢复。")

    # ----- player selection and system settings -----
    def _select_player(self, title, exclude=None):
        while True:
            profiles = self.players.list_players()
            print(f"\n{title}")
            if not profiles:
                print("  (暂无玩家档案)")
            for index, player in enumerate(profiles, 1):
                print(f"  {index}. {player.name} (ID {player.player_id})")
            print("  n. 新建玩家  d. 删除玩家  s. 切换棋盘显示样式  "
                  "c. 清空全部数据  b. 返回")
            raw = input("请输入选项: ").strip().lower()
            if raw == "b":
                return None
            if raw == "n":
                name = input("请输入玩家名称: ").strip()
                player = self.players.create_player(name)
                if player is None:
                    print("创建失败：名称为空、已存在或超出长度限制。")
                else:
                    print(f"创建成功：{player.name} (ID {player.player_id})")
                continue
            if raw == "d":
                self._delete_player_flow(profiles)
                continue
            if raw == "s":
                self._style_flow()
                continue
            if raw == "c":
                self._clear_all_flow()
                continue
            if raw.isdigit() and 1 <= int(raw) <= len(profiles):
                player = profiles[int(raw) - 1]
                if exclude is not None and player.player_id == exclude:
                    print("不能选择同一名玩家，请重新选择。")
                    continue
                return player
            print("输入无效，请重新输入。")

    def _delete_player_flow(self, profiles):
        if not profiles:
            print("没有可删除的玩家。")
            return
        num = input("请输入要删除的玩家编号: ").strip()
        if num.isdigit() and 1 <= int(num) <= len(profiles):
            target = profiles[int(num) - 1]
            if self.players.delete_player(target.player_id):
                print(f"已删除玩家 {target.name}。")
        else:
            print("编号无效。")

    def _style_flow(self):
        print("棋盘显示样式：1. compact（紧凑）  2. standard（标准）  3. expanded（扩展）")
        choice = self._read_choice(["1", "2", "3"])
        style = STYLE_CHOICES[choice]
        if self.config.set_board_style(style) and style in VALID_BOARD_STYLES:
            print(f"已切换为 {style} 模式。")

    def _clear_all_flow(self):
        if input("确认清空全部数据并恢复默认设置？输入 YES 确认: ").strip() == "YES":
            self.db.clear_all()
            self.config.reset_to_defaults()
            print("系统数据已清空，已恢复默认状态。")
        else:
            print("已取消。")

    # ----- historical data -----
    def view_history(self):
        games = self.db.list_games(status="finished")
        if not games:
            print("暂无历史对局记录。")
            return
        print(f"{'ID':>4} {'类型':<8} {'玩家1(●/红)':<14} {'玩家2(○/黑)':<14} "
              f"{'开始时间':<20} {'结束时间':<20} {'胜者':<12} {'总步数':>6} 关键走法")
        for g in games:
            print(f"{g['game_id']:>4} {GAME_NAMES.get(g['game_type'], g['game_type']):<8} "
                  f"{(g['player1_name'] or '未知'):<14} {(g['player2_name'] or '未知'):<14} "
                  f"{fmt_time(g['start_time']):<20} {fmt_time(g['end_time']):<20} "
                  f"{(g['winner_name'] or '-'):<12} {g['total_moves']:>6} {g['key_moves']}")

    # ----- analysis center -----
    def analysis_center(self):
        while True:
            print("\n==== 数据分析中心 ====")
            print("1. 近7天对战频次排名  2. 胜率统计  3. 开局热力图")
            print("4. 高频走法序列      5. 导出CSV    0. 返回")
            choice = self._read_choice(["0", "1", "2", "3", "4", "5"])
            if choice == "0":
                return
            if choice == "1":
                self._show_activity()
            elif choice == "2":
                self._show_win_rate()
            elif choice == "3":
                game_type = self._choose_game_type()
                if game_type:
                    grid = self.analytics.get_opening_heatmap(game_type)
                    print(self.analytics.format_heatmap(grid, game_type))
            elif choice == "4":
                self._show_sequences()
            elif choice == "5":
                self._export_flow()

    def _choose_game_type(self, allow_all=False):
        options = "1. 五子棋  2. 中国象棋"
        valid = ["1", "2"]
        if allow_all:
            options += "  0. 全部"
            valid.append("0")
        print(options)
        choice = self._read_choice(valid)
        if choice == "0":
            return None
        return "gomoku" if choice == "1" else "xiangqi"

    def _show_activity(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("近7天没有对局记录。")
            return
        print("近7天对战频次排名：")
        for index, (name, count) in enumerate(ranking, 1):
            print(f"{index:>3}. {name:<16} {count} 局")

    def _show_win_rate(self):
        profiles = self.players.list_players()
        if not profiles:
            print("暂无玩家档案。")
            return
        for index, player in enumerate(profiles, 1):
            print(f"{index}. {player.name}")
        num = self._read_choice([str(i) for i in range(1, len(profiles) + 1)],
                                "请选择玩家编号: ")
        player = profiles[int(num) - 1]
        game_type = self._choose_game_type(allow_all=True)
        rate = self.analytics.get_win_rate(player.player_id, game_type)
        print(f"{player.name} 总胜率：{rate:.2%}")
        weekly = self.analytics.get_win_rate_by_period(player.player_id, "weekly", game_type)
        monthly = self.analytics.get_win_rate_by_period(player.player_id, "monthly", game_type)
        print("按周胜率：" + (", ".join(f"{k}: {v:.2%}" for k, v in weekly.items()) or "无数据"))
        print("按月胜率：" + (", ".join(f"{k}: {v:.2%}" for k, v in monthly.items()) or "无数据"))
        levels = self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type)
        print("按对手水平胜率：" + (", ".join(f"{k}: {v:.2%}" for k, v in levels.items())
                                  or "无数据"))

    def _show_sequences(self):
        game_type = self._choose_game_type(allow_all=True)
        length = int(self._read_choice(["2", "3", "4"], "序列长度 (2/3/4): "))
        results = self.analytics.get_frequent_sequences(game_type, length=length,
                                                        min_support=2, top=10)
        if not results:
            print("没有满足支持度要求的高频序列。")
            return
        for sequence, support in results:
            print(f"{' -> '.join(sequence):<40} 出现于 {support} 局")

    def _export_flow(self):
        path = input("请输入导出文件路径（默认 analysis_export.csv）: ").strip() \
            or "analysis_export.csv"
        try:
            rows = self.analytics.export_csv(path, days=7)
        except OSError as exc:
            print(f"导出失败：{exc}")
            return
        print(f"已导出 {rows} 条记录到 {path}。")
