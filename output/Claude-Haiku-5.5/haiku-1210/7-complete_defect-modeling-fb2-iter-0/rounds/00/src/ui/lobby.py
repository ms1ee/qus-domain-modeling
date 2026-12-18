"""Command-line lobby: main menu, battles, history, analysis and system configuration."""
from datetime import datetime

from data.analytics import AnalyticsCenter
from data.database import STATUS_IN_PROGRESS
from data.export import (export_activity_ranking, export_opening_patterns,
                         export_win_rate_statistics)
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import DISPLAY_STYLES

MAIN_MENU_ITEMS = ("开始新对局", "继续对局", "查看历史数据", "数据分析中心", "退出系统")
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
LEVEL_NAMES = {"high": "高段位对手", "medium": "中段位对手", "low": "低段位对手"}
PATTERN_DISPLAY_LIMIT = 10


def _fmt_time(timestamp):
    if timestamp is None:
        return "-"
    return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S")


class Lobby:
    def __init__(self, db_manager, config_manager):
        self.db = db_manager
        self.config = config_manager
        self.players = PlayerManager(db_manager)
        self.analytics = AnalyticsCenter(db_manager)

    # ----- helpers -----
    def _read_number(self, prompt, valid):
        valid = set(valid)
        while True:
            raw = input(prompt).strip()
            if raw.isdigit() and int(raw) in valid:
                return int(raw)
            options = ", ".join(str(v) for v in sorted(valid))
            print(f"输入无效，请输入有效的数字选项（{options}）。")

    def _player_names(self):
        return {p["player_id"]: p["name"] for p in self.db.list_players()}

    def _print_players(self):
        players = self.players.list_players()
        if not players:
            print("（当前没有玩家）")
            return
        print("玩家ID      名称")
        for player in players:
            print(f"{player.player_id:<10}  {player.name}")

    def _choose_player(self, prompt, exclude=None):
        self._print_players()
        while True:
            raw = input(prompt + "（输入 0 取消）: ").strip()
            if raw == "0":
                return None
            player = self.players.get_player(raw)
            if player is None:
                print("玩家ID不存在，请重新输入。")
                continue
            if exclude is not None and player.player_id == exclude:
                print("两名玩家不能相同，请重新选择。")
                continue
            return player

    def _create_game(self, game_type, player1, player2):
        cls = GomokuGame if game_type == "gomoku" else XiangqiGame
        return cls(player1, player2, self.db, self.config)

    def _report_result(self, game):
        if game.finished:
            print(f"对局结束：{game.result_text()}")
        elif game.suspended:
            print("对局已暂存，可通过【继续对局】恢复。")

    # ----- main loop -----
    def run(self):
        self._show_recovery_notice()
        while True:
            print("\n========== 棋类对战与数据统计系统 ==========")
            for index, item in enumerate(MAIN_MENU_ITEMS, 1):
                print(f"{index}. {item}")
            print("（输入 S 进入系统配置）")
            raw = input("请选择功能: ").strip()
            if raw.lower() == "s":
                self._system_config_menu()
                continue
            if not raw.isdigit() or not 1 <= int(raw) <= len(MAIN_MENU_ITEMS):
                print("输入无效，请输入 1 到 5 之间的数字选项。")
                continue
            choice = int(raw)
            if choice == 1:
                self._start_new_battle()
            elif choice == 2:
                self._continue_battle()
            elif choice == 3:
                self._view_history()
            elif choice == 4:
                self._analysis_center()
            else:
                print("系统已退出，感谢使用。")
                return

    def _show_recovery_notice(self):
        unfinished = self.db.list_games(status=STATUS_IN_PROGRESS)
        if unfinished:
            print(f"检测到 {len(unfinished)} 场未完成的对局，已自动保存，"
                  f"可通过【继续对局】恢复。")

    # ----- battles -----
    def _start_new_battle(self):
        if len(self.players.list_players()) < 2:
            print("至少需要两名玩家才能开始对局，请先在系统配置中创建玩家。")
            return
        print("请选择对局类型：1. 五子棋  2. 中国象棋  0. 返回")
        choice = self._read_number("请输入选项: ", {0, 1, 2})
        if choice == 0:
            return
        game_type = "gomoku" if choice == 1 else "xiangqi"
        player1 = self._choose_player("请输入玩家一的ID（五子棋执黑先手 / 象棋执红先手）")
        if player1 is None:
            return
        player2 = self._choose_player("请输入玩家二的ID", exclude=player1.player_id)
        if player2 is None:
            return
        game = self._create_game(game_type, player1, player2)
        game.play()
        self._report_result(game)

    def _continue_battle(self):
        rows = self.db.list_games(status=STATUS_IN_PROGRESS)
        if not rows:
            print("当前没有未完成的对局。")
            return
        names = self._player_names()
        print("编号  类型      对局双方                 开始时间              已下手数")
        for index, row in enumerate(rows, 1):
            matchup = f"{names.get(row['player1_id'], row['player1_id'])} vs " \
                      f"{names.get(row['player2_id'], row['player2_id'])}"
            print(f"{index:<5} {GAME_NAMES.get(row['game_type'], row['game_type']):<8}  "
                  f"{matchup:<24} {_fmt_time(row['start_time']):<20} {len(self.db.get_moves(row['game_id']))}")
        choice = self._read_number("请选择要继续的对局编号（0 取消）: ", range(0, len(rows) + 1))
        if choice == 0:
            return
        row = rows[choice - 1]
        player1 = self.players.get_player(row["player1_id"])
        player2 = self.players.get_player(row["player2_id"])
        if player1 is None or player2 is None:
            print("该对局的玩家已被删除，无法继续。")
            return
        game = self._create_game(row["game_type"], player1, player2)
        try:
            game.resume(row["game_id"])
        except ValueError as exc:
            print(f"无法恢复对局：{exc}")
            return
        print("对局已恢复。")
        game.play()
        self._report_result(game)

    # ----- history -----
    def _view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        names = self._player_names()
        print("编号  类型      黑/红方        白/黑方        开始时间              结束时间"
              "              手数  结果        状态")
        for game in games:
            p1 = names.get(game["player1_id"], game["player1_id"])
            p2 = names.get(game["player2_id"], game["player2_id"])
            if game["status"] == STATUS_IN_PROGRESS:
                result = "进行中"
            elif game["winner_id"] is None:
                result = "平局"
            else:
                result = f"{names.get(game['winner_id'], game['winner_id'])} 胜"
            print(f"{game['game_id']:<5} {GAME_NAMES.get(game['game_type'], game['game_type']):<8}  "
                  f"{p1:<14} {p2:<14} {_fmt_time(game['start_time']):<20} "
                  f"{_fmt_time(game['end_time']):<20} {game['total_moves']:<5} "
                  f"{result:<11} {game['status']}")
        print(f"共 {len(games)} 场对局")
        raw = input("输入对局编号查看走法与操作日志（回车返回）: ").strip()
        if not raw.isdigit():
            return
        game = self.db.get_game(int(raw))
        if game is None:
            print("对局编号不存在。")
            return
        print(f"对局 {game['game_id']} 走法序列：{game['move_sequence'] or '（无）'}")
        print(f"胜负记录：{game['victory_result'] or '-'}")
        for log in self.db.get_operation_logs(game["game_id"]):
            print(f"  [{_fmt_time(log['timestamp'])}] {log['operation_type']}: {log['content']}")

    # ----- analysis -----
    def _analysis_center(self):
        while True:
            print("\n========== 数据分析中心 ==========")
            print("1. 近7日玩家活跃度排名")
            print("2. 玩家胜率统计")
            print("3. 开局热力图与高频走法序列")
            print("4. 导出分析结果 (CSV)")
            print("0. 返回")
            choice = self._read_number("请选择: ", {0, 1, 2, 3, 4})
            if choice == 0:
                return
            if choice == 1:
                self._show_activity_ranking()
            elif choice == 2:
                self._show_win_rate()
            elif choice == 3:
                self._show_opening_analysis()
            else:
                self._export_menu()

    def _show_activity_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("近7日暂无对局记录。")
            return
        print("排名  玩家名称            近7日对局数")
        for rank, (name, count) in enumerate(ranking, 1):
            print(f"{rank:<5} {name:<18} {count}")

    def _show_win_rate(self):
        player = self._choose_player("请输入要统计的玩家ID")
        if player is None:
            return
        pid = player.player_id
        print(f"\n玩家 {player.name} 的胜率：")
        for label, game_type in (("全部", None), ("五子棋", "gomoku"), ("中国象棋", "xiangqi")):
            rate = self.analytics.get_win_rate(pid, game_type)
            print(f"  {label}: {rate * 100:.2f}%")
        for period, title in (("weekly", "按周"), ("monthly", "按月")):
            print(f"  {title}统计：")
            rows = self.analytics.get_win_rate_by_period(pid, period)
            if not rows:
                print("    （暂无数据）")
            for row in rows:
                print(f"    {row['periodLabel']}: {row['wins']}/{row['total']} "
                      f"({row['winRate'] * 100:.2f}%)")
        print("  按对手水平统计：")
        for level, data in self.analytics.get_win_rate_by_opponent_level(pid).items():
            print(f"    {LEVEL_NAMES[level]}: {data['wins']}/{data['total']} "
                  f"({data['winRate'] * 100:.2f}%)")

    def _choose_game_type(self):
        print("请选择游戏类型：1. 五子棋  2. 中国象棋  0. 返回")
        choice = self._read_number("请输入选项: ", {0, 1, 2})
        if choice == 0:
            return None
        return "gomoku" if choice == 1 else "xiangqi"

    def _show_opening_analysis(self):
        game_type = self._choose_game_type()
        if game_type is None:
            return
        heatmap = self.analytics.build_opening_heatmap(game_type)
        print(heatmap["asciiContent"])
        patterns = self.analytics.mine_move_sequences(game_type)
        print("\n高频走法序列（PrefixSpan 序列模式挖掘）：")
        if not patterns:
            print("  （暂无满足支持度阈值的序列）")
        for rank, (pattern, support) in enumerate(patterns[:PATTERN_DISPLAY_LIMIT], 1):
            print(f"  {rank}. {' -> '.join(pattern)}  （支持度 {support}）")

    def _export_menu(self):
        print("1. 导出近7日活跃度排名  2. 导出玩家胜率统计  3. 导出开局高频序列  0. 返回")
        choice = self._read_number("请选择: ", {0, 1, 2, 3})
        if choice == 0:
            return
        if choice == 1:
            path = export_activity_ranking(self.analytics, self.db, 7)
        elif choice == 2:
            player = self._choose_player("请输入要导出的玩家ID")
            if player is None:
                return
            path = export_win_rate_statistics(self.analytics, self.db, player.player_id,
                                              player.name)
        else:
            game_type = self._choose_game_type()
            if game_type is None:
                return
            path = export_opening_patterns(self.analytics, self.db, game_type)
        print(f"导出成功：{path}")

    # ----- system configuration -----
    def _system_config_menu(self):
        while True:
            print("\n========== 系统配置 ==========")
            print("1. 创建玩家  2. 删除玩家  3. 查看玩家列表")
            print("4. 切换棋盘显示样式  5. 清空所有数据  0. 返回")
            choice = self._read_number("请选择: ", {0, 1, 2, 3, 4, 5})
            if choice == 0:
                return
            if choice == 1:
                name = input("请输入玩家名称（1-20 个字符，不可重复）: ")
                player = self.players.create_player(name)
                if player is None:
                    print("创建失败：名称为空、过长或已存在。")
                else:
                    print(f"创建成功，玩家ID：{player.player_id}，名称：{player.name}")
            elif choice == 2:
                self._print_players()
                pid = input("请输入要删除的玩家ID: ").strip()
                if self.players.delete_player(pid):
                    print("玩家已删除。")
                else:
                    print("玩家不存在。")
            elif choice == 3:
                self._print_players()
            elif choice == 4:
                current = self.config.get_display_style()
                print(f"当前显示样式：{STYLE_NAMES.get(current, current)}")
                print("1. 紧凑  2. 标准  3. 扩展")
                style_choice = self._read_number("请选择样式: ", {1, 2, 3})
                self.config.set_display_style(DISPLAY_STYLES[style_choice - 1])
                print(f"已切换为 {STYLE_NAMES[self.config.get_display_style()]} 模式。")
            else:
                confirm = input("此操作将删除全部玩家与对局数据并恢复默认设置，"
                                "请输入 CONFIRM 确认: ").strip()
                if confirm == "CONFIRM":
                    self.db.clear_all_data()
                    self.config.reset_to_defaults()
                    print("所有数据已清空，系统已恢复默认状态。")
                else:
                    print("已取消清空操作。")
