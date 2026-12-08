/* 页面适配层：绘制、输入、单一计时器和可降级的本地最高分。 */
(function () {
  "use strict";

  const game = SnakeGame.create();
  const byId = (id) => document.getElementById(id);
  const canvas = byId("canvas");
  const context = canvas.getContext("2d");
  const board = byId("game");
  const primary = byId("primary");
  const restart = byId("restart");
  const directions = Array.from(document.querySelectorAll("[data-direction]"));
  const keyDirections = { ArrowUp: "up", ArrowDown: "down", ArrowLeft: "left", ArrowRight: "right", w: "up", s: "down", a: "left", d: "right" };
  const storageKey = "snake-demo.v1.best";
  const maxScore = (20 * 20 - 3) * 10;
  let best = 0;
  let storageAvailable = true;
  let timer = null;
  let autoPaused = false;

  function storageFallback() {
    storageAvailable = false;
    byId("storage-note").textContent = "浏览器限制了本地存储，最高分暂存于本页；游戏不受影响。";
  }
  try {
    const stored = window.localStorage.getItem(storageKey);
    const parsed = stored === null ? 0 : Number(stored);
    if (Number.isSafeInteger(parsed) && parsed >= 0 && parsed <= maxScore && parsed % 10 === 0) best = parsed;
  } catch (_) {
    storageFallback();
  }

  function stopClock() {
    if (timer !== null) window.clearTimeout(timer);
    timer = null;
  }

  function updateBest(score) {
    if (score <= best) return;
    best = score;
    if (storageAvailable) {
      try { window.localStorage.setItem(storageKey, String(best)); }
      catch (_) { storageFallback(); }
    }
  }

  function draw(state) {
    if (!context) return;
    const unit = canvas.width / state.columns;
    context.fillStyle = "#142e25";
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.strokeStyle = "#234034";
    context.lineWidth = 1;
    context.beginPath();
    for (let index = 1; index < state.columns; index += 1) {
      context.moveTo(index * unit, 0);
      context.lineTo(index * unit, canvas.height);
    }
    for (let index = 1; index < state.rows; index += 1) {
      context.moveTo(0, index * unit);
      context.lineTo(canvas.width, index * unit);
    }
    context.stroke();
    if (state.food) {
      const x = (state.food.x + .5) * unit;
      const y = (state.food.y + .5) * unit;
      context.fillStyle = "#ec8159";
      context.beginPath();
      context.arc(x, y, unit * .29, 0, Math.PI * 2);
      context.fill();
      context.fillStyle = "#d9e5a9";
      context.fillRect(x, y - unit * .43, unit * .15, unit * .13);
    }
    state.snake.forEach((cell, index) => {
      context.fillStyle = index === 0 ? "#d0e8a2" : "#88b967";
      context.fillRect(cell.x * unit + 2, cell.y * unit + 2, unit - 4, unit - 4);
      if (index !== 0) return;
      const centerX = (cell.x + .5) * unit;
      const centerY = (cell.y + .5) * unit;
      const dx = state.direction.x;
      const dy = state.direction.y;
      context.fillStyle = "#142e25";
      [-1, 1].forEach((side) => {
        const x = centerX + dx * unit * .2 - dy * unit * .18 * side;
        const y = centerY + dy * unit * .2 + dx * unit * .18 * side;
        context.fillRect(x - 2, y - 2, 4, 4);
      });
    });
  }

  function render() {
    const state = game.snapshot();
    updateBest(state.score);
    byId("score").textContent = String(state.score);
    byId("best").textContent = String(best);
    const labels = { ready: "准备就绪", running: "游戏中", paused: "已暂停", over: "本局结束", won: "满盘胜利" };
    byId("phase-label").textContent = labels[state.phase];
    const messages = {
      ready: ["↗", "准备好出发了吗？", "点击「开始游戏」，向右出发", "点击开始，向右出发。每吃一颗食物得 10 分。"],
      running: ["", "", "", "正在前进！用方向键、WASD 或下方方向按钮转向。"],
      paused: ["Ⅱ", "休息一下", "点击「继续游戏」再出发", autoPaused ? "窗口失去焦点，已自动暂停。点击继续游戏后再出发。" : "游戏已暂停，点击继续游戏或按空格继续。"],
      over: ["↻", state.reason === "wall" ? "哎呀，撞到墙了" : "哎呀，碰到自己了", "本局 " + state.score + " 分 · 再来一局吧", "本局结束：" + (state.reason === "wall" ? "撞墙" : "碰到自身") + "，得分 " + state.score + "。可以重新开始。"],
      won: ["✦", "整个棋盘都是你的！", "满盘胜利 · " + state.score + " 分", "恭喜填满棋盘，获得胜利！得分 " + state.score + "。"]
    };
    const message = messages[state.phase];
    byId("overlay").hidden = state.phase === "running";
    byId("overlay-icon").textContent = message[0];
    byId("overlay-title").textContent = message[1];
    byId("overlay-detail").textContent = message[2];
    // 仅在状态文本实际变化时更新，避免屏幕阅读器每 tick 重复播报。
    if (byId("game-status").textContent !== message[3]) byId("game-status").textContent = message[3];
    primary.textContent = ({ ready: "开始游戏 →", running: "暂停游戏 Ⅱ", paused: "继续游戏 →", over: "再玩一局 →", won: "再玩一局 →" })[state.phase];
    directions.forEach((button) => { button.disabled = state.phase !== "running"; });
    canvas.setAttribute("aria-label", "贪吃蛇棋盘，" + labels[state.phase] + "，得分 " + state.score + "，蛇长 " + state.snake.length + " 格");
    draw(state);
  }

  function schedule() {
    stopClock();
    if (game.snapshot().phase !== "running") return;
    timer = window.setTimeout(function () {
      timer = null;
      game.tick();
      render();
      schedule();
    }, 150);
  }

  function focusBoard() { board.focus({ preventScroll: true }); }

  function activate() {
    if (!context || document.hidden) return;
    autoPaused = false;
    const phase = game.snapshot().phase;
    if (phase === "running") { game.pause(); stopClock(); }
    else {
      if (phase === "over" || phase === "won") game.reset();
      game.start();
      schedule();
    }
    render();
    focusBoard();
  }

  function restartGame() {
    if (!context || document.hidden) return;
    stopClock();
    autoPaused = false;
    game.reset();
    game.start();
    render();
    schedule();
    focusBoard();
  }

  function pauseOnLeave() {
    if (game.snapshot().phase !== "running") return;
    autoPaused = true;
    game.pause();
    stopClock();
    render();
  }

  primary.addEventListener("click", activate);
  restart.addEventListener("click", restartGame);
  directions.forEach((button) => {
    // 统一 click 支持触屏、鼠标及键盘，不混绑 touch/click 造成重复转向。
    button.addEventListener("click", () => { game.turn(button.dataset.direction); });
  });
  document.addEventListener("keydown", function (event) {
    if (event.altKey || event.ctrlKey || event.metaKey || event.isComposing) return;
    const target = event.target;
    if (target && (target.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName))) return;
    const key = event.key.length === 1 ? event.key.toLowerCase() : event.key;
    const direction = Object.prototype.hasOwnProperty.call(keyDirections, key) ? keyDirections[key] : null;
    if (direction) {
      event.preventDefault();
      if (!event.repeat) game.turn(direction);
      return;
    }
    if (event.code === "Space" || event.key === " ") {
      // 聚焦按钮时保留原生空格激活，避免一次按键触发两次操作。
      if (target && target.closest("button, a")) return;
      event.preventDefault();
      if (!event.repeat) activate();
    } else if (event.key === "Escape") {
      event.preventDefault();
      if (game.snapshot().phase === "running") { autoPaused = false; game.pause(); stopClock(); render(); }
    }
  });
  window.addEventListener("blur", pauseOnLeave);
  window.addEventListener("pagehide", pauseOnLeave);
  document.addEventListener("visibilitychange", () => { if (document.hidden) pauseOnLeave(); });
  render();
  if (!context) {
    primary.disabled = true;
    restart.disabled = true;
    byId("game-status").textContent = "浏览器不支持 Canvas，请使用较新的 Chrome、Edge、Firefox 或 Safari。";
    byId("overlay-title").textContent = "暂时无法绘制棋盘";
    byId("overlay-detail").textContent = "请换用支持 Canvas 的浏览器";
  }
})();
