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
