// The walkable scene: canvas 2D, no libraries, nothing fetched. Built by puppet/scene.py,
// which puts every picture into the #scene-data block of the page.
(() => {
"use strict";

const DATA = JSON.parse(document.getElementById("scene-data").textContent);
const [DESIGN_W, VH] = DATA.view;
const WORLD = DATA.world;
const TEXT = DATA.text;
const AREAS = DATA.areas;
const $ = (id) => document.getElementById(id);
const clamp = (v, low, high) => Math.max(low, Math.min(high, v));
const calm = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;

const stage = $("stage"), canvas = $("view"), panel = $("panel");
const ctx = canvas.getContext("2d");

let Vw = DESIGN_W;               // view units across (the window's shape decides); VH is fixed
let k = 1, cssScale = 1;         // device and CSS pixels per view unit
let camera = 0;                  // world x in the middle of the view
let lookY = 0, follow = true, drag = null, goal = null, clock = 0;
let layers = [], residents = [], swarm = [], flyer = null, me = null;
let letters = 0, met = 0, message = null, near = null, cardKey = "", areaNow = -1, ready = false;
const held = {left: false, right: false};

// ------------------------------------------------------------------ pictures

function picture(src) {
  return new Promise((done, fail) => {
    const image = new Image();
    image.onload = () => done(image);
    image.onerror = () => fail(new Error("A picture inside this page could not be read."));
    image.src = src;
  });
}

const sheetsOf = (list) => Promise.all(list.map(picture));

// cell u of a set of grids: [sheet, x, y]
function cell(grid, u, w, h) {
  const j = u % grid.per;
  return [grid.sheets[Math.floor(u / grid.per)], (j % grid.cols) * w, Math.floor(j / grid.cols) * h];
}

async function readLayer(data) {
  const layer = {...data, image: await picture(data.src), patches: []};
  if (data.patches && data.patches.length) {       // a living layer keeps its own surface to repaint
    layer.surface = document.createElement("canvas");
    layer.surface.width = data.w;
    layer.surface.height = data.h;
    layer.paint = layer.surface.getContext("2d");
    layer.paint.drawImage(layer.image, 0, 0);
    layer.patches = await Promise.all(data.patches.map(
      async (p) => ({...p, sheets: await sheetsOf(p.atlases), shown: -1})));
  }
  return layer;
}

async function readSprite(data) {
  const clips = {};
  for (const [name, clip] of Object.entries(data.clips)) {
    clips[name] = {...clip, sheets: await sheetsOf(clip.atlases)};
  }
  const idle = clips.idle;
  return {...data, clips, half: Math.max(24, idle.w * data.draw * 0.32)};
}

function random(seed) {                            // small and repeatable
  return () => {
    seed = (seed + 0x6D2B79F5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// ------------------------------------------------------------------ the walk

const reach = () => me.sprite.height * 0.62 + 30;

function limits() {
  return WORLD <= Vw ? [WORLD / 2, WORLD / 2] : [Vw / 2, WORLD - Vw / 2];
}

const followPoint = () => clamp(me.x + me.facing * 0.04 * Vw, ...limits());

function areaIndex(x) {
  let found = 0;
  AREAS.forEach((area, i) => { if (x >= area.x) found = i; });
  return found;
}

function areaMiddle(i) {
  const end = i + 1 < AREAS.length ? AREAS[i + 1].x : WORLD;
  return clamp((AREAS[i].x + end) / 2, ...DATA.walk);
}

function walkTo(x, then) {
  goal = {x: clamp(x, ...DATA.walk), then, t: 0};
  follow = true;
  message = null;
  dismissHint();
}

function greet(r) {
  me.facing = Math.sign(r.x - me.x) || me.facing;
  const greeting = r.sprite.clips.wave ? "wave" : "hop";         // hop: for those with no arms to wave
  if (r.sprite.clips[greeting]) { r.once = greeting; r.t = 0; }
}

function talk(r) {
  if (Math.abs(r.x - me.x) > reach()) {
    walkTo(r.x - (Math.sign(r.x - me.x) || 1) * reach() * 0.7, () => greet(r));
    return;
  }
  if (near === r) r.line = (r.line + 1) % r.lines.length;
  message = null;
  greet(r);
}

function chaseFlyer() {
  if (!flyer || flyer.state !== "flying") return;
  const closer = Math.abs(clamp(flyer.x, ...DATA.walk) - me.x) > 2;
  if (Math.abs(flyer.x - me.x) <= 130 || !closer) catchFlyer();    // at the end of the planks: reach up
  else walkTo(flyer.x, chaseFlyer);
}

function catchFlyer() {
  me.facing = Math.sign(flyer.x - me.x) || me.facing;
  me.once = me.sprite.clips.cheer ? "cheer" : me.sprite.clips.hop ? "hop" : null;
  me.t = 0;
  Object.assign(flyer, {state: "caught", timer: 0, from: [flyer.x - camera + Vw / 2, flyer.y + lookY]});
}

function center() {
  follow = true;
}

function play(actor, clip) {
  if (actor.clip !== clip) { actor.clip = clip; actor.t = 0; }
}

function finished(actor) {
  const clip = actor.sprite.clips[actor.clip];
  return actor.once === actor.clip && actor.t * clip.fps >= clip.seq.length;
}

function movePlayer(dt) {
  let v = (held.right ? 1 : 0) - (held.left ? 1 : 0);
  if (v) goal = null;
  else if (goal) {
    const d = goal.x - me.x;
    goal.t += dt;
    if (Math.abs(d) <= me.speed * dt) {
      me.x = goal.x;
      const then = goal.then;
      goal = null;
      if (then) then();
    } else v = Math.sign(d);
  }
  const before = me.x;
  me.x = clamp(me.x + v * me.speed * dt, ...DATA.walk);
  if (v) me.facing = v;
  me.walking = me.x !== before;
  if (me.walking) me.once = null;
  play(me, me.walking ? "walk" : me.once || "idle");
  me.t += dt;
  if (finished(me)) { me.once = null; play(me, "idle"); }
}

function moveResidents(dt) {
  let closest = null;
  for (const r of residents) {
    play(r, r.once || "idle");
    r.t += dt;
    if (finished(r)) { r.once = null; play(r, "idle"); }
    if (Math.abs(r.x - me.x) <= reach() && (!closest || Math.abs(r.x - me.x) < Math.abs(closest.x - me.x))) {
      closest = r;
    }
  }
  near = closest;
  if (near && !near.met) { near.met = true; met += 1; updateHud(); }
}

function placeFlyer() {
  const [x, y] = flyer.spots[flyer.spot % flyer.spots.length], t = flyer.t;
  flyer.x = x + 70 * Math.sin(t * 0.5) + 24 * Math.sin(t * 1.25);
  flyer.y = y + 16 * Math.sin(t * 1.9) + 7 * Math.sin(t * 3.7);
  flyer.angle = 0.1 * Math.sin(t * 2.2) - 0.06 * Math.cos(t * 0.5);
}

function moveFlyer(dt) {
  if (!flyer) return;
  flyer.t += dt;
  flyer.timer += dt;
  if (flyer.state === "flying") placeFlyer();
  else if (flyer.state === "caught" && flyer.timer > 0.75) {
    letters += 1;
    message = {text: flyer.messages[(letters - 1) % flyer.messages.length], t: 0};
    Object.assign(flyer, {state: "away", timer: 0});
    updateHud();
  } else if (flyer.state === "away" && flyer.timer > flyer.respawn) {
    const n = flyer.spots.length;
    let spot = (flyer.spot + 1) % n;
    if (n > 1 && Math.abs(flyer.spots[spot][0] - me.x) < 260) spot = (spot + 1) % n;
    Object.assign(flyer, {state: "flying", timer: 0, spot});
    placeFlyer();
  }
}

function update(dt) {
  clock += dt;
  movePlayer(dt);
  moveResidents(dt);
  moveFlyer(dt);
  const looking = drag && drag.moved;
  if (follow && !looking) camera += (followPoint() - camera) * (1 - Math.exp(-6 * dt));
  camera = clamp(camera, ...limits());
  if (!looking) lookY -= lookY * (1 - Math.exp(-7 * dt));
  if (message) { message.t += dt; if (message.t > 9) message = null; }
  const away = !follow && Math.abs(camera - followPoint()) > 24;
  $("center").hidden = !away;
  updateSign();
  updateCard();
}

// ------------------------------------------------------------------ words

function updateSign() {
  const i = areaIndex(me.x);
  if (i === areaNow) return;
  areaNow = i;
  $("area-name").textContent = AREAS[i].name;
  $("area-note").textContent = AREAS[i].note;
  const sign = $("sign");
  sign.classList.remove("pop");
  void sign.offsetWidth;                           // restart the animation
  sign.classList.add("pop");
}

function updateHud() {
  $("letter-count").textContent = String(letters);
  $("friend-count").textContent = met + "/" + residents.length;
  $("letters").hidden = !flyer;
  $("friends").hidden = !residents.length;
}

function cardNow() {
  if (message) {
    return {key: "letter " + letters, face: "letter", name: TEXT.caught, text: message.text, button: TEXT.thanks,
            act: () => { message = null; }};
  }
  if (near) {
    return {key: "near " + residents.indexOf(near) + " " + near.line, face: near, name: near.name,
            text: near.lines[near.line], button: near.lines.length > 1 ? TEXT.chat : TEXT.hello,
            act: () => talk(near)};
  }
  const next = (areaNow + 1) % AREAS.length, here = AREAS[areaNow];
  if (flyer && flyer.state === "flying") {
    // go by the spot it hovers about, not where it bobs this moment: the card holds still while you do
    const spot = flyer.spots[flyer.spot % flyer.spots.length][0];
    const close = Math.abs(spot - me.x) < Vw * 0.55, there = areaIndex(spot);
    if (close || there === areaNow) {
      return {key: close ? "catch" : "catch here " + areaNow, face: "letter", name: TEXT.catch,
              text: close ? TEXT.reach : here.note || TEXT.release, button: TEXT.grab, act: chaseFlyer};
    }
    const at = AREAS[there].name;                  // out of sight elsewhere: say where, and go there
    return {key: "seek " + areaNow + " " + at, face: "letter", name: TEXT.catch,
            text: TEXT.seen.replace("{name}", at), button: TEXT.stroll.replace("{name}", at),
            act: () => walkTo(spot)};
  }
  const card = {key: "walk " + areaNow, face: me, name: here.name, text: here.note || TEXT.release,
                button: "", act: null};
  if (AREAS.length > 1) {
    card.button = TEXT.stroll.replace("{name}", AREAS[next].name);
    card.act = () => walkTo(areaMiddle(next));
  }
  return card;
}

let cardAct = null;

function drawFace(face) {
  const portrait = $("portrait"), g = portrait.getContext("2d");
  g.clearRect(0, 0, portrait.width, portrait.height);
  g.imageSmoothingQuality = "high";
  if (face === "letter") {
    const image = flyer.image, s = 0.86 * portrait.width / Math.max(image.width, image.height);
    g.drawImage(image, (portrait.width - image.width * s) / 2, (portrait.height - image.height * s) / 2,
                image.width * s, image.height * s);
    return;
  }
  const [x, y, side] = face.sprite.portrait;
  g.drawImage(face.sprite.clips.idle.sheets[0], x, y, side, side, 0, 0, portrait.width, portrait.height);
}

function updateCard() {
  const card = cardNow();
  cardAct = card.act;
  if (card.key === cardKey) return;
  cardKey = card.key;
  $("card-name").textContent = card.name;
  $("card-text").textContent = card.text;
  $("action").textContent = card.button;
  $("action").hidden = !card.button;
  drawFace(card.face);
}

function act() {
  if (flyer && flyer.state === "flying" && Math.abs(flyer.x - me.x) <= 130) catchFlyer();
  else if (cardAct) cardAct();
}

let hintTimer = 0;

function dismissHint() {                           // it lies over the planks: go once it has been used
  if (!hintTimer) hintTimer = setTimeout(() => $("hint").classList.add("gone"), 1500);
}

// ------------------------------------------------------------------ drawing

const snap = (v) => Math.round(v * k) / k;         // whole device pixels: no shimmer, no seams

function layerX(layer) {
  const [amount, seconds] = layer.drift;
  const drift = amount && !calm ? amount * Math.sin(clock * 2 * Math.PI / seconds) : 0;
  return Vw / 2 - layer.w / 2 - (camera - WORLD / 2) * layer.depth + layer.x + drift;
}

// A strip of the layer's edge turned over, where looking up or down would open a gap.
function mirror(source, sx, sw, sy, gap, x, edge, above) {
  ctx.save();
  ctx.translate(0, edge);
  ctx.scale(1, -1);
  ctx.drawImage(source, sx, sy, sw, gap, x, above ? 0 : -gap, sw, gap);
  ctx.restore();
}

function drawLayer(layer) {
  const x = snap(layerX(layer)), y = snap(layer.y + lookY * layer.depth);
  const sx = Math.max(0, Math.floor(-x)), sw = Math.min(layer.w, Math.ceil(Vw - x)) - sx;
  if (sw <= 0) return;
  const source = layer.surface || layer.image;
  ctx.drawImage(source, sx, 0, sw, layer.h, x + sx, y, sw, layer.h);
  if (!layer.front && layer.y <= 0 && y > 0) mirror(source, sx, sw, 0, y, x + sx, y, true);
  const under = VH - y - layer.h;
  if (layer.y + layer.h >= VH && under > 0) {
    mirror(source, sx, sw, layer.h - under, under, x + sx, y + layer.h, false);
  }
}

function animateLayers() {
  for (const layer of layers) {
    for (const patch of layer.patches) {
      const u = patch.seq[Math.floor(clock * patch.fps) % patch.seq.length];
      const [x, y, w, h] = patch.box, left = layerX(layer) + x;
      if (u === patch.shown || left > Vw || left + w < 0) continue;
      const [sheet, sx, sy] = cell(patch, u, w, h);
      layer.paint.clearRect(x, y, w, h);           // replace, never blend: it is the painting's frame
      layer.paint.drawImage(sheet, sx, sy, w, h, x, y, w, h);
      patch.shown = u;
    }
  }
}

function drawSprite(actor, flip, rate) {
  const sprite = actor.sprite, clip = sprite.clips[actor.clip] || sprite.clips.idle;
  let n = Math.floor(actor.t * clip.fps * rate);
  n = clip.loop ? n % clip.seq.length : Math.min(n, clip.seq.length - 1);
  const [sheet, sx, sy] = cell(clip, clip.seq[n], clip.w, clip.h);
  const d = sprite.draw, x = actor.x - camera + Vw / 2, ground = sprite.ground + lookY;
  if (sprite.shadow) {
    ctx.save();
    ctx.translate(x, ground);
    ctx.scale(1, 0.17);
    const r = sprite.shadow, soft = ctx.createRadialGradient(0, 0, 0, 0, 0, r);
    soft.addColorStop(0, "rgba(48,24,28,0.34)");
    soft.addColorStop(0.65, "rgba(48,24,28,0.24)");
    soft.addColorStop(1, "rgba(48,24,28,0)");
    ctx.fillStyle = soft;
    ctx.fillRect(-r, -r, 2 * r, 2 * r);
    ctx.restore();
  }
  ctx.save();
  ctx.translate(snap(x), snap(ground));
  if (flip) ctx.scale(-1, 1);                      // the painting turned to face the way it goes
  ctx.drawImage(sheet, sx, sy, clip.w, clip.h, -clip.anchor[0] * d, -clip.anchor[1] * d, clip.w * d, clip.h * d);
  ctx.restore();
}

function drawActors() {
  const all = [...residents, me].sort((a, b) => a.sprite.ground - b.sprite.ground || (a === me) - (b === me));
  const stride = clamp(me.speed / (1.2 * me.sprite.height), 1, 1.5);
  for (const actor of all) {
    const own = actor.sprite.facing;
    if (actor === me) drawSprite(me, own !== 0 && me.facing !== own, me.clip === "walk" ? stride : 1);
    else drawSprite(actor, own !== 0 && near === actor && Math.sign(me.x - actor.x) === -own, 1);
  }
}

function drawGoal() {
  if (!goal) return;
  const r = 13 + 2.5 * Math.sin(goal.t * 7);
  ctx.save();
  ctx.translate(goal.x - camera + Vw / 2, me.sprite.ground + lookY + 3);
  ctx.scale(1, 0.42);
  ctx.beginPath();
  ctx.arc(0, 0, r, 0, 2 * Math.PI);
  ctx.fillStyle = "rgba(255,249,232,0.5)";
  ctx.fill();
  ctx.lineWidth = 3;
  ctx.strokeStyle = "rgba(255,255,255,0.9)";
  ctx.stroke();
  ctx.restore();
}

function halo(x, y, r, colour) {
  const light = ctx.createRadialGradient(x, y, 0, x, y, r);
  light.addColorStop(0, colour);
  light.addColorStop(1, "rgba(255,250,220,0)");
  ctx.fillStyle = light;
  ctx.fillRect(x - r, y - r, 2 * r, 2 * r);
}

function drawFlyer() {
  if (!flyer || flyer.state === "away") return;
  let x = flyer.x - camera + Vw / 2, y = flyer.y + lookY, size = flyer.draw, angle = flyer.angle;
  if (flyer.state === "caught") {                  // off to the letter counter
    const p = Math.min(1, flyer.timer / 0.75), ease = p * p * (3 - 2 * p);
    const box = canvas.getBoundingClientRect(), icon = $("letters").getBoundingClientRect();
    const inside = icon.top < box.bottom - 4;
    const to = !inside ? [Vw - 40, 30]             // the counter is under the picture: fly to a corner
      : [(icon.left + 16 - box.left) / cssScale, (icon.top + icon.height / 2 - box.top) / cssScale];
    x = flyer.from[0] + (to[0] - flyer.from[0]) * ease;
    y = flyer.from[1] + (to[1] - flyer.from[1]) * ease - 60 * Math.sin(Math.PI * p);
    size *= 1 - 0.6 * ease;
    angle += 0.4 * Math.sin(p * 9);
  } else {
    halo(x, y, Math.max(flyer.w, flyer.h) * flyer.draw * 0.8, "rgba(255,246,200,0.55)");
  }
  ctx.save();
  ctx.translate(x, y);
  ctx.rotate(angle);
  ctx.drawImage(flyer.image, -flyer.w * size / 2, -flyer.h * size / 2, flyer.w * size, flyer.h * size);
  ctx.restore();
}

// ------------------------------------------------------------------ drifting things

const TINTS = {petals: ["#ffc4d8", "#ffe3ec", "#ff9fbd"], leaves: ["#9cc44a", "#c9b347", "#e2963a"],
               snow: ["#ffffff", "#e9f2ff"], fireflies: ["#fff0a0", "#dcff94"],
               sparkles: ["#fff3bd", "#ffffff", "#c9ecff"]};

function makeSwarm(groups) {
  const next = random(11);
  return groups.flatMap((group) => Array.from({length: group.count}, (_, i) => {
    const tints = group.color ? [group.color] : TINTS[group.style];
    return {style: group.style, depth: group.depth, colour: tints[i % tints.length], x: next() * 4000,
            y: next() * VH, phase: next() * 6.283, size: 0.7 + next() * 0.6, pace: 0.7 + next() * 0.6};
  }));
}

function drawSwarm() {
  if (calm) return;
  const span = Vw + 80, wrap = (v, n) => ((v % n) + n) % n;
  for (const p of swarm) {
    const falls = p.style === "petals" || p.style === "leaves" || p.style === "snow";
    let x = wrap(p.x - camera * p.depth + (falls ? clock * 8 * p.pace : 0), span) - 40;
    let y = p.y;
    ctx.save();
    ctx.fillStyle = p.colour;
    if (falls) {
      y = wrap(p.y + clock * (p.style === "leaves" ? 30 : 22) * p.pace, VH + 40) - 20;
      x += 16 * Math.sin(clock * 1.1 * p.pace + p.phase);
      ctx.translate(x, y + lookY * p.depth);
      ctx.rotate(clock * 1.4 * p.pace + p.phase);
      ctx.globalAlpha = 0.92;
      ctx.beginPath();
      if (p.style === "snow") ctx.arc(0, 0, 2.4 * p.size, 0, 2 * Math.PI);
      else {
        const long = (p.style === "leaves" ? 6.5 : 4.8) * p.size;
        const wide = long * 0.55 * (0.35 + 0.65 * Math.abs(Math.cos(clock * 2 * p.pace + p.phase)));
        ctx.ellipse(0, 0, long, wide, 0, 0, 2 * Math.PI);
      }
      ctx.fill();
    } else if (p.style === "fireflies") {
      x += 18 * Math.sin(clock * 0.7 * p.pace + p.phase);
      y += 12 * Math.cos(clock * 0.9 * p.pace + p.phase);
      ctx.globalAlpha = 0.35 + 0.65 * Math.pow(Math.sin(clock * 1.6 * p.pace + p.phase), 2);
      halo(x, y + lookY * p.depth, 8 * p.size, p.colour);
    } else {
      const lit = Math.pow(Math.max(0, Math.sin(clock * 1.7 * p.pace + p.phase)), 8);
      const r = 6 * p.size * lit;
      ctx.translate(x, y + lookY * p.depth);
      ctx.globalAlpha = lit;
      ctx.beginPath();
      for (let j = 0; j < 8; j++) {
        const a = j * Math.PI / 4, d = j % 2 ? r * 0.24 : r;
        ctx.lineTo(Math.cos(a) * d, Math.sin(a) * d);
      }
      ctx.fill();
    }
    ctx.restore();
  }
}

function draw() {
  ctx.setTransform(k, 0, 0, k, 0, 0);
  ctx.imageSmoothingEnabled = true;
  ctx.imageSmoothingQuality = "high";
  ctx.fillStyle = "#2b2332";
  ctx.fillRect(0, 0, Vw, VH);
  animateLayers();
  layers.filter((l) => !l.front).forEach(drawLayer);
  drawGoal();
  drawActors();
  if (!flyer || flyer.state !== "caught") drawFlyer();
  layers.filter((l) => l.front).forEach(drawLayer);
  drawSwarm();
  if (flyer && flyer.state === "caught") drawFlyer();
}

// ------------------------------------------------------------------ the window

function widest() {                                // how wide a view the layers can cover end to end
  let most = Math.min(WORLD, 1600);
  for (const l of DATA.layers) {
    if (!l.front && l.depth < 1) {
      most = Math.min(most, (l.w - 2 * (l.drift[0] + Math.abs(l.x)) - WORLD * l.depth) / (1 - l.depth));
    }
  }
  return Math.max(DESIGN_W, most);
}

function layout() {
  const ww = window.innerWidth, wh = window.innerHeight;
  const tall = ww / wh < 1.15;
  const unit = VH / 540;                           // the numbers below are for a view 540 tall
  document.body.classList.toggle("tall", tall);
  let cw, ch;
  let cramped = false;
  if (tall) {                                      // phones held upright: the words go underneath
    const wanted = Math.min(ww * 1.2, wh * 0.6);
    const words = 230 * clamp(ww / 390, 0.95, 1.3);   // the counters and the card; the hint adds a fifth
    cramped = wh - words * 1.2 < wanted;              // the hint is the first to go
    Vw = clamp(VH * ww / Math.max(Math.min(wanted, wh - words * (cramped ? 1 : 1.2)), 200), 440 * unit, widest());
    cw = ww;
    ch = Math.round(VH * cw / Vw);
  } else {
    Vw = clamp(VH * ww / wh, Math.min(DESIGN_W, 720 * unit), widest());
    const s = Math.min(ww / Vw, wh / VH);
    cw = Math.round(Vw * s);
    ch = Math.round(VH * s);
  }
  document.body.classList.toggle("cramped", cramped);
  stage.style.width = cw + "px";
  stage.style.height = ch + "px";
  const dpr = Math.min(window.devicePixelRatio || 1, 3, 4096 / cw);
  canvas.width = Math.round(cw * dpr);
  canvas.height = Math.round(ch * dpr);
  k = canvas.width / Vw;
  cssScale = cw / Vw;
  // words and buttons go by the size on screen, whatever the view's height
  const ui = tall ? clamp(ww / 390, 0.95, 1.3) : clamp(ch / 540, 0.74, 1.6);
  document.documentElement.style.setProperty("--s", ui.toFixed(3));
  (tall ? $("app") : stage).appendChild(panel);
  (tall ? panel : stage).appendChild($("hint"));
  camera = clamp(camera, ...limits());
}

// ------------------------------------------------------------------ hands

function tap(event) {
  const box = canvas.getBoundingClientRect();
  const x = (event.clientX - box.left) / cssScale + camera - Vw / 2;
  const y = (event.clientY - box.top) / cssScale - lookY;
  const finger = 26 / cssScale;                    // small things get at least a fingertip
  if (flyer && flyer.state === "flying" && Math.abs(x - flyer.x) < flyer.w * flyer.draw / 2 + finger &&
      Math.abs(y - flyer.y) < flyer.h * flyer.draw / 2 + finger) {
    chaseFlyer();
    return;
  }
  for (const r of residents) {
    if (Math.abs(x - r.x) < r.sprite.half + finger / 2 && y > r.sprite.ground - r.sprite.height - finger &&
        y < r.sprite.ground + finger / 2) {
      talk(r);
      return;
    }
  }
  if (y >= DATA.ground - 52) walkTo(x);
}

function release() {
  drag = null;
  canvas.classList.remove("dragging");
}

function listen() {
  canvas.addEventListener("pointerdown", (e) => {
    if (drag || (e.pointerType === "mouse" && e.button !== 0)) return;
    canvas.focus({preventScroll: true});
    canvas.setPointerCapture(e.pointerId);
    drag = {id: e.pointerId, x: e.clientX, y: e.clientY, camera, lookY, moved: false};
  });
  canvas.addEventListener("pointermove", (e) => {
    if (!drag || e.pointerId !== drag.id) return;
    const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
    if (!drag.moved && Math.hypot(dx, dy) < 9) return;
    drag.moved = true;
    follow = false;
    canvas.classList.add("dragging");
    camera = clamp(drag.camera - dx / cssScale, ...limits());
    lookY = clamp(drag.lookY + 0.4 * dy / cssScale, -12, 40);
    dismissHint();
  });
  canvas.addEventListener("pointerup", (e) => {
    if (!drag || e.pointerId !== drag.id) return;
    if (!drag.moved) tap(e);
    release();
  });
  canvas.addEventListener("pointercancel", release);
  canvas.addEventListener("wheel", (e) => {
    e.preventDefault();
    const d = Math.abs(e.deltaX) > Math.abs(e.deltaY) ? e.deltaX : e.deltaY;
    follow = false;
    camera = clamp(camera + d / cssScale, ...limits());
  }, {passive: false});

  for (const [id, side, step] of [["left", "left", -1], ["right", "right", 1]]) {
    const button = $(id);
    const up = () => { held[side] = false; button.classList.remove("on"); };
    button.addEventListener("pointerdown", (e) => {
      e.preventDefault();
      button.setPointerCapture(e.pointerId);
      held[side] = true;
      follow = true;
      message = null;
      button.classList.add("on");
      dismissHint();
    });
    button.addEventListener("pointerup", up);
    button.addEventListener("pointercancel", up);
    button.addEventListener("lostpointercapture", up);
    button.addEventListener("click", (e) => { if (e.detail === 0) walkTo(me.x + step * 160); });   // keyboard
  }
  $("center").addEventListener("click", center);
  $("action").addEventListener("click", () => { if (cardAct) cardAct(); });

  const walkKeys = {ArrowLeft: "left", KeyA: "left", ArrowRight: "right", KeyD: "right"};
  window.addEventListener("keydown", (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const side = walkKeys[e.code];
    if (side) {
      e.preventDefault();
      if (!e.repeat) { follow = true; message = null; dismissHint(); }
      held[side] = true;
    } else if (["Space", "Enter", "KeyE"].includes(e.code) && !(e.target instanceof HTMLButtonElement)) {
      e.preventDefault();
      if (!e.repeat) act();
    } else if (e.code === "KeyC" || e.code === "Home") {
      center();
    } else if (e.code === "Escape") {
      message = null;
    }
  });
  window.addEventListener("keyup", (e) => { if (walkKeys[e.code]) held[walkKeys[e.code]] = false; });
  window.addEventListener("blur", () => { held.left = held.right = false; release(); });
  window.addEventListener("resize", layout);
  document.addEventListener("contextmenu", (e) => e.preventDefault());
}

// ------------------------------------------------------------------ start

function actor(sprite, x, extra) {
  return {sprite, x, t: 0, clip: "idle", once: null, ...extra};
}

async function start() {
  layers = await Promise.all(DATA.layers.map(readLayer));
  const hero = await readSprite(DATA.player);
  me = actor(hero, DATA.player.x, {facing: hero.facing || 1, speed: DATA.player.speed, walking: false});
  const others = await Promise.all(DATA.residents.map(readSprite));
  residents = others.map((s, i) => actor(s, s.x, {name: s.name, lines: DATA.residents[i].lines, line: 0,
                                                  met: false, t: 0.7 * (i + 1)}));
  if (DATA.flyer) {
    flyer = {...DATA.flyer, image: await picture(DATA.flyer.src), spot: 0, t: 0, timer: 0, state: "flying"};
    placeFlyer();
  }
  swarm = makeSwarm(DATA.particles);
  $("hint-walk").textContent = TEXT.hint;
  $("hint-look").textContent = TEXT.look;
  $("center").textContent = TEXT.center;
  listen();
  layout();
  camera = followPoint();
  updateHud();
  update(0);
  draw();
  ready = true;
  document.body.classList.add("ready");
  let last = null;
  const tick = (now) => {
    const dt = last === null ? 0 : Math.min(0.05, (now - last) / 1000);
    last = now;
    update(dt);
    draw();
    requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
}

// a read-only window on the walk, for tests and for the curious
window.chibiScene = {
  state: () => ({ready, x: me && me.x, camera, left: camera - Vw / 2, view: [Vw, VH], follow, lookY,
                 walking: me && me.walking, facing: me && me.facing, clip: me && me.clip,
                 area: areaNow >= 0 ? AREAS[areaNow].name : "", letters, met, goal: goal && goal.x,
                 flyer: flyer && {x: flyer.x, y: flyer.y, state: flyer.state}, card: cardKey, clock}),
  client: (x, y) => {                              // where a world point is on the screen
    const box = canvas.getBoundingClientRect();
    return [box.left + (x - camera + Vw / 2) * cssScale, box.top + (y + lookY) * cssScale];
  },
};

start().catch((error) => {
  $("loading").textContent = error.message;
  console.error(error);
});
})();
