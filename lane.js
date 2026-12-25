"use strict";

// The JavaScript target emits observations. Python checks them independently.
function tick(state, frame, fault) {
  const turn = Math.ceil(frame / 30);
  const lane = (turn * 7 + Math.floor(turn / 3)) % 3;
  const player = (lane + (turn % 5 === 0 ? 1 : 0)) % 3;
  let event = "";
  if (frame % 30 === 0) {
    if (player === lane) {
      event = "hit";
      state.combo = Math.min(3, state.combo + 1);
      state.score += state.combo * 10;
      if (fault && frame === 240) state.score += 10;
    } else {
      event = "miss";
      state.combo = 0;
    }
  }
  return {lane, player, event, score: state.score, combo: state.combo};
}

if (typeof module !== "undefined") module.exports = {tick};
if (typeof document !== "undefined") {
  const el = id => document.getElementById(id);
  const ctx = el("track").getContext("2d");
  const run = el("run"), bug = el("bug"), save = el("save");
  let frame = 0, last, rows, state, fault, url, handle;

  function draw(i, scene) {
    ctx.clearRect(0, 0, 960, 390);
    ctx.font = "bold 23px monospace";
    ctx.fillStyle = "#c4d8f4";
    ctx.fillText("SCORE  " + scene.score, 42, 55);
    ctx.fillText("COMBO  ×" + scene.combo, 710, 55);
    for (let lane = 0; lane < 3; lane++) {
      const y = 125 + 89 * lane;
      ctx.fillStyle = lane === scene.player ? "#163b46" : "#192b42";
      ctx.fillRect(40, y - 34, 880, 68);
      for (let x = 60; x < 910; x += 44) {
        ctx.fillStyle = "#395066";
        ctx.fillRect(x, y, 13, 2);
      }
    }
    const x = 880 - ((i - 1) % 30) * 760 / 29;
    const y = 125 + scene.lane * 89;
    ctx.fillStyle = "#ffbd6d";
    ctx.beginPath();
    ctx.arc(x, y, 14, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = "#65eed4";
    ctx.lineWidth = 6;
    ctx.strokeRect(96, 101 + scene.player * 89, 48, 48);
    ctx.fillStyle = "#65eed4";
    ctx.fillRect(40, 366, i * 880 / 600, 5);
  }

  function advance(now) {
    if (last === null || now <= last) {
      last = now;
      handle = requestAnimationFrame(advance);
      return;
    }
    frame++;
    const scene = tick(state, frame, fault);
    rows.push([frame, (now - last).toFixed(4), scene.event, scene.score].join(","));
    last = now;
    draw(frame, scene);
    el("status").textContent = frame + " / 600";
    if (frame === 600) {
      url = URL.createObjectURL(new Blob([rows.join("\n")], {type: "text/csv"}));
      save.href = url;
      save.download = fault ? "run.csv" : "baseline.csv";
      save.hidden = false;
      run.disabled = bug.disabled = false;
      el("status").textContent = "已完成 · " + save.download;
      return;
    }
    // Delay scheduling the next frame without blocking the UI thread.
    if (fault && [217, 218, 454].includes(frame)) {
      handle = setTimeout(() => { handle = requestAnimationFrame(advance); }, 55);
    } else {
      handle = requestAnimationFrame(advance);
    }
  }
  run.onclick = () => {
    if (url) URL.revokeObjectURL(url);
    save.hidden = run.disabled = bug.disabled = true;
    frame = 0;
    last = null;
    fault = bug.checked;
    state = {combo: 0, score: 0};
    rows = ["frame,frame_ms,event,score"];
    handle = requestAnimationFrame(advance);
  };
  document.addEventListener("visibilitychange", () => {
    if (document.hidden && run.disabled) {
      clearTimeout(handle);
      cancelAnimationFrame(handle);
      run.disabled = bug.disabled = false;
      el("status").textContent = "页面已隐藏，本次采样作废，请重新运行";
    }
  });
  draw(1, tick({combo: 0, score: 0}, 1, false));
}
