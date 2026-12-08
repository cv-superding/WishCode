/* 贪吃蛇纯逻辑：不依赖 DOM、计时器、存储或网络。 */
(function (root) {
  "use strict";

  const DIRECTIONS = Object.freeze({
    up: Object.freeze({ x: 0, y: -1 }),
    down: Object.freeze({ x: 0, y: 1 }),
    left: Object.freeze({ x: -1, y: 0 }),
    right: Object.freeze({ x: 1, y: 0 })
  });
  const same = (a, b) => a.x === b.x && a.y === b.y;
  const opposite = (a, b) => a.x + b.x === 0 && a.y + b.y === 0;

  function create(options) {
    const settings = options || {};
    const columns = settings.columns === undefined ? 20 : settings.columns;
    const rows = settings.rows === undefined ? 20 : settings.rows;
    const random = settings.random || Math.random;
    if (!Number.isInteger(columns) || !Number.isInteger(rows) || columns < 4 || rows < 4) {
      throw new RangeError("棋盘宽高必须是至少为 4 的整数。");
    }
    let snake, direction, queued, food, score, phase, reason;

    function placeFood() {
      const occupied = new Set(snake.map((cell) => cell.x + "," + cell.y));
      const free = [];
      for (let y = 0; y < rows; y += 1) {
        for (let x = 0; x < columns; x += 1) {
          if (!occupied.has(x + "," + y)) free.push({ x, y });
        }
      }
      if (free.length === 0) return null;
      // 枚举空格，避免接近满盘时随机重试不结束。
      const value = random();
      const fraction = Number.isFinite(value) ? Math.max(0, Math.min(value, 0.9999999999999999)) : 0;
      return free[Math.floor(fraction * free.length)];
    }

    function snapshot() {
      return {
        columns, rows,
        snake: snake.map((cell) => ({ x: cell.x, y: cell.y })),
        direction: { x: direction.x, y: direction.y },
        food: food ? { x: food.x, y: food.y } : null,
        score, phase, reason
      };
    }

    function reset() {
      const x = Math.floor(columns / 2);
      const y = Math.floor(rows / 2);
      snake = [{ x, y }, { x: x - 1, y }, { x: x - 2, y }];
      direction = DIRECTIONS.right;
      queued = [];
      score = 0;
      phase = "ready";
      reason = "";
      food = placeFood();
      return snapshot();
    }

    function start() {
      if (phase === "ready" || phase === "paused") phase = "running";
      return snapshot();
    }

    function pause() {
      if (phase === "running") {
        phase = "paused";
        queued = [];
      }
      return snapshot();
    }

    function turn(name) {
      if (phase !== "running" || !Object.prototype.hasOwnProperty.call(DIRECTIONS, name)) return false;
      const next = DIRECTIONS[name];
      const previous = queued.length ? queued[queued.length - 1] : direction;
      // 每个 tick 仅应用一次转向，快速输入不会在同一格内反向。
      if (queued.length >= 2 || same(previous, next) || opposite(previous, next)) return false;
      queued.push(next);
      return true;
    }

    function tick() {
      if (phase !== "running") return snapshot();
      if (queued.length) direction = queued.shift();
      const next = { x: snake[0].x + direction.x, y: snake[0].y + direction.y };
      if (next.x < 0 || next.x >= columns || next.y < 0 || next.y >= rows) {
        phase = "over";
        reason = "wall";
        queued = [];
        return snapshot();
      }
      const grows = food !== null && same(next, food);
      // 非增长时尾巴会腾空，允许进入本 tick 离开的尾格。
      const body = grows ? snake : snake.slice(0, -1);
      if (body.some((cell) => same(next, cell))) {
        phase = "over";
        reason = "self";
        queued = [];
        return snapshot();
      }
      snake.unshift(next);
      if (grows) {
        score += 10;
        food = placeFood();
        if (food === null) {
          phase = "won";
          reason = "full";
          queued = [];
        }
      } else {
        snake.pop();
      }
      return snapshot();
    }

    reset();
    return Object.freeze({ snapshot, reset, start, pause, turn, tick });
  }

  root.SnakeGame = Object.freeze({ create });
})(globalThis);
