"""Lobby: main menu, battle setup, history, analytics and system configuration."""

import datetime
import os
import time

from data.analytics import AnalyticsCenter
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import Player, PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import BOARD_STYLES, DEFAULT_RANKING_DAYS, ConfigManager

GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
STATE_SESSION = "session_state"


def ask(prompt):
    return input(prompt).strip()


def ask_choice(prompt, options):
    while True:
        raw = ask(prompt)
        if raw in options:
            return raw
        print(f"输入错误，请输入有效选项: {'/'.join(options)}")


def fmt_time(ts):
    if ts is None:
        return "-"
    return datetime.datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")


class Lobby:
    def __init__(self, config=None, db=None):
        self.config = config or ConfigManager()
        self.db = db or DatabaseManager(self.config.db_file)
        self.players = PlayerManager(self.db, max_players=self.config.max_players)
        self.analytics = AnalyticsCenter(self.db)

    # ----- entry -----
    def run(self):
        clean_exit = False
        try:
            self._check_recovery()
            while True:
                self._print_main_menu()
                choice = ask_choice("请输入功能编号 [1-5]: ", ("1", "2", "3", "4", "5"))
                if choice == "1":
                    self.start_new_battle()
                elif choice == "2":
                    self.continue_battle()
                elif choice == "3":
                    self.view_history()
                elif choice == "4":
                    self.analysis_center()
                elif choice == "5":
                    clean_exit = True
                    break
        except (KeyboardInterrupt, EOFError):
            print("\n检测到异常退出，未完成对局已缓存，可通过【继续对局】恢复。")
        finally:
            self.db.set_state(STATE_SESSION, "clean" if clean_exit else "abnormal")
            self.db.close()
        print("感谢使用，再见！")

    def _check_recovery(self):
        previous = self.db.get_state(STATE_SESSION)
        if previous in ("running", "abnormal"):
            ongoing = self.db.list_games(status="ongoing")
            print("检测到上次系统异常退出，正在进行数据恢复检查...")
            if ongoing:
                print(f"已保留 {len(ongoing)} 个未完成对局的缓存数据，可通过【继续对局】恢复。")
        self.db.set_state(STATE_SESSION, "running")

    def _print_main_menu(self):
        print("\n========== 棋类对战与数据统计系统 ==========")
        print("1. 开始新对局")
        print("2. 继续对局")
        print("3. 查看历史数据")
        print("4. 数据分析中心")
        print("5. 退出系统")

    # ----- battle -----
    def start_new_battle(self):
        while True:
            print("\n----- 开始新对局 -----")
            print("1. 五子棋")
            print("2. 中国象棋")
            print("3. 玩家管理")
            print("4. 棋盘显示风格设置")
            print("5. 清空系统数据")
            print("0. 返回主菜单")
            choice = ask_choice("请选择 [0-5]: ", ("0", "1", "2", "3", "4", "5"))
            if choice == "0":
                return
            if choice == "1":
                self._start_battle("gomoku")
                return
            if choice == "2":
                self._start_battle("xiangqi")
                return
            if choice == "3":
                self.manage_players()
            elif choice == "4":
                self.configure_board_style()
            elif choice == "5":
                self.clear_all_data()

    def _start_battle(self, game_type):
        player1 = self._select_player("请选择玩家一（五子棋执黑 / 象棋执红）")
        if player1 is None:
            return
        player2 = self._select_player("请选择玩家二", exclude_id=player1.player_id)
        if player2 is None:
            return
        game = self._create_game(game_type, player1, player2)
        self._play(game)

    def _create_game(self, game_type, player1, player2):
        if game_type == "gomoku":
            return GomokuGame(player1, player2, self.db, self.config)
        return XiangqiGame(player1, player2, self.db, self.config)

    def _play(self, game):
        try:
            result = game.run()
        except (KeyboardInterrupt, EOFError):
            game.suspend()
            raise
        if result == "suspended":
            print("对局已暂存，可在【继续对局】中恢复。")

    def continue_battle(self):
        ongoing = self.db.list_games(status="ongoing")
        if not ongoing:
            print("当前没有未完成的对局。")
            return
        print("\n未完成对局列表:")
        print(f"{'编号':>6}  {'类型':<8} {'红/黑或执黑/执白':<24} {'开始时间':<20} {'步数':>6}")
        for g in ongoing:
            pair = f"{g['player1_name'] or '已删除'} vs {g['player2_name'] or '已删除'}"
            print(f"{g['game_id']:>6}  {GAME_NAMES.get(g['game_type'], g['game_type']):<8} "
                  f"{pair:<24} {fmt_time(g['start_time']):<20} {g['total_moves']:>6}")
        raw = ask("请输入要继续的对局编号(0返回): ")
        if not raw.isdigit() or int(raw) == 0:
            return
        record = next((g for g in ongoing if g["game_id"] == int(raw)), None)
        if record is None:
            print("无效的对局编号。")
            return
        player1 = self._player_from_record(record, "player1")
        player2 = self._player_from_record(record, "player2")
        game = self._create_game(record["game_type"], player1, player2)
        moves = [m for m in (record["move_sequence"] or "").split(",") if m]
        try:
            game.load(moves, record["game_id"])
        except ValueError as exc:
            print(f"对局数据损坏，无法恢复: {exc}")
            return
        print(f"已从缓存恢复对局，共 {len(moves)} 步。")
        self._play(game)

    def _player_from_record(self, record, key):
        player_id = record[f"{key}_id"]
        player = self.players.get_player(player_id)
        if player is not None:
            return player
        name = record.get(f"{key}_name") or f"已删除玩家#{player_id}"
        return Player(player_id, name)

    def _select_player(self, title, exclude_id=None):
        while True:
            players = self.players.list_players()
            print(f"\n{title}")
            if not players:
                print("  (暂无玩家，请先创建)")
            for p in players:
                mark = "  (已选)" if p.player_id == exclude_id else ""
                print(f"  {p.player_id}. {p.name}{mark}")
            print("输入玩家编号选择，n=新建玩家，0=返回")
            raw = ask("> ").lower()
            if raw == "0":
                return None
            if raw == "n":
                player = self._create_player_interactive()
                if player is not None:
                    return player
                continue
            if raw.isdigit():
                player = self.players.get_player(int(raw))
                if player is None:
                    print("无效的玩家编号。")
                    continue
                if player.player_id == exclude_id:
                    print("不能选择同一位玩家对战。")
                    continue
                return player
            print("输入错误，请输入玩家编号、n 或 0。")

    def _create_player_interactive(self):
        name = ask("请输入新玩家名称(1-12个字符): ")
        player = self.players.create_player(name)
        if player is None:
            print("创建失败：名称为空/过长/重复，或玩家数量已达上限。")
        else:
            print(f"玩家 {player.name} 创建成功(编号 {player.player_id})。")
        return player

    # ----- history -----
    def view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        print(f"\n{'编号':>6}  {'类型':<8} {'玩家一':<12} {'玩家二':<12} {'开始时间':<20} "
              f"{'结束时间':<20} {'步数':>5} {'胜者':<12} {'状态':<9} {'结果'}")
        for g in games:
            print(f"{g['game_id']:>6}  {GAME_NAMES.get(g['game_type'], g['game_type']):<8} "
                  f"{(g['player1_name'] or '已删除'):<12} {(g['player2_name'] or '已删除'):<12} "
                  f"{fmt_time(g['start_time']):<20} {fmt_time(g['end_time']):<20} "
                  f"{g['total_moves']:>5} {(g['winner_name'] or '-'):<12} "
                  f"{g['status']:<9} {g['result_type'] or '-'}")
        raw = ask("输入对局编号查看走法与操作日志(回车返回): ")
        if not raw:
            return
        if not raw.isdigit():
            print("请输入有效的对局编号。")
            return
        game = next((g for g in games if g["game_id"] == int(raw)), None)
        if game is None:
            print("未找到该对局。")
            return
        print(f"\n对局 {game['game_id']} 走法序列: {game['move_sequence'] or '(无)'}")
        print("操作日志:")
        for entry in self.db.get_operation_log(game["game_id"]):
            print(f"  [{fmt_time(entry['created_at'])}] {entry['operation']} {entry['detail']}")

    # ----- analytics -----
    def analysis_center(self):
        while True:
            print("\n----- 数据分析中心 -----")
            print("1. 近7天玩家活跃度排名")
            print("2. 玩家胜率统计")
            print("3. 开局序列挖掘与热力图")
            print("4. 导出分析结果(CSV)")
            print("0. 返回主菜单")
            choice = ask_choice("请选择 [0-4]: ", ("0", "1", "2", "3", "4"))
            if choice == "0":
                return
            if choice == "1":
                self._show_activity_ranking()
            elif choice == "2":
                self._show_win_rate()
            elif choice == "3":
                self._show_opening_analysis()
            elif choice == "4":
                self._export_analysis()

    def _choose_game_type_filter(self):
        print("请选择游戏类型: 1=全部 2=五子棋 3=中国象棋")
        choice = ask_choice("> ", ("1", "2", "3"))
        return {"1": None, "2": "gomoku", "3": "xiangqi"}[choice]

    def _show_activity_ranking(self):
        ranking = self.analytics.get_activity_ranking(DEFAULT_RANKING_DAYS)
        print(f"\n近{DEFAULT_RANKING_DAYS}天活跃度排名(滑动窗口统计):")
        if not ranking:
            print("  近期无对局记录。")
            return
        print(f"{'排名':>4}  {'玩家':<14} {'对局次数':>8}")
        for idx, (name, count) in enumerate(ranking, 1):
            print(f"{idx:>4}  {name:<14} {count:>8}")

    def _show_win_rate(self):
        players = self.players.list_players()
        if not players:
            print("暂无玩家。")
            return
        for p in players:
            print(f"  {p.player_id}. {p.name}")
        raw = ask("请输入玩家编号(0返回): ")
        if not raw.isdigit() or int(raw) == 0:
            return
        player = self.players.get_player(int(raw))
        if player is None:
            print("无效的玩家编号。")
            return
        game_type = self._choose_game_type_filter()
        rate = self.analytics.get_win_rate(player.player_id, game_type)
        print(f"\n{player.name} 总胜率: {rate:.2%}")
        print("按周统计:")
        for label, value, total in self.analytics.get_win_rate_by_period(
                player.player_id, "weekly", game_type):
            print(f"  {label}: {value:.2%} ({total}局)")
        print("按月统计:")
        for label, value, total in self.analytics.get_win_rate_by_period(
                player.player_id, "monthly", game_type):
            print(f"  {label}: {value:.2%} ({total}局)")
        print("按对手等级统计(依据对手历史胜场: high>=5, medium>=2, low):")
        levels = self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type)
        for level in ("high", "medium", "low"):
            value, total = levels[level]
            print(f"  {level}: {value:.2%} ({total}局)")

    def _show_opening_analysis(self):
        print("请选择游戏类型: 1=五子棋 2=中国象棋")
        choice = ask_choice("> ", ("1", "2"))
        game_type = "gomoku" if choice == "1" else "xiangqi"
        analysis = self.analytics.get_opening_analysis(game_type, opening_length=6,
                                                       min_support=0.3)
        print(f"\n参与开局分析的对局数: {analysis['games']}")
        multi = [(p, s) for p, s in analysis["patterns"] if len(p) >= 2]
        if multi:
            print("高频开局走法序列(前6步内):")
            for pattern, support in multi[:10]:
                print(f"  {' -> '.join(pattern)}  (出现于 {support} 局)")
        else:
            print("未发现满足支持度阈值的高频序列。")
        print("\n开局热力图:")
        print(self.analytics.render_heatmap(game_type, analysis["heatmap"]))

    def _export_analysis(self):
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        path = os.path.join(self.config.export_dir, f"analysis_{timestamp}.csv")
        try:
            self.analytics.export_csv(path, DEFAULT_RANKING_DAYS)
        except OSError as exc:
            print(f"导出失败: {exc}")
            return
        print(f"分析结果已导出: {path}")

    # ----- system configuration -----
    def manage_players(self):
        while True:
            print("\n----- 玩家管理 -----")
            print("1. 查看玩家列表")
            print("2. 创建玩家")
            print("3. 删除玩家")
            print("0. 返回")
            choice = ask_choice("请选择 [0-3]: ", ("0", "1", "2", "3"))
            if choice == "0":
                return
            if choice == "1":
                players = self.players.list_players()
                if not players:
                    print("暂无玩家。")
                for p in players:
                    print(f"  {p.player_id}. {p.name}")
            elif choice == "2":
                self._create_player_interactive()
            elif choice == "3":
                raw = ask("请输入要删除的玩家编号(0取消): ")
                if raw.isdigit() and int(raw) != 0:
                    if self.players.delete_player(int(raw)):
                        print("玩家已删除。")
                    else:
                        print("删除失败：玩家不存在。")

    def configure_board_style(self):
        print(f"\n当前棋盘显示风格: {STYLE_NAMES.get(self.config.get_board_style())}")
        print("1. 紧凑(compact)  2. 标准(standard)  3. 扩展(expanded)  0. 返回")
        choice = ask_choice("请选择 [0-3]: ", ("0", "1", "2", "3"))
        if choice == "0":
            return
        style = BOARD_STYLES[int(choice) - 1]
        self.config.set_board_style(style)
        print(f"棋盘显示风格已切换为: {STYLE_NAMES[style]}")

    def clear_all_data(self):
        confirm = ask("此操作将清空所有玩家与对局数据并恢复默认设置，输入 YES 确认: ")
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all()
        self.config.reset_to_default()
        print("系统数据已清空，已恢复默认设置。")
