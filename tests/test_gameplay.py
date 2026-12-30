"""Run real inline game logic with inert browser UI/timer adapters."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")
NODE_HARNESS = r"""
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const input = JSON.parse(fs.readFileSync(0, 'utf8'));
const noop = () => {};
const drawing = new Proxy({}, {
  get(target, key) { return key in target ? target[key] : noop; }
});
const elements = new Map();
function element(selector) {
  if (!elements.has(selector)) {
    elements.set(selector, {
      textContent: '', hidden: false, disabled: false, value: '105',
      dataset: {}, style: {}, classList: { add: noop, remove: noop },
      append: noop, addEventListener: noop, getContext: () => drawing
    });
  }
  return elements.get(selector);
}
const storage = new Map();
const context = vm.createContext({
  assert,
  document: {
    querySelector: element, querySelectorAll: () => [],
    createElement: () => ({
      textContent: '', value: '', style: {}, setAttribute: noop,
      append: noop, addEventListener: noop, focus: noop
    }),
    addEventListener: noop, hidden: false
  },
  localStorage: {
    getItem: key => storage.get(key) ?? null,
    setItem: (key, value) => storage.set(key, String(value))
  },
  setInterval: () => 1, clearInterval: noop
});
vm.runInContext('Math.random = () => 0.125;', context);
vm.runInContext(input.script, context, { filename: input.filename, timeout: 1000 });
vm.runInContext(`{\n${input.scenario}\n}`, context, { filename: 'regression-scenario', timeout: 1000 });
"""


@unittest.skipUnless(NODE, "Node.js is required for inline JavaScript regression tests")
class GameplayRegressionTest(unittest.TestCase):
    def run_game(self, filename, scenario):
        assert NODE is not None
        html = (PROJECT_ROOT / filename).read_text(encoding="utf-8")
        scripts = re.findall(r"<script>([\s\S]*?)</script>", html)
        self.assertEqual(len(scripts), 1)
        result = subprocess.run(
            [NODE, "-e", NODE_HARNESS],
            input=json.dumps({"filename": filename, "script": scripts[0],
                              "scenario": scenario}),
            capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_first_hold_stays_disabled_until_the_active_piece_locks(self):
        self.run_game("tetris.html", """
          resetGame();
          start();
          assert.equal(canHold, true);
          hold();
          assert.equal(canHold, false, 'first hold must remain disabled');
          const before = JSON.stringify({current, currentPos, holdPiece, nextPiece});
          hold();
          assert.equal(JSON.stringify({current, currentPos, holdPiece, nextPiece}), before,
                       'a second hold before locking must do nothing');
          dropHard();
          assert.equal(state, 'playing');
          assert.equal(canHold, true, 'locking a piece must restore hold availability');
        """)

    def test_occupied_hold_spawn_ends_game_without_overwriting_landed_blocks(self):
        self.run_game("tetris.html", """
          resetGame();
          start();
          holdPiece = { type: 'O', matrix: SHAPES.O.matrix.map(row => [...row]),
                        color: SHAPES.O.color, glow: SHAPES.O.glow };
          grid[0][4] = '#occupied';
          const before = JSON.stringify(grid);
          hold();
          assert.equal(state, 'over', 'an overlapping held piece must end the game');
          assert.equal(canHold, false);
          assert.equal(pauseBtn.disabled, true);
          dropHard();
          dropSoft();
          moveLeft();
          assert.equal(JSON.stringify(grid), before, 'landed blocks must not be overwritten');
        """)

    def test_snake_eating_last_free_cell_finishes_without_freezing(self):
        self.run_game("snake.html", """
          snake = [{x: 0, y: 0}];
          for (let y = 0; y < cells; y++) {
            for (let x = 0; x < cells; x++) {
              if (!(y === 0 && (x === 0 || x === 1))) snake.push({x, y});
            }
          }
          assert.equal(snake.length, cells * cells - 1);
          direction = queued = dirs.right;
          food = {x: 1, y: 0};
          state = 'playing';
          pauseBtn.disabled = false;
          score = 0;
          tick();
          assert.equal(snake.length, cells * cells);
          assert.equal(score, 10);
          assert.equal(state, 'over', 'a full board must finish the game');
          assert.equal(food, null, 'no food can be placed on a full board');
          assert.equal(pauseBtn.disabled, true);
          assert.equal(overlay.hidden, false);
          assert.match(overlayTitle.textContent, /成功/);
          assert.equal(Number(lengthEl.textContent), cells * cells);
          tick();
          assert.equal(snake.length, cells * cells, 'finished games must not advance');
          start();
          assert.equal(state, 'playing', 'a completed game must remain restartable');
          assert.equal(snake.length, 3);
        """)

    def test_unblocked_hold_swap_still_allows_play_and_prevents_repeated_hold(self):
        self.run_game("tetris.html", """
          resetGame();
          start();
          const originalType = current.type;
          holdPiece = { type: 'O', matrix: SHAPES.O.matrix.map(row => [...row]),
                        color: SHAPES.O.color, glow: SHAPES.O.glow };
          hold();
          assert.equal(state, 'playing');
          assert.equal(current.type, 'O');
          assert.equal(holdPiece.type, originalType);
          assert.equal(canHold, false);
          hold();
          assert.equal(current.type, 'O');
          dropHard();
          assert.equal(state, 'playing');
          assert.equal(canHold, true);
        """)

    def test_snake_food_uses_the_only_remaining_free_cell(self):
        self.run_game("snake.html", """
          snake = [];
          for (let y = 0; y < cells; y++) {
            for (let x = 0; x < cells; x++) {
              if (x !== cells - 1 || y !== cells - 1) snake.push({x, y});
            }
          }
          assert.equal(placeFood(), true);
          assert.equal(food.x, cells - 1);
          assert.equal(food.y, cells - 1);
        """)

    def test_snake_normal_eating_and_wall_collision_are_preserved(self):
        self.run_game("snake.html", """
          reset();
          start();
          food = {x: 11, y: 10};
          tick();
          assert.equal(state, 'playing');
          assert.equal(score, 10);
          assert.equal(snake.length, 4);
          assert.equal(snake.some(p => p.x === food.x && p.y === food.y), false);
          snake = [{x: cells - 1, y: 10}, {x: cells - 2, y: 10}];
          direction = queued = dirs.right;
          tick();
          assert.equal(state, 'over');
          assert.equal(pauseBtn.disabled, true);
        """)

    def test_connect_four_wins_in_all_directions_and_stops_play(self):
        self.run_game("connect4.html", """
          for (const moves of [
            [0, 0, 1, 1, 2, 2, 3], [0, 1, 0, 1, 0, 1, 0],
            [0, 1, 1, 2, 4, 2, 2, 3, 4, 3, 5, 3, 3],
            [6, 5, 5, 4, 2, 4, 4, 3, 2, 3, 1, 3, 3]
          ]) {
            reset();
            moves.forEach(drop);
            assert.equal(result, 1);
            const before = JSON.stringify(board);
            drop(6);
            assert.equal(JSON.stringify(board), before);
          }
        """)

    def test_connect_four_full_column_keeps_turn_and_full_board_draws(self):
        self.run_game("connect4.html", """
          for (let i = 0; i < 6; i++) drop(0);
          drop(0);
          assert.equal(turn, 1);
          assert.equal(board[0][0], 2);
          reset();
          const rows = ['1122112', '2211221', '1122112',
                        '2211221', '1122112', '2211221'];
          board = rows.map(row => Array.from(row, Number));
          board[0][0] = 0;
          turn = 1;
          drop(0);
          assert.equal(result, 0);
          reset();
          assert.equal(result, null);
          assert.ok(board.every(row => row.every(cell => cell === 0)));
        """)

    def test_reversi_only_bracketed_lines_flip_and_illegal_move_keeps_turn(self):
        self.run_game("reversi.html", """
          play(0);
          assert.equal(turn, 1);
          play(19);
          assert.equal(board[19], 1);
          assert.equal(board[27], 1);
          assert.equal(board[28], 1);
          assert.equal(board[35], 1);
          assert.equal(board[36], 2);
          assert.equal(turn, 2);
          board = Array(64).fill(0);
          board[27] = board[28] = board[35] = 2;
          board[18] = board[20] = board[34] = 1;
          turn = 1;
          play(36);
          assert.ok([27, 28, 35].every(i => board[i] === 1));
        """)

    def test_reversi_passes_and_finishes_even_when_empty_squares_remain(self):
        self.run_game("reversi.html", """
          board = Array(64).fill(1);
          board[0] = board[3] = board[63] = 0;
          board[1] = board[4] = 2;
          play(0);
          assert.equal(turn, 1);
          assert.equal(finished, false);
          assert.match(document.querySelector('#status').textContent, /跳過/);
          play(3);
          assert.equal(board[63], 0);
          assert.equal(finished, true);
          assert.match(document.querySelector('#status').textContent, /黑棋獲勝/);
          reset();
          assert.equal(finished, false);
          assert.equal(board.filter(v => v !== 0).length, 4);
        """)

    def test_sudoku_distinguishes_incomplete_conflicting_and_solved_boards(self):
        self.run_game("sudoku.html", """
          const message = document.querySelector('#status');
          loadPuzzle(0);
          check();
          assert.match(message.textContent, /尚有/);
          cells[0].value = '2';
          check();
          assert.equal(cells[0].className, 'conflict');
          assert.match(message.textContent, /重複/);
          cells[0].value = '4'; // conflicts only in the 3 × 3 box
          check();
          assert.equal(cells[0].className, 'conflict');
          loadPuzzle(1);
          assert.equal(cells[0].value, '2');
          assert.equal(cells[0].readOnly, true);
          assert.equal(cells[1].value, '');
          assert.equal(cells[1].readOnly, false);
          const solutions = [
            '628714593714539682539628741461973825973852416852461937186347259295186374347295168',
            '296537184184926357357814296429365718635178429718249635571482963842693571963751842',
            '457928316892631745163574289628315497531749862974286153249863571386157924715492638'
          ];
          assert.equal(puzzles.length, solutions.length);
          solutions.forEach((solution, index) => {
            loadPuzzle(index);
            cells.forEach((cell, i) => {
              if (cell.readOnly) assert.equal(cell.value, solution[i]);
              else cell.value = solution[i];
            });
            check();
            assert.match(message.textContent, /完成/);
          });
        """)

    def test_sokoban_rejects_walls_and_box_chains_and_undo_restores_push(self):
        self.run_game("sokoban.html", """
          loadLevel(0);
          move('U');
          assert.equal(history.length, 0);
          'LDR'.split('').forEach(move);
          const before = JSON.stringify({player, boxes: [...boxes]});
          move('R');
          assert.equal(won, true);
          move('U');
          assert.equal(history.length, 4);
          undo();
          assert.equal(won, false);
          assert.equal(JSON.stringify({player, boxes: [...boxes]}), before);
          resetLevel();
          assert.equal(history.length, 0);
          player = width + 2;
          boxes = new Set([width + 3, width + 4]);
          move('R');
          assert.equal(history.length, 0);
          assert.equal(player, width + 2);
        """)

    def test_all_sokoban_levels_can_be_completed(self):
        self.run_game("sokoban.html", """
          const solutions = ['LDRR', 'UUURRDLRD', 'LLRURUL'];
          assert.equal(levels.length, solutions.length);
          solutions.forEach((solution, index) => {
            loadLevel(index);
            [...solution].forEach(move);
            assert.equal(won, true);
            assert.ok([...boxes].every(box => goals.has(box)));
            assert.equal(document.querySelector('#next').disabled, index === solutions.length - 1);
          });
        """)


if __name__ == "__main__":
    unittest.main()
