"""界面层测试：dummy 视频/音频驱动下创建窗口，验证点击、插旗、重开与难度切换。"""

import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
import pytest

import ui
from src.game import CellState, GameState, ScoreStore


@pytest.fixture
def app(tmp_path):
    application = ui.MinesweeperUI()
    # 使用临时成绩文件，避免测试污染项目根目录
    application.scores = ScoreStore(tmp_path / "best_times.json")
    yield application
    pygame.quit()


def _click(application, cell, button=1):
    """把棋盘格坐标换算成像素坐标后模拟一次鼠标按下。"""
    x = ui.MARGIN + cell[1] * application.cell_size + application.cell_size // 2
    y = application.board_top + cell[0] * application.cell_size + application.cell_size // 2
    application.handle_event(
        pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"pos": (x, y), "button": button})
    )


def _key(application, key):
    application.handle_event(
        pygame.event.Event(pygame.KEYDOWN, {"key": key, "mod": 0, "unicode": ""})
    )


def test_left_click_reveals_and_starts_timer(app):
    _click(app, (4, 4))

    assert app.game.state is GameState.PLAYING
    assert app.game.board.cell(4, 4).state is CellState.REVEALED
    assert app.timer.running is True


def test_right_click_toggles_flag(app):
    _click(app, (0, 0), button=3)
    assert app.game.board.cell(0, 0).state is CellState.FLAGGED
    assert app.game.remaining_mines == app.mine_count - 1

    _click(app, (0, 0), button=3)
    assert app.game.board.cell(0, 0).state is CellState.COVERED
    assert app.game.remaining_mines == app.mine_count


def test_face_click_restarts(app):
    _click(app, (4, 4))
    _click(app, (0, 0), button=3)
    face = app._face_rect()

    app.handle_event(
        pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"pos": face.center, "button": 1})
    )

    assert app.game.state is GameState.READY
    assert app.game.flagged_count == 0
    assert app.timer.seconds(pygame.time.get_ticks()) == 0


def test_r_key_restarts(app):
    _click(app, (4, 4))
    _key(app, pygame.K_r)

    assert app.game.state is GameState.READY
    assert app.game.revealed_count == 0


def test_click_outside_board_is_ignored(app):
    app.handle_event(
        pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"pos": (2, 2), "button": 1})
    )

    assert app.game.state is GameState.READY


@pytest.mark.parametrize(
    "key, index, rows, cols, mines, cell_size",
    [
        (pygame.K_2, 1, 16, 16, 40, 32),
        (pygame.K_3, 2, 16, 30, 99, 32),
    ],
)
def test_difficulty_switch_resizes(app, key, index, rows, cols, mines, cell_size):
    _key(app, key)

    assert app.level == index
    assert app.game.state is GameState.READY
    assert app.game.board.rows == rows
    assert app.game.board.cols == cols
    assert app.game.board.mine_count == mines
    assert app.cell_size == cell_size
    assert app.screen.get_size() == (app.width, app.height)


def test_draw_runs_for_every_difficulty(app):
    for level in range(len(ui.DIFFICULTIES)):
        app.set_difficulty(level)
        app.draw(1000)  # 各难度布局都能正常绘制


def test_double_click_chord_reveals_neighbors(app):
    app.game.reveal(4, 4)

    target = None
    for r in range(app.game.board.rows):
        for c in range(app.game.board.cols):
            cell = app.game.board.cell(r, c)
            if cell.state is not CellState.REVEALED or cell.adjacent == 0:
                continue
            if any(
                app.game.board.cell(nr, nc).state is CellState.COVERED
                and not app.game.board.cell(nr, nc).is_mine
                for nr, nc in app.game.board.neighbors(r, c)
            ):
                target = (r, c)
                break
        if target:
            break
    assert target is not None

    row, col = target
    for nr, nc in app.game.board.neighbors(row, col):
        if app.game.board.cell(nr, nc).is_mine:
            app.game.toggle_flag(nr, nc)

    _click(app, target)
    _click(app, target)

    for nr, nc in app.game.board.neighbors(row, col):
        cell = app.game.board.cell(nr, nc)
        if not cell.is_mine:
            assert cell.state is CellState.REVEALED


def test_difficulty_chip_click(app):
    """点击难度按钮与按快捷键效果一致。"""
    rect = app._difficulty_rects()[2]
    app.handle_event(
        pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"pos": rect.center, "button": 1})
    )

    assert app.level == 2
    assert app.game.board.cols == 30
    assert app.game.board.mine_count == 99


def test_leaderboard_overlay_toggle_and_close(app):
    app.scores.add(0, 35)
    _key(app, pygame.K_l)

    assert app.show_scores is True
    app.draw(0)  # 有记录时浮层可以正常绘制

    _key(app, pygame.K_l)
    assert app.show_scores is False

    _key(app, pygame.K_l)
    _click(app, (4, 4))
    assert app.show_scores is False
    assert app.game.state is GameState.READY  # 点击只关闭浮层，不落到棋盘上


def test_win_records_best_time(app):
    """通过界面逐格揭开全部安全格，胜利后应写入成绩。"""
    for row in range(app.rows):
        for col in range(app.cols):
            if app.game.is_over:
                break
            if app.game.board.cell(row, col).is_mine:
                continue
            if app.game.board.cell(row, col).state is CellState.REVEALED:
                continue
            _click(app, (row, col))
        if app.game.is_over:
            break

    assert app.game.state is GameState.WON
    assert app._last_rank == 1
    assert app.scores.top(0) == [0]
    assert app.scores.path.exists()


def test_timer_start_stop_and_cap():
    timer = ui.Timer()

    assert timer.seconds(500) == 0
    timer.start(1000)
    assert timer.seconds(1999) == 0
    assert timer.seconds(2500) == 1

    timer.stop(3000)
    assert timer.seconds(999999) == 2

    timer.reset()
    assert timer.seconds(999999) == 0


# ---------------- PvP 界面测试 ----------------


@pytest.fixture
def pvp_app():
    """创建一个顶层 App 并切换到 PvP 模式。"""
    application = ui.App()
    application.switch_to_pvp()
    yield application
    pygame.quit()


def _pvp_click(application, player, cell, button=1):
    """在 PvP 某一侧的棋盘上点击某格。"""
    left, right = application.pvp._side_rects()
    side = left if player == 1 else right
    x = side.x + cell[1] * application.pvp.cell_size + application.pvp.cell_size // 2
    y = side.y + cell[0] * application.pvp.cell_size + application.pvp.cell_size // 2
    application.handle_event(
        pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"pos": (x, y), "button": button})
    )


def test_pvp_same_mine_layout(pvp_app):
    """PvP 两侧棋盘的雷图必须一致（由 PvpMatch 保证）。"""
    match = pvp_app.pvp.match
    p1_mines = {
        (r, c)
        for r in range(match.rows)
        for c in range(match.cols)
        if match.p1.board.cell(r, c).is_mine
    }
    p2_mines = {
        (r, c)
        for r in range(match.rows)
        for c in range(match.cols)
        if match.p2.board.cell(r, c).is_mine
    }
    assert p1_mines == p2_mines


def test_pvp_left_click_reveals_only_left(pvp_app):
    """点击左侧只揭开玩家 1 的格子，玩家 2 不受影响。"""
    _pvp_click(pvp_app, 1, (0, 0))

    match = pvp_app.pvp.match
    # 玩家 1 该格可能被揭开，也可能因为是中心自动首击之外未触发 BFS
    # 重点是：玩家 2 的 (0, 0) 一定还是 COVERED
    assert match.p2.board.cell(0, 0).state is CellState.COVERED


def test_pvp_right_click_flags_only_right(pvp_app):
    """右键右侧只影响玩家 2。"""
    _pvp_click(pvp_app, 2, (0, 0), button=3)

    match = pvp_app.pvp.match
    assert match.p2.board.cell(0, 0).state is CellState.FLAGGED
    assert match.p1.board.cell(0, 0).state is CellState.COVERED


def test_pvp_bust_p2_creates_result(pvp_app):
    """玩家 2 踩雷后立即有胜负结果。"""
    match = pvp_app.pvp.match
    mine = next(
        (r, c)
        for r in range(match.rows)
        for c in range(match.cols)
        if match.p2.board.cell(r, c).is_mine
    )
    _pvp_click(pvp_app, 2, mine)

    assert match.result is not None
    assert match.result.reason == "p2_busted"
    assert match.p1.state is not GameState.LOST


def test_pvp_esc_returns_to_menu(pvp_app):
    """PvP 模式按 Esc 应返回主菜单。"""
    pvp_app.handle_event(
        pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_ESCAPE, "mod": 0, "unicode": ""})
    )
    assert pvp_app.state == ui.App.STATE_MENU


def test_pvp_difficulty_switch_keyboard(pvp_app):
    """按 1/2/3 应切换 PvP 难度并重开对局。"""
    initial_level = pvp_app.pvp.level
    # 按 2（中级）
    pvp_app.handle_event(
        pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_2, "mod": 0, "unicode": ""})
    )
    assert pvp_app.pvp.level == 1  # 中级索引
    assert pvp_app.pvp.rows == 16
    # 再按回 1（初级）
    pvp_app.handle_event(
        pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_1, "mod": 0, "unicode": ""})
    )
    assert pvp_app.pvp.level == 0
    assert pvp_app.pvp.rows == 10


def test_pvp_record_persisted_after_bust(pvp_app):
    """玩家 2 踩雷后，PvP 战绩应写入 ScoreStore。"""
    match = pvp_app.pvp.match
    mine = next(
        (r, c)
        for r in range(match.rows)
        for c in range(match.cols)
        if match.p2.board.cell(r, c).is_mine
    )
    _pvp_click(pvp_app, 2, mine)

    # 玩家 1 视角：胜场 +1
    wins, losses = pvp_app.scores.pvp_record(pvp_app.pvp.level)
    assert wins == 1
    assert losses == 0


def test_pvp_wins_displayed_in_header(pvp_app):
    """PvP 顶栏应显示战绩（绘制不报错）。"""
    # 先制造一场胜负
    match = pvp_app.pvp.match
    mine = next(
        (r, c)
        for r in range(match.rows)
        for c in range(match.cols)
        if match.p1.board.cell(r, c).is_mine
    )
    _pvp_click(pvp_app, 1, mine)

    # 绘制两帧（闪烁动画两态）
    pvp_app.pvp.draw(0)
    pvp_app.pvp.draw(400)  # 切换闪烁状态
    # 不抛异常即通过
