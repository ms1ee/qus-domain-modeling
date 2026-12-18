"""Main menu, submenus and orchestration of all modules."""
import os
import time

from data.database import DatabaseManager
from data.analytics import AnalyticsCenter
from game.player import PlayerManager
from game.gomoku import GomokuGame
from game.xiangqi import XiangqiGame
from utils.config import ConfigManager, BOARD_STYLES

GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_LABELS = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_LABELS = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
STATUS_LABELS = {"in_progress": "进行中", "finished": "已结束"}
RESULT_LABELS = {"win": "有胜者", "draw": "平局", None: "-"}


class _ExitRequest(Exception):
    """Raised when input stream is closed or interrupted."""


def _fmt_time(ts):
    if not ts:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))


class App:
    """The interactive command line application."""

    def __init__(self, config_manager=None, db_manager=None):
        self.config = config_manager or ConfigManager()
        self.db = db_manager or DatabaseManager(self.config.get_db_path())
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)

    # ----- helpers -----
    def _input(self, prompt):
        try:
            return input(prompt).strip()
        except (EOFError, KeyboardInterrupt):
            raise _ExitRequest()

    def _read_choice(self, valid, prompt="请输入选项编号: "):
        while True:
            text = self._input(prompt)
            if text in valid:
                return text
            print("输入无效，请输入菜单中列出的数字选项。")

    def _data_dir(self):
        return os.path.dirname(os.path.abspath(self.config.get_db_path()))

    def _resolve_player(self, text):
        player = self.players.get_player_by_name(text)
        if player is None and text.isdigit():
            player = self.players.get_player(int(text))
        return player

    # ----- main flow -----
    def run(self):
        try:
            self._report_unfinished()
            while True:
                self._print_main_menu()
                choice = self._read_choice(("0", "1", "2", "3", "4", "5"))
                if choice == "1":
                    self._start_new_battle()
                elif choice == "2":
                    self._continue_battle()
                elif choice == "3":
                    self._view_history()
                elif choice == "4":
                    self._analysis_center()
                elif choice == "0":
                    self._system_config()
                elif choice == "5":
                    print("感谢使用，再见！")
                    break
        except _ExitRequest:
            print("\n检测到退出信号，正在保存数据...")
        finally:
            self.db.close()

    def _report_unfinished(self):
        count = len(self.db.get_unfinished_games())
        if count:
            print(f"检测到 {count} 场未完成的对局，可通过【2. 继续对局】恢复。")

    def _print_main_menu(self):
        print("\n==========  棋类对战与数据统计系统  ==========")
        print("1. 开始新对局")
        print("2. 继续对局")
        print("3. 查看历史数据")
        print("4. 数据分析中心")
        print("5. 退出系统")
        print("0. 系统配置")

    # ----- battles -----
    def _select_player(self, label, exclude_id=None):
        while True:
            players = self.players.list_players()
            if players:
                print("已有玩家: " + ", ".join(f"[{p.player_id}]{p.name}" for p in players))
            else:
                print("暂无玩家，输入新名称即可创建。")
            text = self._input(f"{label}（空行取消）: ")
            if not text:
                return None
            player = self._resolve_player(text)
            if player is None:
                player = self.players.create_player(text)
                if player is None:
                    print("创建玩家失败：名称无效或已存在。")
                    continue
                print(f"已创建玩家 {player.name}（编号 {player.player_id}）")
            if exclude_id is not None and player.player_id == exclude_id:
                print("该玩家已作为对手选中，请选择其他玩家。")
                continue
            return player

    def _start_new_battle(self):
        print("请选择游戏类型: 1. 五子棋  2. 中国象棋  0. 返回")
        choice = self._read_choice(("0", "1", "2"))
        if choice == "0":
            return
        game_type = "gomoku" if choice == "1" else "xiangqi"
        p1 = self._select_player("请输入第一位玩家")
        if p1 is None:
            return
        p2 = self._select_player("请输入第二位玩家", exclude_id=p1.player_id)
        if p2 is None:
            return
        game = GAME_CLASSES[game_type](p1, p2, self.db, self.config)
        self._play(game)

    def _continue_battle(self):
        unfinished = self.db.get_unfinished_games()
        if not unfinished:
            print("当前没有未完成的对局。")
            return
        for record in unfinished:
            p1 = self.db.get_player(record["player1_id"])
            p2 = self.db.get_player(record["player2_id"])
            names = f"{p1['name'] if p1 else '?'} vs {p2['name'] if p2 else '?'}"
            print(f"[{record['game_id']}] {GAME_LABELS.get(record['game_type'], record['game_type'])} | "
                  f"{names} | 开始: {_fmt_time(record['start_time'])} | 已走 {record['total_moves']} 手")
        text = self._input("请输入要继续的对局编号（空行返回）: ")
        if not text:
            return
        if not text.isdigit():
            print("请输入有效的对局编号。")
            return
        record = next((g for g in unfinished if g["game_id"] == int(text)), None)
        if record is None:
            print("未找到该未完成对局。")
            return
        p1 = self.players.get_player(record["player1_id"])
        p2 = self.players.get_player(record["player2_id"])
        if p1 is None or p2 is None:
            print("对局玩家数据缺失，无法恢复。")
            return
        game = GAME_CLASSES[record["game_type"]](p1, p2, self.db, self.config)
        game.attach(record["game_id"], record["start_time"])
        tokens = [t for t in (record["move_sequence"] or "").split(";") if t]
        try:
            game.restore(tokens)
        except ValueError as exc:
            print(f"对局数据恢复失败: {exc}")
            return
        print(f"已恢复到第 {len(tokens)} 手，继续对战。")
        self._play(game)

    def _play(self, game):
        result = game.run()
        if result == "suspended":
            print("已返回主菜单。")

    # ----- history -----
    def _view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        names = {p["player_id"]: p["name"] for p in self.db.list_players()}
        for g in games:
            winner = names.get(g["winner_id"], "-") if g["winner_id"] is not None else "-"
            print("-" * 60)
            print(f"对局编号: {g['game_id']}   类型: {GAME_LABELS.get(g['game_type'], g['game_type'])}"
                  f"   状态: {STATUS_LABELS.get(g['status'], g['status'])}"
                  f"   结果: {RESULT_LABELS.get(g['result'], g['result'])}")
            print(f"玩家: {names.get(g['player1_id'], '?')}(先手) vs {names.get(g['player2_id'], '?')}")
            print(f"开始时间: {_fmt_time(g['start_time'])}   结束时间: {_fmt_time(g['end_time'])}")
            print(f"总步数: {g['total_moves']}   胜者: {winner}")
            print(f"走法序列: {g['move_sequence'] or '-'}")
        print("-" * 60)
        print(f"共 {len(games)} 条记录。")

    # ----- analysis -----
    def _analysis_center(self):
        while True:
            print("\n---------- 数据分析中心 ----------")
            print("1. 近7日对战频次排行")
            print("2. 胜率统计")
            print("3. 开局热力图与高频走法序列")
            print("4. 导出分析结果(CSV)")
            print("0. 返回上级菜单")
            choice = self._read_choice(("0", "1", "2", "3", "4"))
            if choice == "0":
                return
            if choice == "1":
                self._show_activity()
            elif choice == "2":
                self._show_win_rate()
            elif choice == "3":
                self._show_opening()
            elif choice == "4":
                self._export_report()

    def _show_activity(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("暂无玩家数据。")
            return
        print("排名  玩家          近7日场次")
        for idx, (name, count) in enumerate(ranking, 1):
            print(f"{idx:<5} {name:<13} {count}")

    def _show_win_rate(self):
        text = self._input("请输入玩家名称或编号: ")
        player = self._resolve_player(text) if text else None
        if player is None:
            print("未找到该玩家。")
            return
        print("游戏类型: 1. 全部  2. 五子棋  3. 中国象棋")
        choice = self._read_choice(("1", "2", "3"))
        game_type = {"1": None, "2": "gomoku", "3": "xiangqi"}[choice]
        pid = player.player_id
        print(f"总胜率: {self.analytics.get_win_rate(pid, game_type) * 100:.2f}%")
        weekly = self.analytics.get_win_rate_by_period(pid, "weekly", game_type)
        monthly = self.analytics.get_win_rate_by_period(pid, "monthly", game_type)
        print("按周统计:")
        for key, rate in weekly.items():
            print(f"  {key}: {rate * 100:.2f}%")
        print("按月统计:")
        for key, rate in monthly.items():
            print(f"  {key}: {rate * 100:.2f}%")
        levels = {"novice": "新手对手", "intermediate": "中级对手", "expert": "高手对手"}
        print("按对手等级统计:")
        for level, rate in self.analytics.get_win_rate_by_opponent_level(pid, game_type).items():
            print(f"  {levels.get(level, level)}: {rate * 100:.2f}%")

    def _show_opening(self):
        heat = self.analytics.get_opening_heatmap(opening_moves=10, game_type="gomoku")
        print("五子棋开局热力图（前10手）:")
        print(self.analytics.render_heatmap_ascii(heat))
        sequences = self.analytics.mine_opening_sequences("gomoku", 10, min_support=2, max_length=3)
        if not sequences:
            print("暂无满足支持度的高频走法序列。")
            return
        print("高频走法序列（前10条）:")
        for seq, support in sequences[:10]:
            print(f"  {' -> '.join(seq)}  (支持度 {support})")

    def _export_report(self):
        print("请选择报告类型: 1. 对战频次排行  2. 胜率统计  3. 开局序列  0. 返回")
        choice = self._read_choice(("0", "1", "2", "3"))
        if choice == "0":
            return
        report = {"1": "activity", "2": "win_rate", "3": "opening"}[choice]
        default_path = os.path.join(self._data_dir(), f"{report}_{int(time.time())}.csv")
        path = self._input(f"请输入导出路径（默认 {default_path}）: ") or default_path
        try:
            rows = self.analytics.export_report_csv(path, report, days=7, game_type=None)
        except (OSError, ValueError) as exc:
            print(f"导出失败: {exc}")
            return
        print(f"导出成功，共 {rows} 条记录：{os.path.abspath(path)}")

    # ----- system configuration -----
    def _system_config(self):
        while True:
            print("\n---------- 系统配置 ----------")
            print("1. 玩家管理")
            print("2. 棋盘显示样式")
            print("3. 清空所有数据")
            print("0. 返回上级菜单")
            choice = self._read_choice(("0", "1", "2", "3"))
            if choice == "0":
                return
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._set_style()
            elif choice == "3":
                self._clear_data()

    def _manage_players(self):
        while True:
            players = self.players.list_players()
            print("当前玩家: " + (", ".join(f"[{p.player_id}]{p.name}" for p in players) or "无"))
            print("1. 创建玩家  2. 删除玩家  0. 返回")
            choice = self._read_choice(("0", "1", "2"))
            if choice == "0":
                return
            if choice == "1":
                name = self._input("请输入玩家名称: ")
                player = self.players.create_player(name)
                if player is None:
                    print("创建失败：名称为空、过长或已存在。")
                else:
                    print(f"已创建玩家 {player.name}（编号 {player.player_id}）")
            else:
                text = self._input("请输入要删除的玩家名称或编号: ")
                player = self._resolve_player(text) if text else None
                if player is None:
                    print("未找到该玩家。")
                elif self.players.delete_player(player.player_id):
                    print(f"已删除玩家 {player.name}。")
                else:
                    print("删除失败。")

    def _set_style(self):
        current = self.config.get_board_style()
        print(f"当前显示样式: {STYLE_LABELS.get(current, current)}")
        print("1. 紧凑  2. 标准  3. 扩展  0. 返回")
        choice = self._read_choice(("0", "1", "2", "3"))
        if choice == "0":
            return
        style = ["compact", "standard", "expanded"][int(choice) - 1]
        if style in BOARD_STYLES and self.config.set_board_style(style):
            print(f"已切换为{STYLE_LABELS[style]}模式。")

    def _clear_data(self):
        confirm = self._input("此操作将清空所有对局、玩家与操作日志，并恢复默认配置。输入 YES 确认: ")
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset_to_default()
        print("所有数据已清空，系统已恢复默认状态。")
