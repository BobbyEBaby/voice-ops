"use strict";
// Voice Ops, the battlefield in 3D. Loaded before game.js, and draws what game.js keeps (G, TEAMS, MY, DIRS, mic ...).
//
// The battle stays on its grid of one-meter squares (relay/battle.py); this draws it as a camera sees it, looking down
// at it at a slant and turned any way round it. The view is orthographic, as in the classic isometric games: a meter is
// as long near as far. The ground, and any level plane above it, is a plain 2D transform of the canvas (onPlane), so
// anything flat (the ground, shadows, the rings under the soldiers, the tops of things) is drawn on it as if from above.
// Anything standing up is drawn back to front, square by square: each piece of cover is cut into its squares, so a
// soldier beside a building is in front of the part of it behind them and behind the part in front of them.
//
// The camera: the mouse wheel zooms where you point, dragging moves the battlefield, dragging with the right (or
// middle) button turns the camera and tilts it, Q and E turn it an eighth of a turn, 0 shows the whole battlefield.
// "Up", "down", "left" and "right" in an order are ways on the screen: gridWay() turns each into the way on the
// battlefield nearest to it for the way the camera is turned, and the compass in the corner shows them.

// ---- the camera ---------------------------------------------------------------------------------------------------
// It starts an eighth of a turn round, the battlefield a diamond as in the classic isometric games (Orange's landing
// zone at the top left, Blue's at the bottom right).
const START_YAW = Math.PI / 4;
const view = { dpr: 1, w: 0, h: 0, cell: 20, zoom: 1, camX: 0, camY: 0, yaw: START_YAW, yawTo: START_YAW, tilt: 0.72 };
const ZOOM_MAX_CELL = 150;               // pixels a meter, zoomed all the way in
const ZOOM_STEP = 0.0018;                // zoom per pixel of wheel (a notch of a mouse wheel is about 100)
const TILT_MIN = 0.45, TILT_MAX = 1.4;   // how far down the camera looks: about 26° to 80° below the horizon
const TURN_STEP = Math.PI / 4;           // Q and E: an eighth of a turn
const TALLEST = 3.7;                     // meters: the tallest thing on the battlefield, to fit it in the window
const drag = { active: false, turning: false, x: 0, y: 0 };
let C = 1, N = 0, SP = Math.sin(view.tilt), CP = Math.cos(view.tilt);   // the turn's cos and sin; the tilt's

function setCamera() {
  C = Math.cos(view.yaw);
  N = Math.sin(view.yaw);
  SP = Math.sin(view.tilt);
  CP = Math.cos(view.tilt);
}

function viewScale() { return view.cell * view.zoom; }
function maxZoom() { return Math.max(1, ZOOM_MAX_CELL / view.cell); }

/** Where the point (x, y) of the battlefield, z meters up, is on the canvas. */
function proj(x, y, z = 0) {
  const s = viewScale(), dx = x - view.camX, dy = y - view.camY;
  return [view.w / 2 + (dx * C - dy * N) * s, view.h / 2 + ((dx * N + dy * C) * SP - z * CP) * s];
}
/** How near the camera a point of the battlefield is: bigger is nearer, and drawn later. */
function depth(x, y) { return x * N + y * C; }
/** A wall facing this way (nx, ny) on the battlefield can be seen. */
function facesCamera(nx, ny) { return nx * N + ny * C > 1e-6; }

/** The canvas's transform for the level plane z meters up: what is drawn on it in meters lands where it should. */
function onPlane(z = 0) {
  const s = viewScale(), d = view.dpr;
  const a = s * C, b = s * N * SP, c = -s * N, e = s * C * SP;
  const tx = view.w / 2 - (a * view.camX + c * view.camY), ty = view.h / 2 - (b * view.camX + e * view.camY) - z * CP * s;
  ctx.setTransform(d * a, d * b, d * c, d * e, d * tx, d * ty);
}
function onScreen() { ctx.setTransform(view.dpr, 0, 0, view.dpr, 0, 0); }

/** The point of the ground under the canvas point (px, py). */
function groundAt(px, py) {
  const s = viewScale(), rx = (px - view.w / 2) / s, ry = (py - view.h / 2) / (s * SP);
  return [view.camX + C * rx + N * ry, view.camY - N * rx + C * ry];
}

/** Pixels a meter that fit the whole battlefield (and what stands on it) in the window, the camera as it is. */
function fitCell() {
  const f = G.field;
  if (!f) return view.cell;
  let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
  for (const [x, y] of [[0, 0], [f.w, 0], [0, f.h], [f.w, f.h]]) {
    const dx = x - f.w / 2, dy = y - f.h / 2;
    for (const z of [-0.7, TALLEST]) {
      const X = dx * C - dy * N, Y = (dx * N + dy * C) * SP - z * CP;
      x0 = Math.min(x0, X); x1 = Math.max(x1, X); y0 = Math.min(y0, Y); y1 = Math.max(y1, Y);
    }
  }
  const pad = 22;
  return Math.max(4, Math.min((view.w - 2 * pad) / (x1 - x0), (view.h - 2 * pad) / (y1 - y0)));
}

/** At zoom 1 the battlefield fills the window as the camera turns; zoomed in, a meter stays the same size. */
function refit() {
  if (!G.field) return;
  const cell = fitCell();
  if (Math.abs(cell - view.cell) > 1e-3) {
    if (view.zoom > 1) view.zoom = Math.max(1, (view.zoom * view.cell) / cell);
    view.cell = cell;
  }
}

/** The zoom within its limits, and the middle of the view always over the battlefield. */
function clampCamera() {
  const m = G.field;
  if (!m) return;
  view.zoom = Math.max(1, Math.min(maxZoom(), view.zoom));
  view.camX = Math.max(0, Math.min(m.w, view.camX));
  view.camY = Math.max(0, Math.min(m.h, view.camY));
}

/** The view on (x, y): zoomed all the way out, the whole battlefield, in the middle. */
function lookAt(x, y) {
  const m = G.field;
  if (!m) return;
  if (view.zoom <= 1.001) {
    view.camX = m.w / 2;
    view.camY = m.h / 2;
  } else {
    view.camX = x;
    view.camY = y;
  }
  clampCamera();
}

/** Zooms by `factor`, keeping the ground under the canvas point (px, py) where it is. Zooming out as far as it goes
 *  puts the whole battlefield back in the middle. */
function zoomAt(factor, px, py) {
  if (!G.field) return;
  const [gx, gy] = groundAt(px, py);
  view.zoom = Math.max(1, Math.min(maxZoom(), view.zoom * factor));
  if (view.zoom < 1.02) view.zoom = 1;
  if (view.zoom === 1 && factor < 1) {
    lookAt(G.field.w / 2, G.field.h / 2);
    return;
  }
  const [hx, hy] = groundAt(px, py);
  view.camX += gx - hx;
  view.camY += gy - hy;
  clampCamera();
}

/** Turns the camera by `by` (Q and E), to the nearest eighth of a turn: after turning it by hand, it lines up again. */
function turnCamera(by) { view.yawTo = Math.round((view.yawTo + by) / TURN_STEP) * TURN_STEP; }

/** The camera turns smoothly to where it was turned to. */
function updateCamera(dt) {
  const d = view.yawTo - view.yaw;
  view.yaw = Math.abs(d) < 1e-4 ? view.yawTo : view.yaw + d * Math.min(1, dt * 9);
  setCamera();
  refit();
}

/** While the soldier spoken to last moves, the view (zoomed in) keeps it in the middle half of the window. */
function followBot(dt) {
  const b = keySoldier(MY);
  if (!b || drag.active || !b.moving || view.zoom <= 1.001) return;
  const [px, py] = proj(b.rx + 0.5, b.ry + 0.5, 0.9);
  if (Math.abs(px - view.w / 2) < view.w / 4 && Math.abs(py - view.h / 2) < view.h / 4) return;
  const k = Math.min(1, dt * 3);
  view.camX += (b.rx + 0.5 - view.camX) * k;
  view.camY += (b.ry + 0.5 - view.camY) * k;
  clampCamera();
}

function layout() {
  const r = canvas.getBoundingClientRect();
  view.dpr = window.devicePixelRatio || 1;
  view.w = r.width;
  view.h = r.height;
  canvas.width = Math.max(1, Math.round(r.width * view.dpr));
  canvas.height = Math.max(1, Math.round(r.height * view.dpr));
  setCamera();
  if (!G.field) return;
  view.cell = fitCell();
  clampCamera();
}

// ---- which way is which -------------------------------------------------------------------------------------------
const WAYS = ["up", "right", "down", "left"];
const SCREEN_WAYS = { up: [0, -1], right: [1, 0], down: [0, 1], left: [-1, 0] };

/** The way on the battlefield an order's "up" (right, down, left) means, the camera turned as it is (or is turning to):
 *  the one of the four nearest to that way on the screen. Seen corner-on, "up" is up and to the right. */
function gridWay(word) {
  const [wx, wy] = SCREEN_WAYS[word], a = 0.01;                  // a hair clockwise: a corner-on view settles the same way
  const ux = wx * Math.cos(a) - wy * Math.sin(a), uy = wx * Math.sin(a) + wy * Math.cos(a);
  const c = Math.cos(view.yawTo), n = Math.sin(view.yawTo);
  let best = word, most = -Infinity;
  for (const g of WAYS) {
    const d = DIRS[g], sx = d.dx * c - d.dy * n, sy = d.dx * n + d.dy * c, dot = sx * ux + sy * uy;
    if (dot > most) { most = dot; best = g; }
  }
  return best;
}
/** The word for a way on the battlefield, the camera as it is ("up" if it goes up the screen). */
function screenWord(g) { return WAYS.find((w) => gridWay(w) === g) || g; }
/** An order's ways on the screen, as ways on the battlefield (what the match server goes by). */
function onField(actions) {
  return actions.map((a) => ((a.kind === "move" || a.kind === "shoot") && SCREEN_WAYS[a.dir] ? { ...a, dir: gridWay(a.dir) } : a));
}

// ---- colours and light --------------------------------------------------------------------------------------------
const GROUND = ["#5d6746", "#535d3d"];          // the squares, in a faint checker so they can be counted
const SHADOW = "rgba(0, 0, 0, 0.26)";
const LX = -0.6, LY = -0.8;                     // the way to the sun, on the battlefield: from the north-west, high up
const SHADOW_X = 0.32, SHADOW_Y = 0.42;         // how far a shadow reaches for each meter of height
const tints = new Map();

function rgbOf(hex) {
  const v = parseInt(hex.slice(1), 16);
  return [(v >> 16) & 255, (v >> 8) & 255, v & 255];
}
/** The colour a little darker (k < 1) or lighter (k > 1). */
function tint(hex, k) {
  const key = hex + k.toFixed(2);
  let out = tints.get(key);
  if (!out) {
    const [r, g, b] = rgbOf(hex), f = (c) => Math.max(0, Math.min(255, Math.round(c * k)));
    out = `rgb(${f(r)}, ${f(g)}, ${f(b)})`;
    tints.set(key, out);
  }
  return out;
}
/** How lit a wall facing (nx, ny) is. */
function lightOn(nx, ny) { return 0.8 + 0.2 * (nx * LX + ny * LY); }
/** The sun's way across the screen, for highlights on round things. */
function sunOnScreen() {
  const x = LX * C - LY * N, y = (LX * N + LY * C) * SP - 1.2, l = Math.hypot(x, y) || 1;
  return [x / l, y / l];
}

// ---- drawing helpers ----------------------------------------------------------------------------------------------
function roundRect(c, x, y, w, h, r) {
  c.beginPath();
  c.moveTo(x + r, y);
  c.arcTo(x + w, y, x + w, y + h, r);
  c.arcTo(x + w, y + h, x, y + h, r);
  c.arcTo(x, y + h, x, y, r);
  c.arcTo(x, y, x + w, y, r);
  c.closePath();
}
function circle(x, y, r) {
  ctx.beginPath();
  ctx.arc(x, y, r, 0, Math.PI * 2);
  ctx.fill();
}
function polyPath(pts) {
  ctx.beginPath();
  ctx.moveTo(pts[0][0], pts[0][1]);
  for (let i = 1; i < pts.length; i++) ctx.lineTo(pts[i][0], pts[i][1]);
  ctx.closePath();
}
function fillPoly(pts, color) {
  polyPath(pts);
  ctx.fillStyle = color;
  ctx.fill();
}
function lerp2(a, b, t) { return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t]; }
/** A point of a quad on the canvas (corners: bottom-left, bottom-right, top-right, top-left), u across, v up. */
function quadAt(q, u, v) { return lerp2(lerp2(q[0], q[1], u), lerp2(q[3], q[2], u), v); }
function quadPart(q, u0, v0, u1, v1, color) {
  fillPoly([quadAt(q, u0, v0), quadAt(q, u1, v0), quadAt(q, u1, v1), quadAt(q, u0, v1)], color);
}
function quadLine(q, u0, v0, u1, v1) {
  const a = quadAt(q, u0, v0), b = quadAt(q, u1, v1);
  ctx.moveTo(a[0], a[1]);
  ctx.lineTo(b[0], b[1]);
}
function edgeLine(a, b) {
  ctx.moveTo(a[0], a[1]);
  ctx.lineTo(b[0], b[1]);
}
const EDGE = "rgba(20, 18, 12, 0.35)";
function px(m, least = 1) { return Math.max(least, m * viewScale()); }

/** An upright box, x0..x1 by y0..y1 on the battlefield and z0..z1 high, cut to the square at `cut` ([x, y]) if given.
 *  The walls that face the camera, then the top. face(q, ...) dresses a wall that is the box's own outside (not where
 *  it was cut); onTop() draws on its top, in meters, cut to the square. */
function drawBox(b, cut) {
  const e = 0.02;                                              // squares overlap a hair: no seams between them
  const x0 = cut ? Math.max(b.x0, cut[0] - e) : b.x0, x1 = cut ? Math.min(b.x1, cut[0] + 1 + e) : b.x1;
  const y0 = cut ? Math.max(b.y0, cut[1] - e) : b.y0, y1 = cut ? Math.min(b.y1, cut[1] + 1 + e) : b.y1;
  if (x1 - x0 < 1e-4 || y1 - y0 < 1e-4) return;
  const sx0 = x0 <= b.x0 + 1e-6, sx1 = x1 >= b.x1 - 1e-6, sy0 = y0 <= b.y0 + 1e-6, sy1 = y1 >= b.y1 - 1e-6;
  const walls = [[x0, y1, x1, y1, 0, 1, sy1, sx0, sx1], [x1, y0, x0, y0, 0, -1, sy0, sx1, sx0],
                 [x1, y1, x1, y0, 1, 0, sx1, sy1, sy0], [x0, y0, x0, y1, -1, 0, sx0, sy0, sy1]];
  for (const [ax, ay, bx, by, nx, ny, own, ownA, ownB] of walls) {
    if (!facesCamera(nx, ny)) continue;
    const q = [proj(ax, ay, b.z0), proj(bx, by, b.z0), proj(bx, by, b.z1), proj(ax, ay, b.z1)];
    fillPoly(q, tint(b.side, lightOn(nx, ny)));
    if (own && b.face) b.face(q, ax, ay, bx, by, nx, ny);
    if (own) {                                                 // its outline: the top edge, and its own corners
      ctx.strokeStyle = EDGE;
      ctx.lineWidth = 1;
      ctx.beginPath();
      edgeLine(q[3], q[2]);
      if (ownA) edgeLine(q[0], q[3]);
      if (ownB) edgeLine(q[1], q[2]);
      ctx.stroke();
    }
  }
  const t = [proj(x0, y0, b.z1), proj(x1, y0, b.z1), proj(x1, y1, b.z1), proj(x0, y1, b.z1)];
  fillPoly(t, b.top);
  if (b.onTop) {
    ctx.save();
    onPlane(b.z1);
    ctx.beginPath();
    ctx.rect(x0, y0, x1 - x0, y1 - y0);
    ctx.clip();
    b.onTop(b);
    ctx.restore();
  }
  ctx.strokeStyle = EDGE;
  ctx.lineWidth = 1;
  ctx.beginPath();
  if (sy0) edgeLine(t[0], t[1]);
  if (sx1) edgeLine(t[1], t[2]);
  if (sy1) edgeLine(t[2], t[3]);
  if (sx0) edgeLine(t[3], t[0]);
  ctx.stroke();
}

/** Boxes in one square, the farthest first. */
function drawBoxesIn(boxes, x, y) {
  const inside = boxes.filter((b) => b.x0 < x + 1 && b.x1 > x && b.y0 < y + 1 && b.y1 > y);
  const mid = (b) => depth((Math.max(b.x0, x) + Math.min(b.x1, x + 1)) / 2, (Math.max(b.y0, y) + Math.min(b.y1, y + 1)) / 2);
  inside.sort((a, b) => mid(a) - mid(b) || a.z0 - b.z0);
  for (const b of inside) drawBox(b, [x, y]);
}

/** An upright prism on a convex footprint (points on the battlefield), z0..z1 high: its walls facing the camera, then
 *  its top. face(q) and top(q) dress them (q: the quad on the canvas). */
function drawPrism(pts, z0, z1, side, top, face, onTopQuad) {
  let cx = 0, cy = 0;
  for (const [x, y] of pts) { cx += x / pts.length; cy += y / pts.length; }
  for (let i = 0; i < pts.length; i++) {
    const a = pts[i], b = pts[(i + 1) % pts.length];
    let nx = b[1] - a[1], ny = a[0] - b[0];
    if (nx * ((a[0] + b[0]) / 2 - cx) + ny * ((a[1] + b[1]) / 2 - cy) < 0) { nx = -nx; ny = -ny; }
    const l = Math.hypot(nx, ny) || 1;
    nx /= l; ny /= l;
    if (!facesCamera(nx, ny)) continue;
    const q = [proj(a[0], a[1], z0), proj(b[0], b[1], z0), proj(b[0], b[1], z1), proj(a[0], a[1], z1)];
    fillPoly(q, tint(side, lightOn(nx, ny)));
    if (face) face(q);
    ctx.strokeStyle = EDGE;
    ctx.lineWidth = 1;
    ctx.beginPath();
    edgeLine(q[3], q[2]);
    ctx.stroke();
  }
  const t = pts.map(([x, y]) => proj(x, y, z1));
  fillPoly(t, top);
  if (onTopQuad) onTopQuad(t);
  ctx.strokeStyle = EDGE;
  ctx.lineWidth = 1;
  polyPath(t);
  ctx.stroke();
}

/** An upright cylinder: shaded round its side, the top lighter. bands: heights of rings round it. */
function drawCylinder(x, y, r, z0, z1, color, top, bands = []) {
  const s = viewScale(), [bx, by] = proj(x, y, z0), [tx, ty] = proj(x, y, z1), rx = r * s, ry = r * s * SP;
  const [lx] = sunOnScreen();
  const g = ctx.createLinearGradient(bx - rx, 0, bx + rx, 0);
  g.addColorStop(0, tint(color, lx < 0 ? 1.1 : 0.62));
  g.addColorStop(0.5, tint(color, 0.92));
  g.addColorStop(1, tint(color, lx < 0 ? 0.62 : 1.1));
  ctx.beginPath();
  ctx.moveTo(bx - rx, by);
  ctx.ellipse(bx, by, rx, ry, 0, Math.PI, 0, true);
  ctx.lineTo(tx + rx, ty);
  ctx.ellipse(tx, ty, rx, ry, 0, 0, Math.PI, true);
  ctx.closePath();
  ctx.fillStyle = g;
  ctx.fill();
  if (bands.length) {
    ctx.strokeStyle = "rgba(0, 0, 0, 0.3)";
    ctx.lineWidth = px(0.025);
    for (const z of bands) {
      const [cx, cy] = proj(x, y, z);
      ctx.beginPath();
      ctx.ellipse(cx, cy, rx, ry, 0, 0, Math.PI);
      ctx.stroke();
    }
  }
  ctx.beginPath();
  ctx.ellipse(tx, ty, rx, ry, 0, 0, Math.PI * 2);
  ctx.fillStyle = top;
  ctx.fill();
  ctx.strokeStyle = EDGE;
  ctx.lineWidth = 1;
  ctx.stroke();
}

/** A round thing (a crown of leaves, a head): a ball, lit from the sun's side. */
function drawBall(x, y, z, r, color, light = 1) {
  const [cx, cy] = proj(x, y, z), R = r * viewScale(), [lx, ly] = sunOnScreen();
  ctx.fillStyle = tint(color, 0.8);
  circle(cx, cy, R);
  ctx.fillStyle = tint(color, 1.02 * light);
  circle(cx + lx * R * 0.18, cy + ly * R * 0.18, R * 0.78);
  ctx.fillStyle = "rgba(255, 255, 255, 0.12)";
  circle(cx + lx * R * 0.42, cy + ly * R * 0.42, R * 0.32);
}

/** A line between two points of the battlefield (x, y, z), w meters thick. */
function drawLine3(a, b, w, color) {
  const A = proj(a[0], a[1], a[2]), B = proj(b[0], b[1], b[2]);
  ctx.strokeStyle = color;
  ctx.lineWidth = px(w);
  ctx.lineCap = "round";
  ctx.beginPath();
  ctx.moveTo(A[0], A[1]);
  ctx.lineTo(B[0], B[1]);
  ctx.stroke();
}

// ---- the cover, as things standing on the battlefield -------------------------------------------------------------
/** The battlefield's cover cut into its squares, each with what to draw there, and the shadows it casts. Made once for
 *  a battlefield. */
function buildScene(f) {
  const items = [], shadows = [];
  const add = (x, y, draw, depthOf) => items.push({ x, y, draw, depthOf });
  for (const p of f.cover) {
    const r = rngFrom(p.seed), has = new Set(p.cells.map(([x, y]) => `${x},${y}`));
    switch (p.kind) {
      case "building": {
        const b = { x0: p.x0 + 0.05, y0: p.y0 + 0.05, x1: p.x0 + p.w - 0.05, y1: p.y0 + p.h - 0.05, z0: 0, z1: 3.2,
                    side: "#a3a6a9", top: "#80858b", face: windowWall, onTop: roof };
        const ax = b.x0 + 0.4 + r() * (b.x1 - b.x0 - 1.5), ay = b.y0 + 0.4 + r() * (b.y1 - b.y0 - 1.3);
        const unit = { x0: ax, y0: ay, x1: ax + 0.75, y1: ay + 0.55, z0: 3.2, z1: 3.65, side: "#686c71", top: "#777b80",
                       onTop: fan };
        const hx = b.x0 + 0.3 + r() * 0.4, hy = b.y1 - 0.9;
        const hatch = { x0: hx, y0: hy, x1: hx + 0.45, y1: hy + 0.45, z0: 3.2, z1: 3.3, side: "#5d6166", top: "#6e7277" };
        const boxes = [b, unit, hatch];
        for (const [x, y] of p.cells) add(x, y, () => drawBoxesIn(boxes, x, y));
        shadows.push({ box: b, h: 3.2 });
        break;
      }
      case "sandbags": case "nest": {
        for (const [x, y] of p.cells) {
          const W = has.has(`${x - 1},${y}`), E = has.has(`${x + 1},${y}`);
          const Nn = has.has(`${x},${y - 1}`), S = has.has(`${x},${y + 1}`);
          const b = { x0: W ? x : x + 0.16, x1: E ? x + 1 : x + 0.84, y0: Nn ? y : y + 0.16, y1: S ? y + 1 : y + 0.84,
                      z0: 0, z1: 0.88, side: "#b39f77", top: "#c4b28a", face: bagWall, onTop: bagTop };
          add(x, y, () => drawBox(b, [x, y]));
          shadows.push({ box: b, h: 0.88 });
        }
        break;
      }
      case "crates": {
        for (const [x, y] of p.cells) {
          const k = 0.38 + r() * 0.05, a = (r() - 0.5) * 0.35, stack = r() < 0.35, a2 = a + (r() - 0.5) * 0.6;
          const sq = (cx, cy, h, turn) => [[-h, -h], [h, -h], [h, h], [-h, h]].map(([u, v]) =>
            [cx + u * Math.cos(turn) - v * Math.sin(turn), cy + u * Math.sin(turn) + v * Math.cos(turn)]);
          const low = sq(x + 0.5, y + 0.5, k, a), high = stack ? sq(x + 0.5 + (r() - 0.5) * 0.1, y + 0.5, 0.27, a2) : null;
          add(x, y, () => {
            drawPrism(low, 0, 2 * k, "#9c7140", "#ae8350", crateFace, crateTop);
            if (high) drawPrism(high, 2 * k, 2 * k + 0.54, "#a07544", "#b3884f", crateFace, crateTop);
          });
          shadows.push({ box: { x0: x + 0.12, y0: y + 0.12, x1: x + 0.88, y1: y + 0.88 }, h: stack ? 1.3 : 0.8 });
        }
        break;
      }
      case "barrels": {
        const color = ["#58714a", "#8a5634", "#4c6a85"][p.seed % 3];
        for (const [x, y] of p.cells) {
          const at = [[0.3, 0.3], [0.7, 0.36], [0.45, 0.72]].map(([bx, by]) =>
            [x + bx + (r() - 0.5) * 0.08, y + by + (r() - 0.5) * 0.08]);
          add(x, y, () => {
            for (const [bx, by] of at.slice().sort((a, b) => depth(a[0], a[1]) - depth(b[0], b[1]))) {
              drawCylinder(bx, by, 0.2, 0, 0.92, color, tint(color, 1.18), [0.3, 0.62]);
            }
          });
          for (const [bx, by] of at) shadows.push({ round: [bx, by, 0.2], h: 0.92 });
        }
        break;
      }
      case "barrier": {
        for (const [x, y] of p.cells) {
          const along = p.across, at = along ? x : y, mid = (along ? y : x) + 0.5;    // runs along x (across) or y
          const ends = along ? [has.has(`${x - 1},${y}`), has.has(`${x + 1},${y}`)] : [has.has(`${x},${y - 1}`), has.has(`${x},${y + 1}`)];
          const a0 = at + (ends[0] ? -0.02 : 0.04), a1 = at + (ends[1] ? 1.02 : 0.96);
          add(x, y, () => drawBarrier(along, mid, a0, a1, !ends[0], !ends[1], ends[0] ? at : null));
          shadows.push({ box: along ? { x0: a0, x1: a1, y0: mid - 0.3, y1: mid + 0.3 }
                                    : { x0: mid - 0.3, x1: mid + 0.3, y0: a0, y1: a1 }, h: 0.82 });
        }
        break;
      }
      case "trees": {
        for (const [x, y] of p.cells) {
          const crowns = [[x + 0.5, y + 0.5, 2.25, 0.62]];
          for (let i = 0; i < 3; i++) crowns.push([x + 0.25 + r() * 0.5, y + 0.25 + r() * 0.5, 1.75 + r() * 0.9, 0.34 + r() * 0.14]);
          add(x, y, () => {
            drawCylinder(x + 0.5, y + 0.5, 0.1, 0, 1.9, "#5a4630", "#6b5539");
            const order = crowns.slice().sort((a, b) => depth(a[0], a[1]) - depth(b[0], b[1]) || a[2] - b[2]);
            for (const [cx, cy, cz, cr] of order) drawBall(cx, cy, cz, cr, "#3a5f33");
          });
          shadows.push({ round: [x + 0.5, y + 0.5, 0.7], h: 2.3 });
        }
        break;
      }
      case "wreck": {
        // a burnt-out tank, 3 meters long and 2 wide, still smoking a little
        const cx = p.x0 + p.w / 2, cy = p.y0 + p.h / 2, along = p.across;
        const flip = r() < 0.5 ? -1 : 1, aim = (r() - 0.5) * 0.8;
        const box = (l0, l1, w0, w1, z0, z1, side, top, face, onTop) => (along
          ? { x0: cx + l0, x1: cx + l1, y0: cy + w0, y1: cy + w1, z0, z1, side, top, face, onTop }
          : { x0: cx + w0, x1: cx + w1, y0: cy + l0, y1: cy + l1, z0, z1, side, top, face, onTop });
        const boxes = [box(-1.42, 1.42, -0.96, -0.54, 0, 0.6, "#2e312c", "#3a3e37", trackWall),
                       box(-1.42, 1.42, 0.54, 0.96, 0, 0.6, "#2e312c", "#3a3e37", trackWall),
                       box(-1.28, 1.28, -0.6, 0.6, 0.25, 1.0, "#4f5546", "#5a6150", null, burnt)];
        for (const [x, y] of p.cells) add(x, y, () => drawBoxesIn(boxes, x, y));
        const cells = p.cells;
        add(cx - 0.5, cy - 0.5, (now) => drawTurret(cx, cy, along, flip, aim, p.seed, now),
            () => Math.max(...cells.map(([x, y]) => depth(x + 0.5, y + 0.5))) + 0.01);
        shadows.push({ box: { x0: p.x0 + 0.05, y0: p.y0 + 0.05, x1: p.x0 + p.w - 0.05, y1: p.y0 + p.h - 0.05 }, h: 1.2 });
        break;
      }
    }
  }
  f.items = items;
  f.shadows = shadows;
}

// what the walls and tops of the cover look like
function windowWall(q, ax, ay, bx, by) {
  const len = Math.hypot(bx - ax, by - ay);
  quadPart(q, 0, 0, 1, 0.06, "rgba(40, 40, 40, 0.35)");                 // the foot of the wall
  quadPart(q, 0, 0.95, 1, 1, "rgba(255, 255, 255, 0.18)");               // the parapet's lip
  if (len < 0.55) return;
  const u0 = 0.5 - 0.3 / len, u1 = 0.5 + 0.3 / len;
  quadPart(q, u0 - 0.04 / len, 0.33, u1 + 0.04 / len, 0.72, "#c8cbce");    // a window with its frame
  quadPart(q, u0, 0.36, u1, 0.69, "#2a3340");
  quadPart(q, u0, 0.6, u1, 0.69, "rgba(140, 170, 200, 0.25)");
}
function roof(b) {
  ctx.strokeStyle = "#6a6f75";
  ctx.lineWidth = 0.14;
  ctx.strokeRect(b.x0 + 0.1, b.y0 + 0.1, b.x1 - b.x0 - 0.2, b.y1 - b.y0 - 0.2);
  ctx.strokeStyle = "rgba(0, 0, 0, 0.1)";
  ctx.lineWidth = 0.03;
  ctx.beginPath();
  for (let x = Math.ceil(b.x0); x < b.x1; x++) { ctx.moveTo(x, b.y0 + 0.2); ctx.lineTo(x, b.y1 - 0.2); }
  ctx.stroke();
}
function fan(b) {
  ctx.fillStyle = "#4a4e52";
  ctx.beginPath();
  ctx.arc((b.x0 + b.x1) / 2, (b.y0 + b.y1) / 2, 0.19, 0, Math.PI * 2);
  ctx.fill();
}
function bagWall(q, ax, ay, bx, by) {
  const horiz = Math.abs(by - ay) < 1e-6, a = horiz ? ax : ay, b = horiz ? bx : by, len = Math.abs(b - a) || 1;
  ctx.strokeStyle = "rgba(96, 80, 50, 0.6)";
  ctx.lineWidth = px(0.025);
  ctx.beginPath();
  quadLine(q, 0, 0.5, 1, 0.5);
  for (const [row, off] of [[0, 0], [1, 0.25]]) {
    for (let k = Math.ceil((Math.min(a, b) - off) / 0.5); k * 0.5 + off < Math.max(a, b); k++) {
      const u = Math.abs(k * 0.5 + off - a) / len;
      if (u > 0.02 && u < 0.98) quadLine(q, u, row * 0.5 + 0.04, u, row * 0.5 + 0.46);
    }
  }
  ctx.stroke();
  quadPart(q, 0, 0.42, 1, 0.5, "rgba(0, 0, 0, 0.08)");                  // each row's bags bulge
  quadPart(q, 0, 0.92, 1, 1, "rgba(0, 0, 0, 0.08)");
}
function bagTop(b) {
  const across = b.x1 - b.x0 >= b.y1 - b.y0;
  ctx.fillStyle = "#c9b790";
  ctx.strokeStyle = "#8a7853";
  ctx.lineWidth = 0.03;
  const [a0, a1, w0, w1] = across ? [b.x0, b.x1, b.y0, b.y1] : [b.y0, b.y1, b.x0, b.x1], mid = (w0 + w1) / 2;
  for (const [r0, r1, off] of [[w0 + 0.02, mid - 0.01, 0], [mid + 0.01, w1 - 0.02, 0.25]]) {
    for (let k = Math.floor((a0 - off) / 0.5); k * 0.5 + off < a1; k++) {
      const s0 = k * 0.5 + off + 0.02, s1 = k * 0.5 + off + 0.48;
      if (across) roundRect(ctx, s0, r0, s1 - s0, r1 - r0, 0.09);
      else roundRect(ctx, r0, s0, r1 - r0, s1 - s0, 0.09);
      ctx.fill();
      ctx.stroke();
    }
  }
}
function crateFace(q) {
  ctx.strokeStyle = "rgba(80, 54, 26, 0.85)";
  ctx.lineWidth = px(0.04);
  ctx.beginPath();
  for (const [u0, v0, u1, v1] of [[0.07, 0.07, 0.93, 0.07], [0.93, 0.07, 0.93, 0.93], [0.93, 0.93, 0.07, 0.93],
                                  [0.07, 0.93, 0.07, 0.07], [0.07, 0.07, 0.93, 0.93]]) quadLine(q, u0, v0, u1, v1);
  ctx.stroke();
}
function crateTop(t) {
  ctx.strokeStyle = "rgba(90, 62, 30, 0.8)";
  ctx.lineWidth = px(0.04);
  ctx.beginPath();
  const q = [t[0], t[1], t[2], t[3]];
  for (const [u0, v0, u1, v1] of [[0.08, 0.08, 0.92, 0.08], [0.92, 0.08, 0.92, 0.92], [0.92, 0.92, 0.08, 0.92],
                                  [0.08, 0.92, 0.08, 0.08], [0.08, 0.08, 0.92, 0.92], [0.92, 0.08, 0.08, 0.92]]) {
    quadLine(q, u0, v0, u1, v1);
  }
  ctx.stroke();
}
function trackWall(q, ax, ay, bx, by) {
  const len = Math.hypot(bx - ax, by - ay);
  ctx.strokeStyle = "rgba(90, 96, 86, 0.7)";
  ctx.lineWidth = px(0.03);
  ctx.beginPath();
  for (let u = 0.11 / len; u < 1; u += 0.22 / len) quadLine(q, u, 0.08, u, 0.92);
  ctx.stroke();
}
function burnt(b) {
  ctx.fillStyle = "rgba(120, 72, 40, 0.45)";
  ctx.beginPath();
  ctx.ellipse(b.x0 + (b.x1 - b.x0) * 0.25, b.y0 + (b.y1 - b.y0) * 0.4, 0.3, 0.22, 0.4, 0, Math.PI * 2);
  ctx.fill();
  ctx.fillStyle = "rgba(20, 20, 16, 0.4)";
  ctx.beginPath();
  ctx.ellipse(b.x0 + (b.x1 - b.x0) * 0.72, b.y0 + (b.y1 - b.y0) * 0.6, 0.32, 0.26, 0, 0, Math.PI * 2);
  ctx.fill();
}
// A concrete road barrier's section, across it and up (meters): a wide foot, sides sloping in to a narrow top. Its
// sloped sides face partly up, so they are seen from any side, even when it runs straight away from the camera.
const BARRIER = [[-0.3, 0], [-0.3, 0.07], [-0.12, 0.82], [0.12, 0.82], [0.3, 0.07], [0.3, 0]];
const CONCRETE = "#a19f96";

/** How lit a face is, its normal (nx, ny, nz) of length 1: from the sun's side, and facing up. */
function lightOn3(nx, ny, nz) { return 0.8 + 0.2 * (nx * LX + ny * LY) + 0.14 * nz; }
/** A face with this normal can be seen (the camera looks down at a slant from the near side). */
function faces3(nx, ny, nz) { return (nx * N + ny * C) * CP + nz * SP > 1e-6; }

/** A barrier, or the part of it in one square: running along x (along) or y, its middle line at `mid` across, from a0
 *  to a1. cap0, cap1: it ends there, so its end shows. joint: where it carries on from the square before, a seam. */
function drawBarrier(along, mid, a0, a1, cap0, cap1, joint) {
  const pt = (t, w, z) => (along ? proj(t, mid + w, z) : proj(mid + w, t, z));
  const [ux, uy] = along ? [1, 0] : [0, 1];                       // along it, on the battlefield
  const [vx, vy] = along ? [0, 1] : [1, 0];                       // across it
  const n = BARRIER.length, seen = [];
  ctx.lineWidth = 1;
  for (let i = 0; i < n; i++) {                                    // its long faces
    const [w0, z0] = BARRIER[i], [w1, z1] = BARRIER[(i + 1) % n];
    let nw = -(z1 - z0), nz = w1 - w0;                             // outward (the section goes round clockwise)
    const l = Math.hypot(nw, nz);
    nw /= l; nz /= l;
    const nx = nw * vx, ny = nw * vy;
    if (!faces3(nx, ny, nz)) continue;
    const q = [pt(a0, w0, z0), pt(a1, w0, z0), pt(a1, w1, z1), pt(a0, w1, z1)];
    fillPoly(q, tint(CONCRETE, lightOn3(nx, ny, nz)));
    seen.push([w0, z0, w1, z1]);
  }
  for (const [cap, t, sgn] of [[cap0, a0, -1], [cap1, a1, 1]]) {   // its ends
    if (!cap || !facesCamera(sgn * ux, sgn * uy)) continue;
    const end = BARRIER.map(([w, z]) => pt(t, w, z));
    fillPoly(end, tint(CONCRETE, lightOn(sgn * ux, sgn * uy)));
    ctx.strokeStyle = EDGE;
    polyPath(end);
    ctx.stroke();
  }
  ctx.strokeStyle = EDGE;                                           // the edges between its faces
  ctx.beginPath();
  for (const [w0, z0, w1, z1] of seen) {
    edgeLine(pt(a0, w0, z0), pt(a1, w0, z0));
    edgeLine(pt(a0, w1, z1), pt(a1, w1, z1));
  }
  ctx.stroke();
  if (joint !== null) {                                             // the seam to the barrier before it
    ctx.strokeStyle = "rgba(50, 48, 42, 0.55)";
    ctx.lineWidth = px(0.025);
    ctx.beginPath();
    for (const [w0, z0, w1, z1] of seen) edgeLine(pt(joint, w0, z0), pt(joint, w1, z1));
    ctx.stroke();
  }
}

/** The tank's turret, its gun knocked askew, and smoke rising off it. */
function drawTurret(cx, cy, along, flip, aim, seed, now) {
  const tx = cx + (along ? -0.15 * flip : 0), ty = cy + (along ? 0 : -0.15 * flip);
  const a = (along ? (flip > 0 ? 0 : Math.PI) : (flip > 0 ? Math.PI / 2 : -Math.PI / 2)) + aim;
  const gun = [tx + Math.cos(a) * 1.5, ty + Math.sin(a) * 1.5, 1.22];
  const behind = depth(gun[0], gun[1]) < depth(tx, ty);
  if (behind) drawLine3([tx, ty, 1.22], gun, 0.13, "#3a3f35");
  drawCylinder(tx, ty, 0.48, 1.0, 1.42, "#59604f", "#626a58");
  if (!behind) drawLine3([tx, ty, 1.22], gun, 0.13, "#3a3f35");
  for (let i = 0; i < 3; i++) {
    const k = (now / 2600 + i / 3 + (seed % 97) / 97) % 1;
    const [sx, sy] = proj(tx + 0.15 + k * 0.4, ty - 0.1, 1.5 + k * 2.4);
    ctx.fillStyle = `rgba(70, 72, 66, ${0.32 * (1 - k)})`;
    circle(sx, sy, (0.14 + k * 0.4) * viewScale());
  }
}

// ---- the ground ---------------------------------------------------------------------------------------------------
/** The battlefield's slab: its sides of earth, then (on the ground plane) the squares, the marks and the zones. */
function drawGroundAll(f, now) {
  const off = (x, y) => f.empty.some((v) => x >= v.x0 && x <= v.x1 && y >= v.y0 && y <= v.y1);
  if (f.empty.length) {                                          // a cross: its two arms (the corners are not ground)
    const x0 = f.empty[0].x1 + 1, y0 = f.empty[0].y1 + 1, x1 = f.empty[3].x0, y1 = f.empty[3].y0;
    drawBox({ x0: 0, y0, x1: f.w, y1, z0: -0.7, z1: 0, side: "#5a4a32", top: GROUND[0] });
    drawBox({ x0, y0: 0, x1, y1: f.h, z0: -0.7, z1: 0, side: "#5a4a32", top: GROUND[0] });
    drawBox({ x0: 0, y0, x1: f.w, y1, z0: -0.01, z1: 0, side: GROUND[0], top: GROUND[0] });   // (over the other arm's edge)
  } else {
    drawBox({ x0: 0, y0: 0, x1: f.w, y1: f.h, z0: -0.7, z1: 0, side: "#5a4a32", top: GROUND[0] });
  }
  onPlane(0);
  ctx.fillStyle = GROUND[1];
  for (let y = 0; y < f.h; y++) for (let x = (y + 1) & 1; x < f.w; x += 2) if (!off(x, y)) ctx.fillRect(x, y, 1, 1);
  ctx.lineCap = "round";
  for (const m of f.marks) {                                     // craters, dirt, scorch marks, grass
    const r = m.size * 0.5;
    if (m.kind === "crater") {
      ctx.fillStyle = "rgba(46, 42, 28, 0.5)";
      circle(m.x, m.y, r * 0.7);
      ctx.strokeStyle = "rgba(146, 128, 90, 0.4)";
      ctx.lineWidth = 0.07;
      ctx.beginPath();
      ctx.arc(m.x, m.y, r * 0.8, 0, Math.PI * 2);
      ctx.stroke();
    } else if (m.kind === "dirt" || m.kind === "scorch") {
      ctx.fillStyle = m.kind === "dirt" ? "rgba(124, 108, 72, 0.22)" : "rgba(30, 28, 20, 0.25)";
      ctx.beginPath();
      ctx.ellipse(m.x, m.y, r * 1.3, r * 0.7, m.turn, 0, Math.PI * 2);
      ctx.fill();
    } else {
      ctx.fillStyle = "rgba(128, 148, 86, 0.45)";
      ctx.beginPath();
      ctx.ellipse(m.x, m.y, 0.1, 0.06, 0, 0, Math.PI * 2);
      ctx.fill();
    }
  }
  f.lzs.forEach((z, i) => {                                       // each squad's landing zone, in its colour
    const c = TEAMS[f.teams[i]].ring;
    ctx.fillStyle = `rgba(${c}, 0.12)`;
    ctx.fillRect(z.x0, z.y0, z.x1 - z.x0 + 1, z.y1 - z.y0 + 1);
    cornerMarks(z, `rgba(${c}, 0.6)`);
  });
  drawShadows(f);
  for (const m of G.squad) drawRing(m);
  onScreen();
}

/** Brackets at the corners of a zone. */
function cornerMarks(z, color) {
  const x0 = z.x0 + 0.08, y0 = z.y0 + 0.08, x1 = z.x1 + 0.92, y1 = z.y1 + 0.92, k = 0.45;
  ctx.strokeStyle = color;
  ctx.lineWidth = 0.08;
  ctx.lineCap = "round";
  ctx.beginPath();
  for (const [x, y, dx, dy] of [[x0, y0, 1, 1], [x1, y0, -1, 1], [x0, y1, 1, -1], [x1, y1, -1, -1]]) {
    ctx.moveTo(x + dx * k, y);
    ctx.lineTo(x, y);
    ctx.lineTo(x, y + dy * k);
  }
  ctx.stroke();
}

/** Every shadow on the ground at once (one path: where two overlap it is no darker). */
function drawShadows(f) {
  ctx.beginPath();
  for (const s of f.shadows) {
    const ox = SHADOW_X * s.h, oy = SHADOW_Y * s.h;
    if (s.box) {
      const { x0, y0, x1, y1 } = s.box;
      ctx.moveTo(x0, y0);
      ctx.lineTo(x1, y0);
      ctx.lineTo(x1 + ox, y0 + oy);
      ctx.lineTo(x1 + ox, y1 + oy);
      ctx.lineTo(x0 + ox, y1 + oy);
      ctx.lineTo(x0, y1);
      ctx.closePath();
    } else {
      const [x, y, r] = s.round;
      ctx.moveTo(x + ox * 0.8 + r, y + oy * 0.8);
      ctx.arc(x + ox * 0.8, y + oy * 0.8, r, 0, Math.PI * 2);
    }
  }
  for (const m of G.squad) {
    const x = m.rx + 0.5 + (m.down ? -0.1 : 0.18), y = m.ry + 0.5 + (m.down ? 0 : 0.24);
    ctx.moveTo(x + 0.26, y);
    ctx.ellipse(x, y, 0.26, 0.2, 0.6, 0, Math.PI * 2);
  }
  ctx.fillStyle = SHADOW;
  ctx.fill("nonzero");
}

/** The ring round a soldier's feet, in its squad's colour (a second, fainter one round your soldier spoken to last). */
function drawRing(m) {
  if (m.down) return;
  const c = TEAMS[m.team].ring, x = m.rx + 0.5, y = m.ry + 0.5;
  ctx.strokeStyle = `rgba(${c}, 0.95)`;
  ctx.lineWidth = 0.07;
  ctx.beginPath();
  ctx.arc(x, y, 0.42, 0, Math.PI * 2);
  ctx.stroke();
  if (m === G.focus[MY]) {
    ctx.strokeStyle = `rgba(${c}, 0.45)`;
    ctx.lineWidth = 0.045;
    ctx.beginPath();
    ctx.arc(x, y, 0.52, 0, Math.PI * 2);
    ctx.stroke();
  }
}

// ---- the soldiers -------------------------------------------------------------------------------------------------
const SKIN = "#c99a72", BOOT = "#2a2722", RIFLE = "#1c1e21";

/** A soldier: a person in its squad's colours (Orange in desert tan, Blue in grey-blue), helmet on, rifle in hand, a
 *  radio on its back. It faces the way it goes, and turns to the way it fires, rifle up at its shoulder; walking, its
 *  legs swing. The light on the tip of the radio's aerial is the game's ears, on your own soldiers: green listening,
 *  blue hearing you, yellow working out what you said, purple asleep, grey with the microphone off. A soldier that is
 *  down lies on its back, faded. Its parts are drawn back to front, so it looks right from any side. */
function drawSoldier(m, now, alpha = 1) {
  const P = TEAMS[m.team];
  let X = m.rx + 0.5, Y = m.ry + 0.5;
  if (m.shake > 0) {                                             // bumped into cover: a wobble towards it
    const k = Math.sin(now / 18) * 0.07 * (m.shake / 0.35);
    X += DIRS[m.shakeDir].dx * k;
    Y += DIRS[m.shakeDir].dy * k;
  }
  const ang = m.ang ?? Math.atan2(DIRS[m.facing].dy, DIRS[m.facing].dx);
  const fx = Math.cos(ang), fy = Math.sin(ang), rx = -fy, ry = fx;
  // a point of the soldier: a meters ahead, b to its right, z up. Down, it lies on its back, feet the way it faced:
  // its height runs along the ground, and what was ahead of it is up
  const at = m.down
    ? (a, b, z) => [X + fx * (0.75 - z * 0.92) + rx * b, Y + fy * (0.75 - z * 0.92) + ry * b, 0.08 + Math.max(0, a) * 0.5]
    : (a, b, z) => [X + fx * a + rx * b, Y + fy * a + ry * b, z];
  const parts = [];
  const part = (p, bias, draw) => parts.push({ d: depth(p[0], p[1]) + bias, draw });
  const seg = (a, b, w, color, bias = 0) =>
    part([(a[0] + b[0]) / 2, (a[1] + b[1]) / 2], bias, () => drawLine3(a, b, w, color));
  const mid = (a, b) => [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2];
  const along = (a, b, t) => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
  const cloth = P.body, dark = tint(P.body, 0.72), legs = tint(P.body, 0.82);

  // legs, swinging as it walks
  const sw = m.down ? 0 : Math.sin((m.stride || 0) * Math.PI / 0.75) * 0.3 * (m.walk || 0);
  for (const [side, k] of [[-0.1, 1], [0.1, -1]]) {
    const hip = at(0, side, 0.92), knee = at(k * sw * 0.55 + 0.04, side, 0.5), foot = at(k * sw, side, 0.07);
    seg(hip, knee, 0.15, legs);
    seg(knee, foot, 0.13, legs);
    seg(foot, at(k * sw + 0.13, side, 0.05), 0.12, BOOT, 0.01);
  }
  // body: a box, so it has a front, back and sides
  const box = (a0, a1, b0, b1) => [at(a0, b0, 0), at(a1, b0, 0), at(a1, b1, 0), at(a0, b1, 0)].map((p) => [p[0], p[1]]);
  if (m.down) {
    const torso = [at(0, -0.19, 0.9), at(0, 0.19, 0.9), at(0, 0.19, 1.45), at(0, -0.19, 1.45)];
    part(mid(torso[0], torso[2]), 0, () => fillPoly(torso.map((p) => proj(p[0], p[1], 0.16)), cloth));
  } else {
    const foot = box(-0.11, 0.11, -0.19, 0.19);
    part([X, Y], 0, () => drawPrism(foot, 0.88, 1.42, cloth, tint(cloth, 1.08), (q) => {
      quadPart(q, 0, 0, 1, 0.12, dark);                              // belt
    }));
    const pack = box(-0.25, -0.11, -0.14, 0.14);                   // the radio on its back
    part(at(-0.18, 0, 0), 0, () => drawPrism(pack, 0.98, 1.38, P.pack, tint(P.pack, 1.15)));
  }

  // arms and rifle: up at the shoulder when it fires (and a moment after), else held low across the body
  const aiming = !m.down && m.aimUntil && now < m.aimUntil;
  const stock = m.down ? at(0, 0.36, 0.75) : aiming ? at(0.0, 0.14, 1.4) : at(0.04, 0.17, 1.2);
  const muzzle = m.down ? at(0, 0.44, 1.65) : aiming ? at(0.98, 0.06, 1.42) : at(0.72, 0.02, 1.0);
  if (!m.down) {
    const grip = along(stock, muzzle, 0.26), fore = along(stock, muzzle, 0.55);
    for (const [side, hand] of [[0.2, grip], [-0.2, fore]]) {
      const shoulder = at(0, side, 1.37), m1 = mid(shoulder, hand);
      const elbow = [m1[0] + rx * side * 0.3, m1[1] + ry * side * 0.3, m1[2] - 0.12];
      seg(shoulder, elbow, 0.1, cloth, 0.005);
      seg(elbow, hand, 0.09, cloth, 0.006);
      part(hand, 0.02, () => drawBall(hand[0], hand[1], hand[2], 0.045, SKIN));
    }
  }
  seg(stock, muzzle, 0.065, RIFLE, 0.01);
  if (!m.down) {                                                     // the magazine
    const mag = along(stock, muzzle, 0.42);
    seg(along(stock, muzzle, 0.38), [mag[0], mag[1], mag[2] - 0.13], 0.05, RIFLE, 0.008);
  }
  if (m.flash && now < m.flash.until) {                             // muzzle flash
    const tip = along(stock, muzzle, 1.12);
    part(tip, 5, () => {
      const [x, y] = proj(tip[0], tip[1], tip[2]), s = viewScale();
      ctx.fillStyle = "rgba(255, 214, 120, 0.6)";
      circle(x, y, Math.max(3, 0.18 * s));
      ctx.fillStyle = "#fff0b3";
      circle(x, y, Math.max(1.5, 0.09 * s));
    });
  }

  // head and helmet, with a band in the squad's colour
  const head = at(0.02, 0, 1.6), helmet = at(0, 0, 1.67);
  part(head, m.down ? 0 : 0.05, () => {
    drawBall(head[0], head[1], head[2], 0.11, SKIN);
    drawBall(helmet[0], helmet[1], helmet[2], 0.14, P.helmet);
    const [hx, hy] = proj(helmet[0], helmet[1], helmet[2] - 0.03), s = viewScale();
    ctx.strokeStyle = P.hot;
    ctx.lineWidth = px(0.035);
    ctx.beginPath();
    ctx.ellipse(hx, hy, 0.14 * s, 0.14 * s * SP, 0, 0, Math.PI);
    ctx.stroke();
  });

  // the radio's aerial, with the light on its tip
  if (!m.down) {
    const base = at(-0.2, -0.1, 1.36), tip = at(-0.27, -0.14, 1.98);
    seg(base, tip, 0.02, "#2a2a24", -0.002);
    const mine = m.team === MY;
    const color = mine ? { off: "#8a8fa8", listening: "#78e3a6", hearing: "#7cc4ff", thinking: "#ffd166",
                           asleep: "#a98bf0", ptt: "#5b6070" }[mic.state] || "#8a8fa8" : "#5b6070";
    part(tip, 0.03, () => {
      const [x, y] = proj(tip[0], tip[1], tip[2]), pulse = mine && mic.state === "hearing" ? 0.03 * Math.sin(now / 70) : 0;
      const s = viewScale();
      ctx.fillStyle = "rgba(0, 0, 0, 0.45)";
      circle(x, y, Math.max(2.5, (0.085 + pulse) * s));
      ctx.fillStyle = color;
      circle(x, y, Math.max(1.8, (0.065 + pulse) * s));
    });
  }

  ctx.globalAlpha = (m.down ? 0.55 : 1) * alpha;
  parts.sort((a, b) => a.d - b.d);
  for (const p of parts) p.draw();
  ctx.globalAlpha = 1;
}

// ---- shots, sparks, names, bubbles, the compass --------------------------------------------------------------------
function drawBolts() {
  for (const b of G.bolts) {
    const D = DIRS[b.dir], team = b.by ? b.by.team : b.team;      // tracers in the shooter's squad's colour
    const hx = b.sx + 0.5 + D.dx * b.d, hy = b.sy + 0.5 + D.dy * b.d, tail = Math.min(b.d, 0.9);
    const head = [hx, hy, 1.38], back = [hx - D.dx * tail, hy - D.dy * tail, 1.38];
    drawLine3(back, head, 0.22, `rgba(${TEAMS[team].tracer}, 0.45)`);
    drawLine3(back, head, 0.07, "#fff6d8");
  }
}

function drawParticles() {
  const s = viewScale();
  for (const p of G.particles) {
    const [x, y] = proj(p.x, p.y, p.z);
    ctx.globalAlpha = Math.max(0, p.life / p.max);
    ctx.fillStyle = p.color;
    circle(x, y, Math.max(1.2, 0.06 * s));
  }
  ctx.globalAlpha = 1;
}

/** Each soldier's name, in its squad's colours: under its feet zoomed in, its first letter in a badge by its head
 *  zoomed out. Bright for your soldier spoken to last, and for a moment for any you just named. */
function drawTags(now) {
  const s = viewScale(), full = s >= 40;
  ctx.font = `700 ${full ? 12 : 10}px "Segoe UI", system-ui, sans-serif`;
  ctx.textBaseline = "middle";
  ctx.textAlign = "center";
  for (const m of G.squad) {
    const P = TEAMS[m.team], hot = m.team === MY && !m.down && (m === G.focus[MY] || now - m.calledAt < 1500);
    ctx.globalAlpha = m.down ? 0.6 : 1;
    ctx.fillStyle = hot ? P.hot : P.tag;
    if (full) {
      const text = m.down ? `${m.label} ✕` : m.label, w = ctx.measureText(text).width + 12, h = 17;
      const [x, y0] = proj(m.rx + 0.5, m.ry + 0.5, 0), y = y0 + 0.45 * s * SP + 2;
      roundRect(ctx, x - w / 2, y, w, h, 8);
      ctx.fill();
      ctx.fillStyle = hot ? "#10131f" : P.tagText;
      ctx.fillText(text, x, y + h / 2 + 0.5);
    } else {
      const [hx, hy] = proj(m.rx + 0.5, m.ry + 0.5, m.down ? 0.3 : 1.9), x = hx - 9, y = hy - 4, r = 6.5;
      ctx.beginPath();
      ctx.arc(x, y, r, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = hot ? "#10131f" : P.tagText;
      ctx.fillText(m.label[0], x, y + 0.5);
    }
  }
  ctx.globalAlpha = 1;
  ctx.textAlign = "start";
}

function drawBubble(b, now) {
  if (!b.bubble) return;
  const s = viewScale();
  const fs = Math.max(13, Math.min(18, s * 0.4));
  ctx.font = `600 ${fs}px "Segoe UI", system-ui, sans-serif`;
  const text = b.bubble.text;
  const tw = ctx.measureText(text).width;
  const w = tw + 20, h = fs + 14;
  const [ax, ay] = proj(b.rx + 0.5, b.ry + 0.5, 2.05);
  let x = ax - w / 2, y = ay - h - 8;
  x = Math.max(6, Math.min(view.w - w - 6, x));
  y = Math.max(6, Math.min(view.h - h - 6, y));            // zoomed in, the soldier may be out of view: kept on screen
  const fade = Math.min(1, (b.bubble.until - now) / 250);
  ctx.globalAlpha = fade;
  ctx.fillStyle = "#eef0ff";
  roundRect(ctx, x, y, w, h, 10);
  ctx.fill();
  ctx.fillStyle = "#171a2e";
  ctx.textBaseline = "middle";
  ctx.fillText(text, x + 10, y + h / 2 + 1);
  ctx.globalAlpha = 1;
}

/** Bottom left: which way on the battlefield each word of an order sends a soldier, the camera as it is. */
function drawCompass() {
  const cx = 62, cy = view.h - 62, R = 46;
  ctx.fillStyle = "rgba(14, 16, 34, 0.72)";
  circle(cx, cy, R);
  ctx.strokeStyle = "rgba(154, 160, 200, 0.35)";
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.arc(cx, cy, R, 0, Math.PI * 2);
  ctx.stroke();
  ctx.font = '600 11px "Segoe UI", system-ui, sans-serif';
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  for (const word of WAYS) {
    const d = DIRS[gridWay(word)];
    let vx = d.dx * C - d.dy * N, vy = (d.dx * N + d.dy * C) * SP;
    const l = Math.hypot(vx, vy) || 1;
    vx /= l; vy /= l;
    const up = word === "up";
    ctx.strokeStyle = up ? "#ff8a5c" : "#c9cdea";
    ctx.fillStyle = ctx.strokeStyle;
    ctx.lineWidth = 2;
    ctx.lineCap = "round";
    const ex = cx + vx * 22, ey = cy + vy * 22;
    ctx.beginPath();
    ctx.moveTo(cx + vx * 5, cy + vy * 5);
    ctx.lineTo(ex, ey);
    ctx.moveTo(ex, ey);
    ctx.lineTo(ex - vx * 6 - vy * 4, ey - vy * 6 + vx * 4);
    ctx.moveTo(ex, ey);
    ctx.lineTo(ex - vx * 6 + vy * 4, ey - vy * 6 - vx * 4);
    ctx.stroke();
    ctx.fillText(word, cx + vx * 34, cy + vy * 34);
  }
  ctx.textAlign = "start";
}

// ---- a frame ------------------------------------------------------------------------------------------------------
function draw(now) {
  const f = G.field;
  onScreen();
  ctx.clearRect(0, 0, view.w, view.h);
  if (!f) return;
  if (!f.items) buildScene(f);
  drawGroundAll(f, now);
  // everything standing up, the farthest first
  const list = [];
  for (const it of f.items) list.push({ d: it.depthOf ? it.depthOf() : depth(it.x + 0.5, it.y + 0.5), draw: it.draw });
  for (const m of G.squad) list.push({ d: depth(m.rx + 0.5, m.ry + 0.5) + 0.001, draw: (t) => drawSoldier(m, t) });
  list.sort((a, b) => a.d - b.d);
  for (const it of list) it.draw(now);
  // every soldier standing, faintly, over whatever stands in front of it: one behind a building or a tree is not lost
  // from view (every soldier is in sight in this battle; the camera only hides it). Where it is seen, it is drawn over
  // itself and looks the same.
  for (const m of G.squad) if (!m.down) drawSoldier(m, now, 0.3);
  drawBolts();
  drawParticles();
  drawTags(now);
  for (const m of G.squad) drawBubble(m, now);
  drawCompass();
}
