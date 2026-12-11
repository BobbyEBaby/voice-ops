"use strict";
// Voice Ops, the page: two players, each commanding a squad of four by voice, shoot it out. Each player runs Voice Ops
// on their own PC: this page streams the microphone to it (voicemaze.py), which hears and writes down what was said on
// this PC's graphics card and sends it back as orders (commands.py says what they are). The page sends the orders to
// the match server, which runs the battle for both players (relay/battle.py): online, or in this PC's own Voice Ops for
// practice and for a second player on the same network. The match server sends the battle back many times a second;
// the page draws it and makes the sounds. Only orders leave this PC, never sound or words.

// ---- directions -------------------------------------------------------------------------------------------------
const DIRS = {
  up:    { dx: 0,  dy: -1, bit: 1, opp: "down",  arrow: "↑" },
  right: { dx: 1,  dy: 0,  bit: 2, opp: "left",  arrow: "→" },
  down:  { dx: 0,  dy: 1,  bit: 4, opp: "up",    arrow: "↓" },
  left:  { dx: -1, dy: 0,  bit: 8, opp: "right", arrow: "←" },
};
const DIR_NAMES = ["up", "right", "down", "left"];
const NEXT_ROUND_AFTER = 5;                   // seconds of the "round over" banner
const SHOT_SPEED = 16;                        // squares a second (a shot flies on between the match server's updates)
// A squad: each soldier's name, where it starts in its landing zone (from the zone's middle square) and how high its
// voice is (the same lines, played a little faster or slower). Both squads have the same four names.
const SQUAD = [
  { name: "alpha", label: "Alpha", at: [0, -1], pitch: 1.0 },
  { name: "bravo", label: "Bravo", at: [1, -1], pitch: 0.94 },
  { name: "charlie", label: "Charlie", at: [0, 0], pitch: 1.06 },
  { name: "delta", label: "Delta", at: [1, 0], pitch: 0.9 },
];
// The squads: the host's (Orange, landing on the left), and the players' who join, in the order they come: Blue (on
// the right) and, on the cross-shaped battlefield for three or four, Green (at the top) and Purple (at the bottom)
const TEAMS = [
  { label: "Orange", ring: "255, 138, 92", hot: "#ff8a5c", tag: "rgba(70, 34, 18, 0.88)", tagText: "#ffd9c8",
    pack: "#6a5836", body: "#c8a66a", edge: "#86693c", helmet: "#a88b55", tracer: "255, 214, 120" },
  { label: "Blue", ring: "92, 170, 255", hot: "#5caaff", tag: "rgba(18, 36, 70, 0.88)", tagText: "#d3e6ff",
    pack: "#2b303c", body: "#5f6d88", edge: "#2c3343", helmet: "#43506a", tracer: "150, 205, 255" },
  { label: "Green", ring: "110, 214, 132", hot: "#6ed684", tag: "rgba(20, 56, 30, 0.88)", tagText: "#d3f5d9",
    pack: "#33422b", body: "#7d9a62", edge: "#44582f", helmet: "#5f7a48", tracer: "170, 240, 170" },
  { label: "Purple", ring: "190, 140, 255", hot: "#be8cff", tag: "rgba(46, 26, 70, 0.88)", tagText: "#ead9ff",
    pack: "#3a2f4a", body: "#8a72a8", edge: "#4a3a62", helmet: "#6a5488", tracer: "215, 180, 255" },
];
// Whose page this is. The player who starts a match commands Orange (team 0); those who join it get Blue, Green and
// Purple (teams 1 to 3; the match server says which): online by its code (?join=KQFT), or on one network from the
// https address of the host's PC (or ?as=guest, to try it on this PC: that PC's server hears both players).
const PARAMS = new URLSearchParams(location.search);
const JOIN = (PARAMS.get("join") || "").toUpperCase().replace(/[^A-Z]/g, "").slice(0, 8) || null;
const LAN_GUEST = location.protocol === "https:" || PARAMS.get("as") === "guest";
const ROLE = LAN_GUEST || JOIN ? "guest" : "host";
// How the host plays, chosen on the start card: "bots" (1 player: the computer commands Blue) or "multi" (other
// players join). A joining player's page is always "multi".
let MODE = ROLE === "guest" ? "multi" : null;
let relayOnline = "";                         // the match server online, if this copy has one (the game's server says)
let MY = ROLE === "guest" ? 1 : 0;            // this player's squad (a joining player's: as the match server says)
const RELAY_VERSION = 5;                      // what the match server expects (relay/relay.py)
const LOCAL_CODE = "BASE";                    // the match on this PC's own match server (one network, practice)

// ---- page elements ----------------------------------------------------------------------------------------------
const $ = (id) => document.getElementById(id);
const canvas = $("field");
const ctx = canvas.getContext("2d");
const ui = {
  round: $("round"), time: $("time"), score: $("score"), mine: $("mine"), theirs: $("theirs"), cmds: $("cmds"),
  scoreLabel: $("scoreLabel"), lobby: $("lobby"), lobbyInvite: $("lobbyInvite"), lobbyList: $("lobbyList"),
  lobbyModes: $("lobbyModes"), lobbyNote: $("lobbyNote"), readyBtn: $("readyBtn"), goBtn: $("goBtn"),
  match: $("matchInfo"), youAre: $("youAre"),
  micBtn: $("micBtn"), micState: $("micState"), meter: $("meter"), pttBtn: $("pttBtn"), pttSub: $("pttSub"),
  heardText: $("heardText"), heardChips: $("heardChips"), squad: $("squad"),
  typeForm: $("typeForm"), typeBox: $("typeBox"), banner: $("banner"),
  overlay: $("overlay"), loadState: $("loadState"), startBtn: $("startBtn"), modes: $("modes"), backBtn: $("backBtn"),
  quitBtn: $("quitBtn"), joinForm: $("joinForm"), joinCode: $("joinCode"), build: $("build"),
};

// ---- random numbers (seeded: "start over" is the same battlefield, and the other player's page makes the same one) --
function rngFrom(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// ---- the battlefield ------------------------------------------------------------------------------------------
/** A battlefield as the match server made it (battle.Field.msg): open ground, and cover (buildings, sandbags, crates,
 *  trees ...) filling whole squares, which nothing walks or shoots through. Each squad lands in its landing zone: Orange's
 *  in the middle of the left edge, Blue's in the middle of the right. */
function fieldFrom(m) {
  // teams: whose each landing zone is; empty: the corners round a cross, which are not ground ({x0, y0, x1, y1})
  const f = { seed: m.seed, w: m.w, h: m.h, cover: m.cover, marks: m.marks, lzs: m.lzs, teams: m.teams || [0, 1],
              empty: (m.void || []).map(([x0, y0, x1, y1]) => ({ x0, y0, x1, y1 })),
              starts: m.starts.map(([x, y]) => ({ x, y })), solid: new Uint8Array(m.w * m.h) };
  for (const p of f.cover) for (const [x, y] of p.cells) f.solid[y * f.w + x] = 1;
  return f;
}

// ---- game state -------------------------------------------------------------------------------------------------
// The match server runs the battle; this page fills G in from what it sends many times a second (applyState), draws it,
// and sends its player's orders.
const G = {
  seed: 0,
  field: null,            // the battlefield (fieldFrom)
  squad: [],              // every squad's soldiers: team 0 Orange, 1 Blue, 2 Green, 3 Purple
  focus: [null, null, null, null],   // each squad's soldier spoken to last: the view follows it; the keys and a nameless "undo" are for it
  focusHold: 0,           // a soldier just picked by key stays picked till the match server agrees
  speed: 2,               // both squads'
  t: 0,                   // the round's clock, as sent
  finalTime: null,
  commands: 0,            // this player's commands this round
  round: 0,
  score: [0, 0, 0, 0],    // rounds won, by team
  over: false,            // the round is over: one side is left
  winner: -1,             // a team that won it (-1: a draw); winners: all of them (2 v 2: both squads of the side)
  winners: [],
  // the match, as its server says: lobby (true: the players are still gathering; null: not heard yet), who is in it
  // (present) and ready, the game the host picked (mode: "ffa" or "2v2"), the teams in the battle (active), and
  // which side each team is on (side: the same number, the same side)
  lobby: null, present: [], ready: [], mode: "ffa", active: [0, 1], side: [0, 1, 2, 3], lobbyKey: "",
  next: 0,                // seconds to the next round, as sent
  particles: [],
  botTalkUntil: 0,        // when a soldier's line ends: what's heard till just after may be that line
  asleep: [false, false, false, false],   // each player's "stop listening": their spoken commands are ignored until "wake up"
  bolts: [],              // shots in flight
  bannerUntil: 0,         // a short message in the middle ("Bravo is down!"); 0 while the banner stays
  join: null,             // on one network: the address the other player opens
  relay: null,            // the match server's address: online, or this PC's own
  online: false,          // the match server is online (else this PC's own: practice, one network)
  room: null,             // the match's code
  net: "off",             // the line to the match server: connecting, in, lost, hostgone, nomatch, full, started, version, error
  netWhy: "",
  wasIn: false,           // the other player's page: it has been in the match
  level: 1,               // 1 player: the computer's level
};

/** A squad's soldiers still in the fight. */
function standing(team) { return G.squad.filter((m) => m.team === team && !m.down); }
/** The soldier a squad's keys are for: the one spoken to last, or if it's down, the next still standing. */
function keySoldier(team = MY) {
  const f = G.focus[team];
  if (f && !f.down) return f;
  return standing(team)[0] || null;
}
function soldierOf(team, name) { return G.squad.find((m) => m.team === team && m.name === name) || null; }

/** Zoomed in, a new round opens on this player's squad. */
function lookHome() {
  if (!G.field) return;
  const st = G.field.starts[Math.max(0, G.field.teams.indexOf(MY))];
  lookAt(st.x + 1, st.y + 0.5);
}

function elapsed() { return G.t; }

// ---- banners -----------------------------------------------------------------------------------------------------
/** A message in the middle of the field for a moment (the round-over message stays). */
function flashBanner(html, cls = "") {
  if (G.over) return;
  ui.banner.className = cls;
  ui.banner.innerHTML = html;
  ui.banner.hidden = false;
  G.bannerUntil = performance.now() + 2400;
}

/** The round-over banner, as this player sees it. */
function showRoundOver() {
  const draw = G.winner < 0, won = G.winners.includes(MY);
  const names = (teams) => teams.map((t) => TEAMS[t].label).join(" and ");
  const lost = G.active.filter((t) => !G.winners.includes(t));
  const what = draw ? (G.active.length > 2 ? "Every squad is down" : "Both squads are down")
    : G.active.length === 2 ? `${TEAMS[G.winner].label} took out the whole ${TEAMS[lost[0]].label} squad`
    : G.winners.length > 1 ? `${names(G.winners)} took out ${names(lost)}`
    : `${TEAMS[G.winner].label} is the last squad standing`;
  ui.banner.className = draw || won ? "" : "bad";
  ui.banner.innerHTML =
    `<h2>${draw ? "Draw!" : won ? "Round won!" : "Round lost"}</h2>` +
    `<p class="big">${scoreHtml()}</p>` +
    `<p>${what} in ${(G.finalTime || 0).toFixed(1)} s</p>` +
    (MODE === "bots" && !draw ? `<p>${won ? `Next: level ${G.level}` : `Level ${G.level} again`}</p>` : "") +
    `<p id="countdown">Next round in ${NEXT_ROUND_AFTER}…</p>`;
  ui.banner.hidden = false;
}

/** The sides in the battle, each a list of its teams: one squad each, or in 2 v 2 two. */
function sides() {
  const out = [];
  for (const t of G.active) {
    const s = out.find((x) => G.side[x[0]] === G.side[t]);
    if (s) s.push(t); else out.push([t]);
  }
  return out;
}
/** The squads against this player's. */
function enemies() { return G.active.filter((t) => G.side[t] !== G.side[MY]); }
function teamName(t) { return `<span class="t${t}">${TEAMS[t].label}</span>`; }
function esc(t) { return String(t).replace(/&/g, "&amp;").replace(/</g, "&lt;"); }

function scoreHtml() {
  return sides().map((s) => `${s.map(teamName).join(" + ")} ${G.score[s[0]]}`).join(" – ");
}

// ---- the battle, as the match server sends it ----------------------------------------------------------------------
/** A new battlefield, from the match server (before the first state on it). */
function applyField(m) {
  G.field = fieldFrom(m);
  G.seed = m.seed;
  G.squad = [];
  G.bolts = [];
  layout();
  lookHome();
}

/** The battle as the match server sent it: both squads, this player's own squad's orders, the shots in flight, and the
 *  sounds, sparks, lines and notes for this player. */
function applyState(st) {
  const now = performance.now();
  if (!G.field || st.seed !== G.seed) return;        // its battlefield comes first
  if (st.round !== G.round) {
    G.round = st.round;
    G.commands = 0;
  }
  for (const [team, name, x, y, facing, moving, down, bubble, flash, shake, called, acts] of st.sq) {
    let m = soldierOf(team, name);
    if (!m) {
      const spec = SQUAD.find((q) => q.name === name);
      if (!spec) continue;
      m = { team, name, label: spec.label, pitch: spec.pitch, x, y, rx: x, ry: y, facing, moving: false,
            down: false, bubble: null, flash: null, shake: 0, shakeDir: "right", calledAt: 0, acts: null };   // acts: its orders
      G.squad.push(m);
    }
    if (Math.abs(m.rx - x) + Math.abs(m.ry - y) > 2) { m.rx = x; m.ry = y; }   // a new round: no sliding there
    m.tx = x;
    m.ty = y;
    m.x = Math.round(x);
    m.y = Math.round(y);
    m.facing = facing;
    m.moving = !!moving;
    m.down = !!down;
    const keep = m.bubble && bubble && m.bubble.text === bubble[0] ? m.bubble.until : 0;   // lengthened by its line
    m.bubble = bubble ? { text: bubble[0], until: Math.max(now + bubble[1], keep) } : null;
    m.flash = flash ? { dir: flash, until: now + 110 } : null;
    if (flash) {                                     // the rifle stays up at its shoulder a moment after a shot
      m.aimDir = flash;
      m.aimUntil = now + 700;
    }
    m.shake = shake ? shake[0] : 0;
    if (shake) m.shakeDir = shake[1];
    m.calledAt = now - called;
    m.acts = acts || null;
  }
  G.bolts = st.bolts.map(([sx, sy, dir, d, end, team]) => ({ sx, sy, dir, d, end, team }));
  const wasOver = G.over, wasAsleep = G.asleep[MY];
  G.score = st.score;
  G.over = st.over;
  G.winner = st.winner;
  G.next = st.next;
  G.t = st.t;
  G.speed = st.speed;
  G.asleep = st.asleep;
  G.winners = st.winners || (st.winner >= 0 ? [st.winner] : []);
  const lobbyKey = JSON.stringify([st.lobby, st.ready, st.mode, st.active, st.side, st.present]);
  if (lobbyKey !== G.lobbyKey) {                     // the lobby, or who is in the match, changed
    const was = G.lobby;
    G.lobbyKey = lobbyKey;
    G.lobby = !!st.lobby;
    G.ready = st.ready || [];
    G.mode = st.mode || "ffa";
    G.active = st.active || [0, 1];
    G.side = st.side || [0, 1, 2, 3];
    G.present = st.present || [];
    lobbyChanged(was);
  }
  if ((st.level || 1) !== G.level) {                 // 1 player: the computer's level, on the Battle card
    G.level = st.level || 1;
    showMatch();
  }
  const focus = st.focus.map((n, team) => (n ? soldierOf(team, n) : null));
  G.focus = focus.map((m, team) => (team === MY && now < G.focusHold ? G.focus[team] : m));
  if (G.over && !wasOver) {
    G.finalTime = st.t;
    G.bannerUntil = 0;
    showRoundOver();
  } else if (!G.over && wasOver) {
    ui.banner.hidden = true;
  }
  if (G.asleep[MY] !== wasAsleep) listeningState();
  for (const e of st.ev) onBattleEvent(e);
}

/** A sound, sparks, a line or a note from the match server (each sent only to the player it's for). */
function onBattleEvent(e) {
  switch (e.k) {
    case "sfx": if (sfx[e.n]) sfx[e.n](); break;
    case "burst": burst(e.x, e.y, e.c, e.n); break;
    case "say": {
      const m = soldierOf(MY, e.name);
      if (m) playLine(e.kind, e.i, m);
      break;
    }
    case "note": noteHeard(e.text); break;
    case "down": {                                   // one of this player's soldiers is hit
      const label = (SQUAD.find((q) => q.name === e.name) || {}).label || "";
      flashBanner(`<h2>${label} is down!</h2><p class="big">${e.left | 0} still in the fight</p>`, "bad");
      break;
    }
    case "round":
      G.commands = 0;
      G.particles = [];
      G.bannerUntil = 0;
      ui.banner.hidden = true;
      ui.banner.className = "";
      lookHome();
      break;
  }
}

// ---- the frame loop ---------------------------------------------------------------------------------------------
let lastFrame = performance.now();
function frame(now) {
  const dt = Math.max(0, Math.min(0.05, (now - lastFrame) / 1000));
  lastFrame = now;
  update(dt, now);
  draw(now);
  showHud(now);
  requestAnimationFrame(frame);
}

function update(dt, now) {
  smoothSquads(dt, now);
  updateCamera(dt);
  followBot(dt);
  for (const b of G.bolts) b.d = Math.min(b.end, b.d + SHOT_SPEED * dt);
  for (const p of G.particles) {
    p.x += p.vx * dt;
    p.y += p.vy * dt;
    p.z = Math.max(0, p.z + p.vz * dt);
    p.vz -= 7 * dt;
    if (p.z === 0) { p.vx *= 0.8; p.vy *= 0.8; p.vz = 0; }
    p.life -= dt;
  }
  G.particles = G.particles.filter((p) => p.life > 0);
  if (G.bannerUntil && now > G.bannerUntil) {
    G.bannerUntil = 0;
    if (!G.over) ui.banner.hidden = true;
  }
  if (G.over) {
    const cd = document.getElementById("countdown");
    if (cd) cd.textContent = `Next round in ${G.next}… (say “new map” to go now)`;
  }
}

/** Each soldier glides to where the match server last put it, turns (smoothly) to the way it goes or fires, and swings
 *  its legs as it walks. */
function smoothSquads(dt, now) {
  const k = Math.min(1, dt * 18);
  for (const m of G.squad) {
    if (m.shake > 0) m.shake = Math.max(0, m.shake - dt);
    if (m.bubble && now > m.bubble.until) m.bubble = null;
    if (m.tx !== undefined) {
      const ox = m.rx, oy = m.ry;
      m.rx += (m.tx - m.rx) * k;
      m.ry += (m.ty - m.ry) * k;
      const went = Math.hypot(m.rx - ox, m.ry - oy);
      m.stride = ((m.stride || 0) + went) % 1.5;                     // a step a leg every 0.75 m
      const walking = m.moving || went > 0.2 * dt;
      m.walk = Math.max(0, Math.min(1, (m.walk || 0) + (walking ? 6 : -6) * dt));
    }
    const way = DIRS[m.aimUntil && now < m.aimUntil ? m.aimDir : m.facing] || DIRS.right;
    const want = Math.atan2(way.dy, way.dx);
    if (m.ang === undefined || m.down) m.ang = want;
    let d = want - m.ang;
    d = Math.atan2(Math.sin(d), Math.cos(d));                          // the short way round
    m.ang += d * Math.min(1, dt * 16);
  }
}

/** Sparks off a hit, at (x, y) of the battlefield about chest high, flying out and falling. */
function burst(x, y, color, n) {
  for (let i = 0; i < n; i++) {
    const a = Math.random() * Math.PI * 2, v = 0.8 + Math.random() * 2.2;
    G.particles.push({ x, y, z: 0.9 + Math.random() * 0.5, vx: Math.cos(a) * v, vy: Math.sin(a) * v,
                       vz: 1 + Math.random() * 2.5, life: 0.5 + Math.random() * 0.6, max: 1.1, color });
  }
}

// ---- drawing: view3d.js (the camera, the battlefield in 3D, the soldiers) -------------------------------------

// ---- top bar and side panel -------------------------------------------------------------------------------------
let hudCache = "", squadCache = "";
function showHud() {
  const all = sides(), foes = enemies();
  const values = [G.round || "–", elapsed().toFixed(1), all.map((s) => G.score[s[0]]).join(" – "),
                  `${standing(MY).length}/${SQUAD.length}`,
                  `${foes.reduce((n, t) => n + standing(t).length, 0)}/${foes.length * SQUAD.length}`, G.commands];
  const key = values.join("|") + all.join("/");
  if (key !== hudCache) {
    hudCache = key;
    [ui.round.textContent, ui.time.textContent, ui.score.textContent, ui.mine.textContent, ui.theirs.textContent,
     ui.cmds.textContent] = values;
    ui.scoreLabel.innerHTML = all.map((s) => s.map(teamName).join("+")).join(" – ");
  }
  showSquad();
}

/** The line to the match server, in words. */
function netText() {
  const code = ROLE === "host" ? G.room : JOIN;
  if (!G.online) {
    return { connecting: "Connecting…", lost: "Can't reach this PC's match server. Trying again…",
             nomatch: "Waiting for the host's game window…", hostgone: "Waiting for the host's game window…",
             full: "The host's match already has four players. Trying again…",
             started: "The host's game has already started: you can join when it's back in its lobby. Trying again…" }[G.net] || "";
  }
  switch (G.net) {
    case "connecting": return ROLE === "host" ? "Connecting to the match server…" : `Finding match ${code}…`;
    case "in": return ROLE === "host" ? `Your match code: ${code}` : `In match ${code}.`;
    case "hostgone": return `The host's game left match ${code}. Waiting for it to come back…`;
    case "nomatch": return G.wasIn ? `Match ${code} is over: the host's game didn't come back.`
                                   : `No match ${code} right now. Check the code with the player who started it (their start card shows it). Trying again…`;
    case "full": return `Match ${code} already has four players. Trying again…`;
    case "started": return `Match ${code} has already started. You can join when its host takes it back to the lobby. Trying again…`;
    case "version": return "This copy of Voice Ops doesn't match the match server's version: both players need the latest one.";
    case "error": return `The match server said: ${G.netWhy || "no"}. Trying again…`;
    case "lost": return "Can't reach the match server. Trying again…";
    default: return "";
  }
}

/** The match's click-to-join link: its page on the match server (wss://host/ws: https://host/join/KQFT). */
function joinLink() {
  return `${G.relay.replace(/^ws(s?):/, "http$1:").replace(/\/ws$/, "")}/join/${G.room}`;
}

// the Copy button by the join link (on the Battle card and in the lobby), and the host's "Back to the lobby"
document.addEventListener("click", async (e) => {
  if (e.target.id === "toLobby") {
    e.preventDefault();
    sendOrders([{ kind: "lobby" }]);
    return;
  }
  const b = e.target.closest(".copy-btn");
  if (!b) return;
  try {
    await navigator.clipboard.writeText(b.dataset.copy);
    b.textContent = "Copied!";
  } catch {
    getSelection().selectAllChildren(b.closest(".match-info").querySelector(".join-addr"));    // no clipboard: selected, for Ctrl+C
    b.textContent = "Ctrl+C";
  }
  setTimeout(() => { b.textContent = "Copy"; }, 1800);
});

/** How the host's players get into the match: its code and link online, or on one network the host's address. */
function inviteHtml() {
  if (G.online) {
    const link = joinLink();
    return `Your match code: <b class="code">${esc(G.room || "")}</b>` +
      `<span class="join-link">Send the other players this link:` +
      `<button type="button" class="copy-btn" data-copy="${esc(link)}">Copy</button></span>` +
      `<span class="addr join-addr">${esc(link)}</span>` +
      "They click it to join, with Voice Ops on their PC (the page tells them how to get it), or type the code in " +
      "on its start card. Up to four can play.";
  }
  return G.join
    ? `On another PC on your network, open <b class="addr">${esc(G.join)}</b> in Chrome or Edge. The first time, the ` +
      "browser warns about the page's certificate: choose Advanced, then Continue."
    : "The page for a second player on your network isn't running: see logs\\server.log.";
}

/** The battle card: who is playing, and how the other players join. */
function showMatch() {
  const leave = JOIN ? ' <a href="/">Leave this match</a>' : "";
  const list = (teams) => teams.map((t) => `<b class="t${t}">${TEAMS[t].label}</b>`).join(" and ");
  const code = G.online && G.room ? `Match <b class="code">${esc(G.room)}</b>. ` : "";
  if (!serverReady && !G.relay) {
    ui.match.textContent = "Connecting…";
  } else if (MODE === "bots") {                      // 1 player: no one to wait for
    ui.match.innerHTML = G.net !== "in" ? esc(netText()) || "Connecting…"
      : `You against the computer, <b>level ${G.level}</b>: it commands <b class="t1">Blue</b>, on the right. You are ` +
        '<b class="t0">Orange</b>, on the left. Each round you win, it gets quicker and smarter. ' +
        '<a href="/">Change how you play</a>';
  } else if (JOIN && !G.online) {
    ui.match.innerHTML = "This copy of Voice Ops has no match server online set (see the README)." + leave;
  } else if (G.net !== "in") {
    ui.match.innerHTML = (esc(netText()) || "Waiting for the host's game window…") + leave;
  } else if (G.lobby !== false) {                    // gathering: the start card has the lobby
    ui.match.innerHTML = (MY === 0 ? `${inviteHtml()} ` : code) +
      "In the lobby: the game starts from the start card, once everyone is ready." + leave;
  } else {
    const foes = enemies(), mates = G.active.filter((t) => t !== MY && G.side[t] === G.side[MY]);
    const gone = G.active.filter((t) => t !== MY && !G.present[t]);
    ui.match.innerHTML = `${code}You command <b class="t${MY}">${TEAMS[MY].label}</b>` +
      (mates.length ? `, with ${list(mates)},` : "") + ` against ${list(foes)}.` +
      (gone.length ? ` ${list(gone)} left: ${gone.length > 1 ? "their squads just stand" : "that squad just stands"} there.` : "") +
      (MY === 0 ? ' <a href="#" id="toLobby">Back to the lobby</a> (to let players join, or to change the game).' : "") + leave;
  }
}

/** Who an action is for, for its chip: "Alpha", "Alpha + Bravo", "Squad". */
function whoText(who) {
  if (!who || !who.length) return "";
  if (who.length === SQUAD.length) return "Squad";
  return who.map((n) => SQUAD.find((x) => x.name === n).label).join(" + ");
}

function chipText(a, withWho = true) {
  const who = withWho && a.who ? `<b>${whoText(a.who)}</b> ` : "";
  if (a.kind === "shoot") {
    const way = DIRS[a.dir] ? DIRS[a.dir].arrow : { forward: "ahead", back: "behind", same: "same way" }[a.dir];
    return `${who}<small>shoot</small> ${way}${a.shots > 1 ? ` <small>×${a.shots}</small>` : ""}`;
  }
  if (a.kind !== "move") {
    return who + ({ stop: "stop", undo: "undo", restart: "start over", new: "new map", hint: "hint", again: "again",
                    faster: "faster", slower: "slower", sleep: "stop listening", wake: "wake up" }[a.kind] || "?");
  }
  const arrow = DIRS[a.dir] ? DIRS[a.dir].arrow : { forward: "forward", back: "turn around", same: "same way" }[a.dir];
  if (a.far) return `${who}${arrow} <small>all the way</small>`;
  if (a.steps) return `${who}${arrow} <small>${a.steps} m</small>`;
  return `${who}${arrow} <small>run</small>`;
}

/** The squad card: each of your soldiers, and what it is doing and has queued (or down). Its orders' ways are on the
 *  battlefield; the arrows show them on the screen, the camera as it is. */
function showSquad() {
  const asSeen = (a) => (DIRS[a.dir] ? { ...a, dir: screenWord(a.dir) } : a);
  const html = G.squad.filter((m) => m.team === MY).map((m) => {
    const o = m.acts || { rw: 0, c: 0, a: [] };
    let what;
    if (m.down) what = '<span class="muted">down</span>';
    else if (o.rw) what = '<span class="chip now">undo</span>';
    else if (!o.a.length) what = '<span class="muted">ready</span>';
    else what = o.a.map((a, i) => `<span class="chip${i === 0 && o.c ? " now" : ""}">${chipText(asSeen(a), false)}</span>`).join("");
    return `<div class="member t${MY}${m === G.focus[MY] ? " focus" : ""}${m.down ? " down" : ""}">` +
           `<span class="who">${m.label}</span><span class="acts">${what}</span></div>`;
  }).join("") || '<span class="muted">Waiting for the battle…</span>';
  if (html !== squadCache) {
    squadCache = html;
    ui.squad.innerHTML = html;
  }
}

/** A short note under what was heard ("Bravo is down"). */
function noteHeard(text) {
  const n = document.createElement("span");
  n.className = "muted";
  n.textContent = text;
  ui.heardChips.appendChild(n);
}

/** short: a move or a shot was said without a name first, or a move without a number, and was left out. */
function showHeard(text, actions, source, short = false) {
  ui.heardText.classList.toggle("miss", !actions.length);
  ui.heardText.classList.remove("muted");
  ui.heardText.textContent = source === "key" ? text : `“${text}”`;
  ui.heardChips.innerHTML = "";
  const note = short ? '<span class="muted">Say a name, a way and how many meters, like “Alpha, right 3 meters”</span>' : "";
  if (!actions.length) {
    ui.heardChips.innerHTML = note || '<span class="muted">No command in that</span>';
    return;
  }
  for (const a of actions) {
    const c = document.createElement("span");
    c.className = "chip";
    c.innerHTML = chipText(a);
    ui.heardChips.appendChild(c);
  }
  if (note) ui.heardChips.insertAdjacentHTML("beforeend", note);
}

// ---- sound ------------------------------------------------------------------------------------------------------
let audioCtx = null, master = null;

function makeAudio() {
  if (audioCtx) return;
  audioCtx = new AudioContext();
  master = audioCtx.createGain();
  master.gain.value = 0.9;
  master.connect(audioCtx.destination);
}

function tone(freq, dur, { type = "sine", gain = 0.08, slide = null, at = 0 } = {}) {
  if (!audioCtx) return;
  const t = audioCtx.currentTime + at;
  const o = audioCtx.createOscillator(), g = audioCtx.createGain();
  o.type = type;
  o.frequency.setValueAtTime(freq, t);
  if (slide) o.frequency.exponentialRampToValueAtTime(slide, t + dur);
  g.gain.setValueAtTime(0.0001, t);
  g.gain.exponentialRampToValueAtTime(gain, t + 0.01);
  g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
  o.connect(g).connect(master);
  o.start(t);
  o.stop(t + dur + 0.02);
}

// ---- the squad's radio: each line as a field radio sends it ----
// A narrow band (about 300 Hz to 3 kHz, a little nasal), driven into soft clipping, a hiss under it; a burst of static
// as the soldier keys the radio (the buzz in) and the squelch tail as they let go (the buzz out).
const RADIO_IN = 0.12, RADIO_OUT = 0.17;        // seconds of static before a line, and of its tail after
const RADIO_LEVEL = 0.26;                       // the voice after the radio's clipping, about as loud as it was
let radioIn = null, noiseBuf = null;

/** A second of white noise, made once: the radio's static is cut from it. */
function noiseBuffer() {
  if (!noiseBuf) {
    noiseBuf = audioCtx.createBuffer(1, audioCtx.sampleRate, audioCtx.sampleRate);
    const d = noiseBuf.getChannelData(0);
    for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1;
  }
  return noiseBuf;
}

function radioBus() {
  if (radioIn) return radioIn;
  const filter = (type, freq, q, gain = 0) => {
    const f = audioCtx.createBiquadFilter();
    f.type = type;
    f.frequency.value = freq;
    f.Q.value = q;
    f.gain.value = gain;
    return f;
  };
  const curve = new Float32Array(1024);
  for (let i = 0; i < curve.length; i++) {
    const x = (i / (curve.length - 1)) * 2 - 1;
    curve[i] = Math.tanh(2.4 * x) / Math.tanh(2.4);
  }
  const drive = audioCtx.createGain(), clip = audioCtx.createWaveShaper(), out = audioCtx.createGain();
  drive.gain.value = 3;
  clip.curve = curve;
  clip.oversample = "2x";
  out.gain.value = RADIO_LEVEL;
  radioIn = audioCtx.createGain();
  radioIn.connect(filter("highpass", 330, 0.9)).connect(filter("highpass", 330, 0.7))
    .connect(filter("peaking", 1700, 1.1, 6)).connect(drive).connect(clip)
    .connect(filter("lowpass", 2900, 0.9)).connect(filter("lowpass", 3300, 0.7)).connect(out).connect(master);
  return radioIn;
}

/** Static from t0 for dur seconds, at most peak loud, through a band round freq; held at peak for hold seconds. */
function radioNoise(t0, dur, peak, { freq = 2000, q = 0.6, fadeIn = 0.004, hold = 0 } = {}) {
  const src = audioCtx.createBufferSource(), f = audioCtx.createBiquadFilter(), g = audioCtx.createGain();
  src.buffer = noiseBuffer();
  src.loop = true;
  src.playbackRate.value = 0.6 + Math.random() * 0.8;      // each burst a different grain
  f.type = "bandpass";
  f.frequency.value = freq;
  f.Q.value = q;
  g.gain.setValueAtTime(0.0001, t0);
  g.gain.exponentialRampToValueAtTime(peak, t0 + fadeIn);
  if (hold > 0) g.gain.setValueAtTime(peak, t0 + fadeIn + hold);
  g.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
  src.connect(f).connect(g).connect(master);
  src.start(t0, Math.random() * 0.5);
  src.stop(t0 + dur + 0.02);
  return src;
}

/** The radio keyed for a line that plays from start to end (audio time): the buzz in from t0, the hiss under the
 *  line, and the squelch tail after it. Returns the sounds, to stop if the line is cut off. */
function radioKey(t0, start, end) {
  return [
    radioNoise(t0, 0.012, 0.22, { freq: 3000, q: 0.3, fadeIn: 0.001 }),                  // the click of the key
    radioNoise(t0 + 0.01, start - t0 + 0.02, 0.17, { freq: 1900, q: 0.7, hold: start - t0 - 0.05 }),   // buzz in
    radioNoise(start - 0.01, end - start + 0.04, 0.014, { freq: 2600, q: 0.4, fadeIn: 0.02, hold: end - start - 0.03 }),
    radioNoise(end, RADIO_OUT, 0.15, { freq: 2300, q: 0.6, fadeIn: 0.003, hold: 0.05 }),   // the squelch tail: buzz out
  ];
}

const sfx = {
  step() { tone(500 + Math.random() * 60, 0.035, { type: "triangle", gain: 0.02 }); },
  bonk() { tone(150, 0.2, { type: "square", gain: 0.05, slide: 55 }); },
  win() { [523, 659, 784, 1047].forEach((f, i) => tone(f, 0.28, { type: "triangle", gain: 0.07, at: i * 0.11 })); },
  blip() { tone(1100, 0.05, { gain: 0.04 }); },
  huh() { tone(420, 0.1, { gain: 0.04, slide: 300 }); tone(300, 0.12, { gain: 0.04, at: 0.1, slide: 260 }); },
  hint() { tone(660, 0.1, { gain: 0.05 }); tone(990, 0.16, { gain: 0.05, at: 0.08 }); },
  stop() { tone(330, 0.08, { type: "triangle", gain: 0.05 }); },
  rewind() { tone(900, 0.25, { type: "sawtooth", gain: 0.02, slide: 300 }); },
  pew() { tone(1300, 0.09, { type: "square", gain: 0.03, slide: 420 }); },
  zap() {
    tone(700, 0.12, { type: "triangle", gain: 0.06, slide: 1500 });
    tone(200, 0.22, { type: "sawtooth", gain: 0.035, slide: 50, at: 0.04 });
  },
  hurt() { tone(320, 0.28, { type: "sawtooth", gain: 0.05, slide: 90 }); },
  caught() { [392, 330, 262, 196].forEach((f, i) => tone(f, 0.24, { type: "triangle", gain: 0.06, at: i * 0.14 })); },
};

// version: changes when the lines are remade (tools/make_voice.py), so none is played from an old copy.
// answers: the soldiers' answers to orders ("Roger, moving two meters."), waiting their turn; busy: one is being fetched
const voice = { lines: null, version: "", buffers: new Map(), lastAt: [0, 0], lastPick: {}, playing: null, said: 0,
                answers: [], busy: false, playingEnd: 0 };
const ANSWER_STALE = 4000;      // ms: an answer that waited longer than this is left unsaid

async function lineBuffer(kind, i) {
  const key = `${kind}/${i}`;
  if (!voice.buffers.has(key)) {
    voice.buffers.set(key, fetch(`/line/${kind}/${i}?v=${encodeURIComponent(voice.version)}`)
      .then((r) => (r.ok ? r.arrayBuffer() : Promise.reject(new Error(r.status))))
      .then((data) => audioCtx.decodeAudioData(data))
      .catch(() => { voice.buffers.delete(key); return null; }));
  }
  return voice.buffers.get(key);
}

/** Line i of this kind, in soldier m's voice (a little higher or lower than the others'). An answer to an order
 *  ("ack_...") waits for the line being said to end; any other line cuts in at once, and the answers still waiting
 *  are dropped (being hit matters more). */
function playLine(kind, i, m) {
  if (kind.startsWith("ack_")) {
    voice.answers.push({ kind, i, m, at: performance.now() });
    voice.answers.splice(0, voice.answers.length - 6);
    nextAnswer();
    return;
  }
  voice.answers.length = 0;
  sayLine(kind, i, m);
}

function nextAnswer() {
  // a line that should have ended a moment ago counts as ended (its "ended" may never come, with the sound paused)
  if (voice.busy || (voice.playing && performance.now() < voice.playingEnd + 300)) return;
  const a = voice.answers.shift();
  if (!a) return;
  if (performance.now() - a.at > ANSWER_STALE) { nextAnswer(); return; }
  voice.busy = true;
  sayLine(a.kind, a.i, a.m).then((started) => {
    voice.busy = false;
    if (!started) nextAnswer();
  });
}

/** Says the line now, cutting off the one being said. True once it has started. */
async function sayLine(kind, i, m) {
  const said = ++voice.said;
  if (!audioCtx || !voice.lines || !settings.voice) return false;
  const buf = await lineBuffer(kind, i);
  if (!buf || said !== voice.said) return false;    // something newer was said meanwhile
  if (voice.playing) { try { voice.playing.stop(); } catch (e) { /* already ended */ } }
  for (const s of voice.radio || []) { try { s.stop(); } catch (e) { /* already ended */ } }
  const src = audioCtx.createBufferSource();
  src.buffer = buf;
  src.playbackRate.value = m.pitch || 1;
  src.connect(radioBus());                          // over the radio: the buzz in, the line, the buzz out
  const t0 = audioCtx.currentTime + 0.05, start = t0 + RADIO_IN, length = buf.duration / (m.pitch || 1);
  voice.radio = radioKey(t0, start, start + length);
  src.onended = () => {
    if (voice.playing !== src) return;              // cut off by another line
    voice.playing = null;
    nextAnswer();
  };
  src.start(start);
  voice.playing = src;
  const end = performance.now() + (start - audioCtx.currentTime + length + RADIO_OUT) * 1000;
  if (m.bubble) m.bubble.until = Math.max(m.bubble.until, end + 400);
  G.botTalkUntil = voice.playingEnd = end;
  return true;
}

// ptt: push to talk. Off at every start: the squad listens all the time. Its button (by the microphone's) switches
// it on, and off again, till the game closes: then the squad hears the player only while they hold V.
const settings = { voice: true, ptt: false };

// ---- the microphone and the game's server -----------------------------------------------------------------------
// held: V is down (push to talk); tailUntil: heard till then after it's let go; pre: the sound from just before it
// was pressed
const mic = { state: "off", on: false, ctx: null, stream: null, level: 0, held: false, tailUntil: 0, pre: [] };
const PTT_TAIL_MS = 350;                       // push to talk: heard this long after V is let go, so a last word isn't cut
const PTT_PRE = 2;                             // ... and this many packets (a tenth of a second each) from before it's pressed
let ws = null, serverReady = false;

function setMicState(state, text) {
  mic.state = state;
  ui.micBtn.classList.toggle("hearing", state === "hearing");
  ui.micBtn.classList.toggle("thinking", state === "thinking");
  ui.micBtn.setAttribute("aria-pressed", mic.on ? "true" : "false");
  ui.micState.textContent = text || {
    off: "Mic off", listening: "Listening…", hearing: "Hearing you…", thinking: "Working it out…",
    asleep: "Asleep · say “wake up”",
  }[state] || state;
}

function listeningState() {
  if (!mic.on) return setMicState("off", mic.ctx ? "Mic off (M to turn on)" : "Mic off");
  if (!serverReady) return setMicState("off", "Mic on · the game's ears are still loading");
  if (settings.ptt && !mic.held && !G.asleep[MY]) return setMicState("ptt", "Hold V to talk");
  setMicState(G.asleep[MY] ? "asleep" : "listening");
}

function connect() {
  if (location.protocol === "file:") {
    setLoad("Open the game with start-voicemaze.bat to talk to the squad. Keys 1-4 and the arrows work here.", true);
    return;
  }
  ws = new WebSocket((location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/ws" + (LAN_GUEST && location.protocol !== "https:" ? "?as=guest" : ""));
  ws.binaryType = "arraybuffer";
  ws.onmessage = (ev) => { if (typeof ev.data === "string") onEvent(JSON.parse(ev.data)); };
  ws.onclose = () => {
    if (quitting) return;                            // stopped on purpose: no "can't reach", no trying again
    serverReady = false;
    listeningState();
    setLoad("Can't reach the game's server. Trying again… (arrow keys still work)", true);
    setTimeout(connect, 2000);
  };
}

function setLoad(text, bad = false) {
  ui.loadState.textContent = text;
  ui.loadState.classList.toggle("bad", bad);
}

function onEvent(m) {
  switch (m.type) {
    case "status":
      setLoad(m.status.startsWith("could not") ? `The game ${m.status}. See logs\\server.log.`
                                               : `Getting ready: ${m.status}…`, m.status.startsWith("could not"));
      break;
    case "ready":
      serverReady = true;
      if (m.voice !== voice.version) voice.buffers.clear();
      voice.lines = m.lines;
      voice.version = m.voice || "";
      G.join = m.join || null;
      relayOnline = m.relay || "";
      ui.build.hidden = !m.build;                    // this copy's version, by the game's name
      ui.build.textContent = m.build ? `version ${m.build}` : "";
      setLoad(ROLE !== "host" ? "Ready. Press Join, then talk to your squad."
        : MODE ? "Ready. Press Start, then talk to your squad." : "Ready. Choose how to play.");
      listeningState();
      showCard();
      if (JOIN && !relayOnline) {
        setLoad("This copy of Voice Ops has no match server online set, so it can't join a match by code. See the README.", true);
      } else {
        pickRelay();
      }
      showMatch();
      break;
    case "full":
      setLoad("Someone else is already playing against the host. This page tries again every few seconds.", true);
      break;
    case "join":                                     // a click-to-join link on this PC (launch.ps1): to that match
      if (/^[A-Z]{4}$/.test(m.code) && m.code !== JOIN) location.href = `/?join=${m.code}`;
      break;
    case "hearing": if (mic.on) setMicState("hearing"); break;
    case "thinking": if (mic.on) setMicState("thinking"); break;
    case "idle": listeningState(); break;
    case "heard": onHeard(m); break;
  }
}

// ---- the match server: online, or this PC's own ------------------------------------------------------------------
let relay = null;                                    // this page's websocket to the match server

/** Where this page keeps its seat in a match (its code and key): a reload, or a dropped line, takes the same seat. */
function seatStore() {
  return ROLE === "host" ? `voiceops-seat-${G.online ? "online" : "local"}` : `voiceops-join-${JOIN || LOCAL_CODE}`;
}
function savedSeat() {
  try { return JSON.parse(sessionStorage.getItem(seatStore())) || {}; } catch (e) { return {}; }
}

/** The match server for the way this player plays, once that is chosen and the game's server is ready. Against the
 *  computer: this PC's own (nothing goes online, and no one can join by code). With another player: the one online if
 *  this copy has one, else this PC's own, for a player on the same network (on the https address, the host's PC's:
 *  it's the same server). */
function pickRelay() {
  if (!serverReady || !MODE || G.relay) return;
  G.online = MODE === "multi" && !!relayOnline;
  G.relay = G.online ? relayOnline : `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/match`;
  relayConnect();
}

/** This page's line to the match server. The host's page starts a match there (after a drop, the same one again); the
 *  other player's joins it by its code. A line lost is tried again every few seconds. */
function relayConnect() {
  if (quitting || !G.relay || relay) return;
  if (G.net !== "nomatch" && G.net !== "hostgone" && G.net !== "full" && G.net !== "started") G.net = "connecting";
  showMatch();
  let sock;
  try {
    sock = relay = new WebSocket(G.relay);
  } catch (e) {
    relay = null;
    G.net = "error";
    G.netWhy = "its address is not right (settings.py)";
    showMatch();
    return;
  }
  sock.onopen = () => {
    const seat = savedSeat();
    sock.send(JSON.stringify(ROLE === "host"
      ? { type: "create", v: RELAY_VERSION, code: G.online ? seat.code : LOCAL_CODE, key: seat.key }
      : { type: "join", v: RELAY_VERSION, code: JOIN || LOCAL_CODE, key: seat.key }));
  };
  sock.onmessage = (ev) => {
    if (relay !== sock || typeof ev.data !== "string") return;
    let m;
    try { m = JSON.parse(ev.data); } catch (e) { return; }
    if (m && typeof m === "object") onRelay(m);
  };
  sock.onclose = () => {
    if (relay !== sock) return;
    relay = null;
    if (G.net === "in" || G.net === "connecting") G.net = "lost";
    showMatch();
    guestLoad();
    if (!quitting) setTimeout(relayConnect, G.net === "version" ? 60000 : 3000);
  };
}

function relaySend(msg) {
  if (relay && relay.readyState === 1) relay.send(typeof msg === "string" ? msg : JSON.stringify(msg));
}

/** How the match stands, on the start card too. */
function guestLoad() {
  if (!ui.overlay.hidden) showCard();
}

/** What came from the match server: the match's code, the other player coming and going, a new battlefield, and the
 *  battle as it stands. */
function onRelay(m) {
  switch (m.type) {
    case "field":
      applyField(m);
      return;
    case "state":
      applyState(m);
      return;
    case "room":
      G.room = m.code;
      G.net = "in";
      if (Number.isInteger(m.team) && TEAMS[m.team]) MY = m.team;
      showMe();
      // the host says who commands Blue: the computer (1 player), or whoever joins (this PC's own match may still be
      // as the last way to play left it)
      if (ROLE === "host") sendOrders([{ kind: "bots", on: MODE === "bots" }]);
      try { sessionStorage.setItem(seatStore(), JSON.stringify({ code: m.code, key: m.key })); } catch (e) { /* private mode */ }
      if (ROLE === "guest") G.wasIn = true;
      break;
    case "peer":                                     // another player came or went (who is there: in each state)
      if (!m.joined && m.team === 0 && MY !== 0) G.net = "hostgone";
      else if (m.joined) G.net = "in";
      if (!m.joined && TEAMS[m.team] && m.team !== MY && G.present[m.team]) noteHeard(`${TEAMS[m.team].label}'s player left`);
      break;
    case "closed":
      G.net = "nomatch";
      break;
    case "nomatch": case "full": case "started": case "version": case "error":
      G.net = m.type;
      G.netWhy = typeof m.why === "string" ? m.why.slice(0, 120) : "";
      break;
    default:
      return;
  }
  showMatch();
  guestLoad();
}

/** What this player's microphone (or typing) said, back from this PC's server: shown here, with a sound, and the
 *  orders sent on to the match server, for this player's squad (only the orders and how many words, never the words). */
function onHeard(m) {
  const spoken = m.source === "voice";
  listeningState();
  if (m.source === "other") {                        // the other player's words, heard by this microphone too
    ui.heardText.classList.remove("miss");
    ui.heardText.classList.add("muted");
    ui.heardText.textContent = "(the other player)";
    ui.heardChips.innerHTML = '<span class="muted">Louder on their microphone, so not for your squad</span>';
    return;
  }
  if (spoken && G.asleep[MY] && !m.actions.some((a) => a.kind === "wake")) {
    showHeard(m.text, [], m.source);                 // heard, but asleep: nothing happens, not even "huh?"
    ui.heardChips.innerHTML = '<span class="muted">Asleep: say “wake up”</span>';
    return;
  }
  showHeard(m.text, m.actions, m.source, m.incomplete);
  // "huh?" only for a short try at a command: talk to someone else (or a soldier's own voice, heard just as it
  // finished) gets no answer, so the squad doesn't chatter over the next command
  const words = m.text.split(/\s+/).filter(Boolean).length, quiet = performance.now() > G.botTalkUntil + 800;
  if (m.actions.length) {
    sfx.blip();
    if (m.actions.some((a) => a.kind !== "sleep" && a.kind !== "wake")) G.commands++;
  } else if (m.called && m.called.length) {
    sfx.blip();                                      // the soldier answers "Go ahead."
  } else if (!spoken || (words <= (m.incomplete ? 5 : 3) && quiet)) {
    sfx.huh();
  }
  // up, down, left and right were said as ways on the screen: the match server gets them as ways on the battlefield
  relaySend({ type: "orders", actions: onField(m.actions), incomplete: !!m.incomplete, named: m.named || [],
              called: m.called || [], spoken, words, quiet });
}

async function startMic() {
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 },
  });
  mic.stream = stream;
  mic.ctx = new AudioContext({ sampleRate: 16000 });
  await mic.ctx.audioWorklet.addModule("/static/mic-worklet.js");
  const src = mic.ctx.createMediaStreamSource(stream);
  const node = new AudioWorkletNode(mic.ctx, "mic-packets", { processorOptions: { packet: 1600 } });
  const sink = mic.ctx.createGain();
  sink.gain.value = 0;                               // keeps the worklet running; nothing is heard
  src.connect(node).connect(sink).connect(mic.ctx.destination);
  node.port.onmessage = (e) => onMicPacket(e.data);
  mic.on = true;
}

function onMicPacket(buf) {
  const pcm = new Int16Array(buf);
  let sum = 0;
  for (let i = 0; i < pcm.length; i += 4) sum += pcm[i] * pcm[i];
  const rms = Math.sqrt(sum / (pcm.length / 4)) / 32768;
  mic.level = mic.level * 0.5 + Math.min(1, rms * 6) * 0.5;
  const open = talking();
  ui.meter.style.width = mic.on && open ? `${Math.round(mic.level * 100)}%` : "0%";
  if (!mic.on || !serverReady || !ws || ws.readyState !== 1) return;
  if (!open) {
    // push to talk, V not held: quiet goes in its place, so what was said before it ends as a command there (the
    // game's ears wait for a moment of quiet); the last of the real sound is kept for when V is pressed
    mic.pre.push(buf);
    if (mic.pre.length > PTT_PRE) mic.pre.shift();
    ws.send(new ArrayBuffer(buf.byteLength));
    return;
  }
  // sent while the bot talks too, so a command said over it isn't cut short; the server takes the bot's own words out
  ws.send(buf);
}

/** The squad hears the microphone now: always, or with push to talk on, while V is held (and a moment after). */
function talking() { return !settings.ptt || mic.held || performance.now() < mic.tailUntil; }

/** Push to talk: V pressed or let go. Pressed, the sound from just before goes first, so a word begun with the key
 *  isn't cut. */
function pttHold(down) {
  if (!settings.ptt || mic.held === down) return;
  mic.held = down;
  if (down) {
    if (mic.on && serverReady && ws && ws.readyState === 1) for (const b of mic.pre) ws.send(b);
    mic.pre = [];
  } else {
    mic.tailUntil = performance.now() + PTT_TAIL_MS;
  }
  showPtt();
  listeningState();
}

function setPtt(on) {
  settings.ptt = on;
  mic.held = false;
  mic.tailUntil = 0;
  mic.pre = [];
  showPtt();
  listeningState();
}

function showPtt() {
  ui.pttBtn.setAttribute("aria-pressed", settings.ptt ? "true" : "false");
  ui.pttBtn.classList.toggle("held", settings.ptt && mic.held);
  ui.pttSub.textContent = settings.ptt ? (mic.held ? "V · talking" : "V · on") : "V · off";
  ui.pttBtn.title = settings.ptt
    ? "Push to talk is on: your squad hears you only while you hold V. Click to switch it off"
    : "Push to talk is off: your squad listens all the time. Click to switch it on";
}

function toggleMic() {
  if (!mic.ctx) return;
  mic.on = !mic.on;
  if (mic.on && ws && ws.readyState === 1) ws.send(JSON.stringify({ type: "reset_ears" }));
  listeningState();
}

// ---- keys, typing, buttons --------------------------------------------------------------------------------------
const KEY_DIRS = { ArrowUp: "up", ArrowDown: "down", ArrowLeft: "left", ArrowRight: "right" };

function keyAction(actions, label) {
  showHeard(label, actions, "key");
  G.commands++;
  sendOrders(actions);
}

/** Orders for this player's squad, by key, to the match server (the arrows and W A S D: ways on the screen). */
function sendOrders(actions) {
  relaySend({ type: "orders", actions: onField(actions) });
}

/** Keys 1 to 4 and Tab: the soldier the keys are for (the one spoken to last, too). */
function pickSoldier(m) {
  if (!m || m.down) return;
  G.focus[MY] = m;
  m.calledAt = performance.now();
  G.focusHold = performance.now() + 500;
  sendOrders([{ kind: "focus", who: [m.name] }]);
}

document.addEventListener("keydown", (e) => {
  if (e.target === ui.typeBox || e.target === ui.joinCode) return;
  if (!ui.overlay.hidden) {
    if (e.key === "Enter" && !ui.startBtn.hidden) start();
    return;
  }
  if (/^[1-4]$/.test(e.key)) {
    pickSoldier(soldierOf(MY, SQUAD[+e.key - 1].name));
    return;
  }
  if (e.key === "Tab") {
    e.preventDefault();
    const up = standing(MY), i = up.indexOf(G.focus[MY]);
    if (up.length) pickSoldier(up[(i + (e.shiftKey ? up.length - 1 : 1)) % up.length]);
    return;
  }
  const me = keySoldier(MY), who = me ? [me.name] : null, tag = me ? `${me.label}: ` : "";
  const d = KEY_DIRS[e.key];
  if (d) {
    e.preventDefault();
    if (who) keyAction([{ kind: "move", dir: d, steps: e.shiftKey ? null : 1, far: e.shiftKey, who }],   // a meter
                       `${tag}${e.shiftKey ? "Shift + " : ""}${DIRS[d].arrow} key`);
    return;
  }
  const k = e.key.toLowerCase();
  const fireWay = { w: "up", a: "left", s: "down", d: "right", f: "forward" }[k];
  if (fireWay) {
    e.preventDefault();
    if (who) keyAction([{ kind: "shoot", dir: fireWay, shots: 1, who }], `${tag}${e.key.toUpperCase()} key`);
    return;
  }
  const simple = { " ": "stop", z: "undo", backspace: "undo", r: "restart", n: "new", "+": "faster", "=": "faster",
                   "-": "slower" }[k];
  if (simple) {
    e.preventDefault();
    const mine = simple === "undo" && who;
    keyAction([{ kind: simple, ...(mine ? { who } : {}) }], `${mine ? tag : ""}${e.key === " " ? "Space" : e.key.toUpperCase()} key`);
  } else if (k === "m") {
    toggleMic();
  } else if (k === "v") {
    if (!e.repeat) pttHold(true);                    // push to talk, when it's switched on
  } else if (k === "0") {
    zoomAt(0, view.w / 2, view.h / 2);               // the whole battlefield
  } else if (k === "q" || k === "e") {
    turnCamera(k === "q" ? -TURN_STEP : TURN_STEP);  // the camera, an eighth of a turn round the battlefield
  }
});

document.addEventListener("keyup", (e) => {
  if (e.key.toLowerCase() === "v") pttHold(false);
});
window.addEventListener("blur", () => pttHold(false));   // the window left with V down: its keyup never comes

// ---- the camera: zooming, moving, turning (view3d.js) -----------------------------------------------------------
canvas.addEventListener("wheel", (e) => {
  if (!G.field) return;
  e.preventDefault();                                // not the page's own zoom or scroll
  const r = canvas.getBoundingClientRect();
  const px = e.deltaMode === 1 ? 33 : e.deltaMode === 2 ? 400 : 1;   // lines or pages, as pixels
  zoomAt(Math.exp(-e.deltaY * px * ZOOM_STEP), e.clientX - r.left, e.clientY - r.top);
}, { passive: false });

// the left button drags the battlefield; the right (or middle) one turns the camera round it and tilts it
canvas.addEventListener("pointerdown", (e) => {
  if (e.button > 2 || !G.field) return;
  e.preventDefault();
  if (document.activeElement === ui.typeBox) ui.typeBox.blur();   // a click on the battlefield: the keys are the game's again
  drag.active = true;
  drag.turning = e.button !== 0;
  drag.x = e.clientX;
  drag.y = e.clientY;
  canvas.setPointerCapture(e.pointerId);
  canvas.classList.add("dragging");
});
canvas.addEventListener("pointermove", (e) => {
  if (!drag.active) return;
  const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
  if (drag.turning) {
    view.yaw += dx * 0.006;
    view.yawTo = view.yaw;
    view.tilt = Math.max(TILT_MIN, Math.min(TILT_MAX, view.tilt + dy * 0.004));
    setCamera();
  } else {
    const r = canvas.getBoundingClientRect();
    const [ax, ay] = groundAt(drag.x - r.left, drag.y - r.top), [bx, by] = groundAt(e.clientX - r.left, e.clientY - r.top);
    view.camX += ax - bx;
    view.camY += ay - by;
    clampCamera();
  }
  drag.x = e.clientX;
  drag.y = e.clientY;
});
canvas.addEventListener("contextmenu", (e) => e.preventDefault());
for (const type of ["pointerup", "pointercancel"]) {
  canvas.addEventListener(type, () => {
    drag.active = false;
    canvas.classList.remove("dragging");
  });
}

ui.typeForm.addEventListener("submit", (e) => {
  e.preventDefault();
  const text = ui.typeBox.value.trim();
  if (!text) return;
  if (ws && ws.readyState === 1 && serverReady) {
    ws.send(JSON.stringify({ type: "text", text }));
    ui.typeBox.value = "";
  } else {
    showHeard("The game's server isn't ready yet, so typed commands can't be read. Arrow keys work.", [], "key");
  }
});

ui.micBtn.addEventListener("click", () => {
  if (!mic.ctx) startMicSafely();
  else toggleMic();
});

ui.pttBtn.addEventListener("click", () => {
  setPtt(!settings.ptt);
  ui.pttBtn.blur();                                  // the keys are the game's again (Space is "stop")
});

async function startMicSafely() {
  try {
    await startMic();
    if (ws && ws.readyState === 1) ws.send(JSON.stringify({ type: "reset_ears" }));
  } catch (err) {
    mic.on = false;
    setMicState("off", "No microphone: allow it (lock icon in the address bar), or use keys and typing");
    return;
  }
  listeningState();
}

async function start() {
  if (ui.overlay.hidden || quitting) return;
  ui.overlay.hidden = true;
  makeAudio();
  if (audioCtx.state === "suspended") audioCtx.resume();
  if (!mic.ctx) await startMicSafely();
  const me = keySoldier(MY), hellos = voice.lines && voice.lines.hello;
  if (me && hellos && hellos.length) playLine("hello", Math.floor(Math.random() * hellos.length), me);
}

ui.startBtn.addEventListener("click", start);

/** The start card's buttons. The host's first: the two ways to play. 1 player starts at once. Multiplayer is the
 *  match's lobby (showLobby), on the host's page and on each joining player's, till the host starts the game; a page
 *  that comes back to a game under way (a reload) gets a button back into it. */
function showCard() {
  const pick = ROLE === "host" && !MODE, multi = MODE === "multi" && !quitting;
  const there = multi && G.net === "in", lobby = there && G.lobby === true;
  ui.modes.hidden = !pick || quitting;
  ui.lobby.hidden = !lobby;
  ui.overlay.classList.toggle("in-lobby", lobby);    // (the card without its how-to-play lines: the lobby needs the room)
  ui.startBtn.hidden = !(there && G.lobby === false);
  ui.backBtn.hidden = !(multi && ROLE === "host");
  ui.joinForm.hidden = !(multi && ROLE === "host" && relayOnline && !G.present.some((p, t) => p && t !== MY));
  if (multi) ui.startBtn.textContent = "Back into the battle";
  if (lobby) showLobby();
  if (!multi || !serverReady || (JOIN && !relayOnline)) return;
  if (!there) setLoad(netText() || "Connecting…", !["connecting", "off", "in"].includes(G.net));
  else if (lobby) setLoad("");
  else setLoad(G.lobby === false ? "The game is under way." : "Joining…");
}

/** The lobby, on the start card: who is in the match and who is ready; the game the host picks (every squad for
 *  itself, or with four players two against two); each joining player's Ready, and the host's Start game. */
function showLobby() {
  const host = MY === 0, here = TEAMS.map((_, t) => t).filter((t) => G.present[t]);
  const others = here.filter((t) => t !== 0);
  ui.lobbyInvite.innerHTML = host ? inviteHtml()
    : (G.online ? `Match <b class="code">${esc(G.room || "")}</b>. ` : "") +
      `You command <b class="t${MY}">${TEAMS[MY].label}</b>.`;
  ui.lobbyList.innerHTML = TEAMS.map((T, t) => {
    const state = !G.present[t] ? '<span class="muted">open</span>' : t === 0 ? "<span>host</span>"
      : G.ready[t] ? '<span class="ok">ready</span>' : '<span class="muted">not ready</span>';
    return `<div class="seat${G.present[t] ? "" : " empty"}"><b class="t${t}">${T.label}</b>` +
           `<small>${t === MY ? "you" : ""}</small>${state}</div>`;
  }).join("");
  for (const b of ui.lobbyModes.querySelectorAll("button")) {
    b.setAttribute("aria-pressed", b.dataset.game === G.mode ? "true" : "false");
    b.disabled = !host;
  }
  ui.readyBtn.hidden = host;
  ui.readyBtn.textContent = G.ready[MY] ? "Not ready" : "Ready";
  ui.readyBtn.classList.toggle("on", !!G.ready[MY]);
  ui.goBtn.hidden = !host;
  const why = !others.length ? "Waiting for players to join."
    : !others.every((t) => G.ready[t]) ? "Waiting for everyone to click Ready."
    : G.mode === "2v2" && here.length !== TEAMS.length ? "2 v 2 needs four players."
    : "";
  ui.goBtn.disabled = !!why;
  const game = here.length < 3 ? "one squad against the other, on the usual battlefield"
    : G.mode === "2v2" ? "2 v 2 on the cross: Orange and Green against Blue and Purple"
    : "free for all on the cross: the last squad standing wins";
  ui.lobbyNote.textContent = host ? why || `${here.length} players, ${game}. Press Start game.`
    : G.ready[MY] ? `Ready. Waiting for the host to start the game (${game}).` : "Click Ready when you are.";
}

/** The match went into its lobby or out of it, or who is in it changed. */
function lobbyChanged(was) {
  if (MODE === "multi" && !quitting) {
    if (was === true && G.lobby === false) start();                       // the host started the game
    else if (G.lobby && ui.overlay.hidden) ui.overlay.hidden = false;     // back to the lobby
  }
  showCard();
  showMatch();
}

/** A click in the lobby: the sound and the microphone may start from here on (a browser wants a click first), so the
 *  game can begin the moment the host starts it. */
function prime() {
  makeAudio();
  if (audioCtx.state === "suspended") audioCtx.resume();
  if (!mic.ctx) startMicSafely();
}

ui.readyBtn.addEventListener("click", () => {
  prime();
  sendOrders([{ kind: "ready", on: !G.ready[MY] }]);
});
ui.goBtn.addEventListener("click", () => {
  prime();
  sendOrders([{ kind: "start" }]);
});
ui.lobbyModes.addEventListener("click", (e) => {
  const b = e.target.closest("[data-game]");
  if (b && !b.disabled) sendOrders([{ kind: "mode", mode: b.dataset.game }]);
});

/** This player's colour, on the tab and the start card's badge. */
const badgeRing = [...document.querySelectorAll('.bot-badge [stroke="#ff8a5c"]')];
function showMe() {
  document.title = MY ? `Voice Ops · ${TEAMS[MY].label}` : "Voice Ops";
  for (const el of badgeRing) el.setAttribute("stroke", TEAMS[MY].hot);
}

ui.modes.addEventListener("click", (e) => {
  const b = e.target.closest("[data-mode]");
  if (!b || MODE) return;
  MODE = b.dataset.mode;
  showCard();
  pickRelay();
  showMatch();
  if (MODE !== "multi") {
    start();
    return;
  }
  prime();
  ui.youAre.innerHTML = 'You command <b class="t0">Orange</b>, landing on the left. Up to three more players join ' +
    "from their own PCs: you start the game once everyone is ready.";
});
ui.backBtn.addEventListener("click", () => { location.href = "/"; });    // the start card again, from its beginning

/** Online: joining the other player's match opens this page again as theirs to join (Blue). */
ui.joinForm.addEventListener("submit", (e) => {
  e.preventDefault();
  const code = ui.joinCode.value.toUpperCase().replace(/[^A-Z]/g, "");
  if (code.length !== 4) {
    setLoad("A match code is four letters, such as KQFT: the other player's Battle card shows it.", true);
    ui.joinCode.focus();
    return;
  }
  location.href = `/?join=${code}`;
});

// ---- quitting ---------------------------------------------------------------------------------------------------
let quitting = false;

/** The Quit button: stops the game's server at once (that frees the graphics card), then closes this window. On the
 *  other player's page it's Leave: this page lets go of the game; the host's game goes on. */
async function quitGame() {
  if (quitting) return;
  quitting = true;
  ui.quitBtn.disabled = true;
  mic.on = false;
  if (mic.stream) mic.stream.getTracks().forEach((t) => t.stop());   // the browser lets go of the microphone
  if (voice.playing) { try { voice.playing.stop(); } catch (e) { /* already ended */ } }
  if (relay) relay.close();                          // the other player hears this one left
  showCard();                                        // (quitting: none of the start card's buttons)
  if (LAN_GUEST) {
    if (ws) ws.close();
    ui.startBtn.hidden = true;
    ui.overlay.hidden = false;
    setLoad("You left the battle. Close this tab, or reload it to join again.");
    return;
  }
  let stopped;
  try {
    stopped = (await fetch("/quit", { method: "POST" })).ok;
  } catch (e) {
    stopped = true;                                  // no server there: nothing left to stop
  }
  ui.startBtn.hidden = true;
  ui.overlay.hidden = false;
  setLoad(stopped ? "Voice Ops has stopped. You can close this window."
                  : "The game's server didn't stop. Close this window and it stops by itself in about 15 seconds.",
          !stopped);
  window.close();                                    // allowed in the game's own window; a browser tab may refuse
}
ui.quitBtn.addEventListener("click", quitGame);

window.addEventListener("resize", layout);

// ---- go ---------------------------------------------------------------------------------------------------------
if (ROLE === "guest") {
  showMe();
  if (JOIN) {
    ui.youAre.innerHTML = `You're joining match <b class="code">${JOIN}</b>: you get the next free squad ` +
      '(<b class="t1">Blue</b>, <b class="t2">Green</b> or <b class="t3">Purple</b>). <a href="/">Back</a>';
  } else {
    ui.quitBtn.lastChild.textContent = " Leave";
    ui.quitBtn.title = "Leave the battle (the host's game goes on)";
    ui.youAre.innerHTML = 'You get the next free squad, against the host\'s <b class="t0">Orange</b> squad.';
  }
} else {
  ui.youAre.innerHTML = 'You command <b class="t0">Orange</b>, landing on the left, against <b class="t1">Blue</b>, on the right.';
}
showCard();
showPtt();
showMatch();
listeningState();
connect();
requestAnimationFrame(frame);
