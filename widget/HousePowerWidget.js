// Variables used by Scriptable.
// These must be at the very top of the file. Do not edit.
// icon-color: light-brown; icon-glyph: sf:wand.and.stars;
// House Power widget for Scriptable (iOS) - v10
// The same 3D-rendered cutaway as the dashboard, with whatever is switched on lit where it stands.
// The picture follows sunrise and sunset; it warms to amber when something needs a look, red on an
// alert, and dims when readings stop. Arrows are the change over about 2 hours.
//   Small  - the whole house with outside and status
//   Medium - no picture: one main number with its day, five tiles, what's on, today's cost (recommended)
//   Large  - plus a 24 h chart (crawl, basement, outside + forecast) and device run times
//   Lock screen (rectangular / circular / inline) - crawlspace and outside
//   CarPlay / whole house - add a small widget and type  car  in its Parameter box:
//     six dials (normal zone shaded, dot = now, red tick = danger line), what's on, and today's cost
// Data: status.json on the dashboard site, rebuilt a few minutes after every reading.
// Outside temperature is fetched live from Open-Meteo, falling back to the saved forecast.
// Setup: Scriptable -> + -> paste -> name "House Power". Add a Scriptable widget, long-press
// -> Edit Widget -> Script: House Power, When Interacting: Open URL (or Run Script).
// Press play once after pasting: that saves the day, dusk and night pictures on the phone.

const DATA_URL = "https://tfpleebo.github.io/Home_Report/status.json";
const PAGE = "https://tfpleebo.github.io/Home_Report/";
const LAT = 40.32, LON = -80.61;
const STALE_MIN = 150;        // reports come every 1.5-2 h
const PIPE_LINE = 40;         // crawlspace comfort line for the pipes

// ---------- look ----------
const THEMES = {
  ok:    { bg: ["#0B1D36", "#14395A"], accent: "#64D2FF" },
  watch: { bg: ["#2B1A05", "#5A3610"], accent: "#FF9F0A" },
  alert: { bg: ["#330A0A", "#6A1616"], accent: "#FF453A" },
  stale: { bg: ["#1C1C1E", "#3A3A3C"], accent: "#AEAEB2" },
};
// plain sky (top, horizon) over the ground, only used until the picture has loaded once
const SKY = {
  night: ["#0B1830", "#2B5282"], dusk: ["#232F5E", "#A65C55"], day: ["#1F64AB", "#4A8FCB"],
};
const EARTH = "#33281F";
// Where things are in the picture, in % of the phone picture. status.json can carry its own "look"
// when the picture changes, so a new house never needs a new script. A new id fetches new pictures.
const LOOK = {
  id: "1",
  bedroom: [31, 44.4, 1], main: [19.2, 57.6, 1], basement: [19.2, 75.2, 1], crawl: [62.9, 73.5, 0.88], fridge: [78.7, 58.1],   // x, y, size
  heater: [40.1, 50.5, 1.5],
  box: { bedroom: [27, 41, 73, 52.3], main: [13.4, 54.1, 56.8, 69.2], crawl: [61.9, 72.4, 86.6, 82.8], fridge: [73, 57.5, 84.4, 68.6] },
  small: [13.4, -3.5, "left"], wide: [11.35, -4.0],   // how much of the picture shows, where it starts, side for the words
};
const PLACE = { crawl: "#5AA9F5", base: "#2CC79F", main: "#FF8A4C" };   // same colour per place as the page
const WHITE = Color.white();
const DIM = new Color("#FFFFFF", 0.62);
const FAINT = new Color("#FFFFFF", 0.28);
const ON = { lamp: "#FFD60A", cable: "#FF9F0A", fan: "#30D158", heater: "#FF6B6B" };
const DEVICES = [   // name in status.json -> short label, symbol, colour when on
  ["Heat lamp", "Lamp", "lightbulb.fill", ON.lamp],
  ["Front cable", "Front", "bolt.fill", ON.cable],
  ["Rear cable", "Rear", "bolt.fill", ON.cable],
  ["Crawlspace fan", "Fan", "fan.fill", ON.fan],
  ["Bedroom heater", "Heater", "heater.vertical.fill", ON.heater],
];

// ---------- data ----------
async function getJSON(url, seconds) {
  try {
    const r = new Request(url);
    r.timeoutInterval = seconds;
    return await r.loadJSON();
  } catch (e) {
    return null;
  }
}

async function load() {
  const s = await getJSON(DATA_URL + "?t=" + Date.now(), 10);
  if (!s) return null;
  // device hours run up to the last reading; anything still on keeps counting until now (max 4 h)
  const sinceH = Math.max(0, Math.min(4, (Date.now() - new Date(s.asOf).getTime()) / 3600000));
  const sameDay = new Date().toDateString() === new Date(s.asOf).toDateString();
  let cost = 0;
  (s.devices || []).forEach((d) => {
    if (d.on === 1 && sameDay) d.hours += sinceH;
    d.cost = d.watts ? d.hours * d.watts / 1000 * (s.rate || 0.1892) : null;
    if (d.cost) cost += d.cost;
  });
  s.costToday = cost;
  const live = await getJSON("https://api.open-meteo.com/v1/forecast?latitude=" + LAT + "&longitude=" + LON +
    "&current=temperature_2m&temperature_unit=fahrenheit&timezone=America%2FNew_York", 6);
  if (live && live.current && typeof live.current.temperature_2m === "number") {
    s.outdoor = live.current.temperature_2m;
    s.outdoorLive = true;
  }
  return s;
}

const parse = (t) => new Date(t);
const minutesOld = (t) => Math.max(0, Math.round((Date.now() - parse(t).getTime()) / 60000));
const ageText = (m) => m < 60 ? m + "m ago" : Math.floor(m / 60) + "h " + (m % 60) + "m ago";
const fmt = (v, d) => (v === null || v === undefined) ? "--" : v.toFixed(d === undefined ? 1 : d);
const clock = (t) => {
  const d = parse(t);
  let h = d.getHours();
  const ap = h >= 12 ? "PM" : "AM";
  h = h % 12 || 12;
  return h + (d.getMinutes() ? ":" + String(d.getMinutes()).padStart(2, "0") : "") + " " + ap;
};

// change over ~2 hours for column `col` of the history rows
function trend(hist, col) {
  if (!hist || hist.length < 2) return null;
  const last = hist[hist.length - 1];
  if (last[col] === null) return null;
  const target = parse(last[0]).getTime() - 2 * 3600000;
  let best = null, gap = Infinity;
  for (const r of hist.slice(0, -1)) {
    const g = Math.abs(parse(r[0]).getTime() - target);
    if (g < gap && r[col] !== null) { gap = g; best = r; }
  }
  if (!best || gap > 2.5 * 3600000) return null;
  return last[col] - best[col];
}
const arrow = (d) => d === null ? "" : (Math.abs(d) < 0.3 ? "→" : (d > 0 ? "↑" : "↓"));

function crawlColor(v) {
  if (v === null || v === undefined) return DIM;
  if (v < PIPE_LINE) return new Color("#FF453A");
  if (v < 45) return new Color("#FF9F0A");
  return new Color("#64D2FF");
}

// ---------- drawing helpers ----------
function sym(stack, name, size, color) {
  const s = SFSymbol.named(name);
  if (!s) return null;
  s.applyFont(Font.semiboldSystemFont(size));
  const img = stack.addImage(s.image);
  img.imageSize = new Size(size + 2, size + 2);
  img.tintColor = color;
  return img;
}

function text(stack, str, size, color, weight) {
  const t = stack.addText(str);
  const fonts = {
    heavy: Font.heavyRoundedSystemFont, bold: Font.boldRoundedSystemFont,
    semi: Font.semiboldSystemFont, med: Font.mediumSystemFont, reg: Font.regularSystemFont,
  };
  t.font = (fonts[weight] || Font.regularSystemFont)(size);
  t.textColor = color || WHITE;
  t.lineLimit = 1;
  t.minimumScaleFactor = 0.6;
  return t;
}

function hstack(parent, spacing) {
  const s = parent.addStack();
  s.layoutHorizontally();
  s.centerAlignContent();
  if (spacing) s.spacing = spacing;
  return s;
}
function vstack(parent, spacing) {
  const s = parent.addStack();
  s.layoutVertically();
  s.topAlignContent();
  if (spacing) s.spacing = spacing;
  return s;
}

function dashed(dc, x0, x1, y, color, width) {
  dc.setFillColor(color);
  for (let x = x0; x < x1; x += 6) dc.fillRect(new Rect(x, y - width / 2, Math.min(3, x1 - x), width));
}

// Large widget chart: crawl, basement and outside over 24 h, outside forecast ahead, 40° line
function bigChart(s, w, h, accent) {
  const dc = new DrawContext();
  dc.size = new Size(w, h);
  dc.opaque = false;
  dc.respectScreenScale = true;
  const now = Date.now();
  const tonightT = s.tonight ? parse(s.tonight.at).getTime() : 0;
  const tStart = now - 24 * 3600000;
  const tEnd = Math.min(now + 20 * 3600000, Math.max(now + 12 * 3600000, tonightT + 2 * 3600000));
  const crawl = s.hist.filter((r) => r[1] !== null && parse(r[0]).getTime() >= tStart).map((r) => [parse(r[0]).getTime(), r[1]]);
  const base = s.hist.filter((r) => r[2] !== null && parse(r[0]).getTime() >= tStart).map((r) => [parse(r[0]).getTime(), r[2]]);
  const out = (s.outHours || []).map((r) => [parse(r[0]).getTime(), r[1]])
    .filter((p) => p[0] >= tStart && p[0] <= tEnd && p[1] !== null);
  const all = crawl.concat(base, out).map((p) => p[1]).concat([PIPE_LINE]);
  if (all.length < 3) return dc.getImage();
  const lo = Math.floor(Math.min(...all) / 5) * 5, hi = Math.ceil(Math.max(...all) / 5) * 5;
  const L = 24, R = w - 4, T = 6, B = h - 16;
  const X = (t) => L + (R - L) * (t - tStart) / (tEnd - tStart);
  const Y = (v) => T + (B - T) * (1 - (v - lo) / Math.max(1, hi - lo));
  dc.setFont(Font.mediumSystemFont(9));
  dc.setTextColor(DIM);
  for (let v = lo; v <= hi; v += (hi - lo > 30 ? 10 : 5)) {
    dc.setFillColor(new Color("#FFFFFF", 0.08));
    dc.fillRect(new Rect(L, Y(v), R - L, 1));
    dc.drawTextInRect(v + "°", new Rect(0, Y(v) - 6, L - 3, 12));
  }
  // night shading isn't needed; mark "now" and the times
  dc.setFillColor(new Color("#FFFFFF", 0.35));
  dc.fillRect(new Rect(X(now), T, 1, B - T));
  dc.setTextAlignedCenter();
  [[-24, "24h ago"], [-12, "-12h"], [0, "now"], [12, "+12h"]].forEach(([hh, label]) => {
    const t = now + hh * 3600000;
    if (t > tEnd) return;
    const x = X(t);
    dc.drawTextInRect(label, new Rect(Math.min(Math.max(x - 22, L - 6), w - 44), B + 3, 44, 12));
  });
  dc.setTextAlignedLeft();
  dashed(dc, L, R, Y(PIPE_LINE), new Color("#FF453A", 0.85), 1.5);
  const draw = (pts, color, width, dashedAfterNow) => {
    if (pts.length < 2) return;
    const past = pts.filter((p) => p[0] <= now), future = pts.filter((p) => p[0] >= now - 3600000);
    const stroke = (arr, c) => {
      if (arr.length < 2) return;
      const p = new Path();
      p.move(new Point(X(arr[0][0]), Y(arr[0][1])));
      arr.slice(1).forEach((q) => p.addLine(new Point(X(q[0]), Y(q[1]))));
      dc.addPath(p);
      dc.setStrokeColor(c);
      dc.setLineWidth(width);
      dc.strokePath();
    };
    stroke(dashedAfterNow ? past : pts, color);
    if (dashedAfterNow) {   // forecast: dotted
      dc.setFillColor(color);
      future.forEach((q) => dc.fillEllipse(new Rect(X(q[0]) - 1.2, Y(q[1]) - 1.2, 2.4, 2.4)));
    }
  };
  draw(out, new Color("#FFFFFF", 0.55), 1.6, true);
  draw(base, new Color(PLACE.base), 1.8, false);
  draw(crawl, new Color(accent), 2.4, false);
  if (crawl.length) {
    const p = crawl[crawl.length - 1];
    dc.setFillColor(WHITE);
    dc.fillEllipse(new Rect(X(p[0]) - 3, Y(p[1]) - 3, 6, 6));
  }
  if (s.tonight && s.tonight.crawlLow !== undefined && s.tonight.crawlLow !== null) {
    const t = parse(s.tonight.at).getTime();
    if (t <= tEnd) {
      dc.setStrokeColor(new Color(accent));
      dc.setLineWidth(1.5);
      dc.strokeEllipse(new Rect(X(t) - 4, Y(s.tonight.crawlLow) - 4, 8, 8));
    }
  }
  return dc.getImage();
}

// ---------- the house ----------
// night, dusk (within 40 minutes of sunrise or sunset) or day
function skyPhase() {
  const now = new Date(), rad = Math.PI / 180;
  const doy = Math.floor((now - new Date(now.getFullYear(), 0, 0)) / 86400000);
  const decl = -23.44 * Math.cos(2 * Math.PI / 365 * (doy + 10)) * rad, lat = LAT * rad;
  const half = Math.acos((Math.sin(-0.83 * rad) - Math.sin(lat) * Math.sin(decl)) / (Math.cos(lat) * Math.cos(decl))) / rad / 15;
  const noon = 12 - LON / 15 - now.getTimezoneOffset() / 60;
  const off = Math.abs(now.getHours() + now.getMinutes() / 60 - noon);
  return off > half + 0.67 ? "night" : off > half - 0.67 ? "dusk" : "day";
}

// The render, from the dashboard site. A copy is kept on the phone, so the house still shows
// when the network doesn't answer; it is fetched again once a week in case the picture changes.
// Inside a widget, loadImage() and readImage() can hand back a picture shrunk to 500 px, so the
// file is fetched and kept as plain data and only then turned into a picture.
async function housePhoto(phase, id) {
  const fm = FileManager.local();
  const file = (p) => fm.joinPath(fm.documentsDirectory(), "house-power-" + id + "-" + p + ".jpg");
  const saved = (p) => {
    try { return fm.fileExists(file(p)) ? Image.fromData(Data.fromFile(file(p))) : null; } catch (e) { return null; }
  };
  const fetched = async (p) => {
    try {
      const r = new Request(PAGE + "house-" + p + "-widget.jpg?v=" + id);
      r.timeoutInterval = 15;
      const data = await r.load();
      const img = r.response && r.response.statusCode === 200 ? Image.fromData(data) : null;
      if (!img) return null;
      try { fm.write(file(p), data); } catch (e) { /* still good for this run */ }
      return img;
    } catch (e) {
      return null;
    }
  };
  const others = ["day", "dusk", "night"].filter((p) => p !== phase);
  if (!config.runsInWidget) for (const p of others) if (!fm.fileExists(file(p))) await fetched(p);
  return saved(phase) || await fetched(phase) || saved(others[0]) || saved(others[1]);
}

// Widget sizes in points by screen height (Apple's table); the nearest screen wins.
function widgetSize(family) {
  const T = { 667: [148, 321, 324], 736: [157, 348, 357], 812: [155, 329, 345], 844: [158, 338, 354], 852: [158, 338, 354],
    874: [162, 344, 366], 896: [169, 360, 379], 912: [170, 364, 382], 926: [170, 364, 382], 932: [170, 364, 382], 956: [170, 364, 382] };
  const sc = Device.screenSize(), h = Math.max(sc.width, sc.height);
  const k = Object.keys(T).map(Number).reduce((a, b) => Math.abs(b - h) < Math.abs(a - h) ? b : a);
  const [sm, wide, tall] = T[k];
  if (family === "medium" && k === 874) return [349, 164];   // measured on the phone; the table runs small there
  return family === "small" ? [sm, sm] : family === "large" ? [wide, tall] : [wide, sm];
}

// The picture covers 40 x 17.6 "feet" of scene. A view says how many points one of those takes and
// where the house's centre line and the picture's top edge fall in the widget. Spots in the house
// are given in % of the middle 13.4 (the page's phone picture), the same numbers as the page's CSS.
const view = (unit, cx, top) => ({ unit, cx, top,
  x: (p) => cx + (p - 50) / 100 * 13.4 * unit, y: (p) => top + p / 100 * 17.6 * unit });

function glow(dc, x, y, r, color, strength) {
  for (let i = 9; i >= 1; i--) {
    const q = r * i / 9;
    dc.setFillColor(new Color(color, strength * (1 - i / 10) * 0.42));
    dc.fillEllipse(new Rect(x - q, y - q, 2 * q, 2 * q));
  }
}

// Background: the photo, what's on, a shade behind the words, and a wash when something is up.
// `solidFrom` (large widget) is where the picture gives way to the plain panel under it.
function backdrop(s, pic, W, H, v, o) {
  const dc = new DrawContext();
  dc.size = new Size(W, H);
  dc.opaque = true;
  dc.respectScreenScale = true;
  const on = (name) => (s.devices || []).some((d) => d.name === name && d.on === 1);
  const ground = v.y(70.4);
  if (pic) {
    dc.setFillColor(new Color("#0B0908"));
    dc.fillRect(new Rect(0, 0, W, H));
    dc.drawImageInRect(pic, new Rect(v.cx - 20 * v.unit, v.top, 40 * v.unit, 17.6 * v.unit));
  } else {
    const c = SKY[skyPhase()];
    dc.setFillColor(new Color(c[0]));
    dc.fillRect(new Rect(0, 0, W, ground));
    dc.setFillColor(new Color(EARTH));
    dc.fillRect(new Rect(0, ground, W, H - ground));
    dc.setFont(Font.mediumSystemFont(9));
    dc.setTextColor(new Color("#FFFFFF", 0.7));
    dc.setTextAlignedCenter();
    dc.drawTextInRect("Picture not loaded yet", new Rect(v.cx - 60, v.y(33), 120, 12));
  }
  const u = v.unit, look = s.look;
  if (on("Bedroom heater")) glow(dc, v.x(look.heater[0]), v.y(look.heater[1]), look.heater[2] * u, "#FF7A22", 1);
  if (on("Heat lamp")) {
    glow(dc, v.x(76), v.y(76), 1.25 * u, "#FF5526", 1.1);
    dc.setFillColor(new Color("#FFF1DC"));
    dc.fillEllipse(new Rect(v.x(76) - 0.14 * u, v.y(74.6) - 0.14 * u, 0.28 * u, 0.28 * u));
  }
  if (on("Front cable") || on("Rear cable")) {
    [[0.34, 0.25], [0.2, 0.5], [0.09, 1]].forEach(([t, a]) => {
      dc.setFillColor(new Color("#FFB340", a));
      dc.fillRect(new Rect(v.x(61.8), v.y(72.95) - t * u / 2, v.x(86.3) - v.x(61.8), t * u));
    });
  }
  if (on("Crawlspace fan")) {
    const x = v.x(80.66), y = v.y(79.83), r = 0.27 * u;
    dc.setFillColor(new Color("#DCEEFF", 0.22));
    dc.fillEllipse(new Rect(x - r, y - r, 2 * r, 2 * r));
    dc.setStrokeColor(new Color("#FFFFFF", 0.85));
    dc.setLineWidth(1);
    dc.strokeEllipse(new Rect(x - r, y - r, 2 * r, 2 * r));
  }
  // shade: from the left edge for the words beside the house, from the top for the small one
  const reach = Math.round(o.shade === "left" ? W * 0.5 : H * 0.36);
  for (let i = 0; i < reach; i += 2) {
    dc.setFillColor(new Color("#050A14", 0.62 * Math.pow(1 - i / reach, 1.4)));
    dc.fillRect(o.shade === "left" ? new Rect(i, 0, 2, H) : new Rect(0, i, W, 2));
  }
  const wash = o.stale ? ["#15181C", 0.58] : s.level === "alert" ? ["#C21A10", 0.28] : s.level === "watch" ? ["#D97A00", 0.20] : null;
  if (wash) {
    dc.setFillColor(new Color(wash[0], wash[1]));
    dc.fillRect(new Rect(0, 0, W, H));
  }
  if (o.solidFrom) {
    for (let i = 0; i < 14; i++) {
      dc.setFillColor(new Color(PANEL, (i + 1) / 14));
      dc.fillRect(new Rect(0, o.solidFrom - 14 + i, W, 1));
    }
    dc.setFillColor(new Color(PANEL));
    dc.fillRect(new Rect(0, o.solidFrom, W, H - o.solidFrom));
  }
  return dc.getImage();
}

// Words are drawn on their own clear layer: iOS drops widget backgrounds in tinted and clear
// modes, and this way every number is still there.
function layer(W, H) {
  const dc = new DrawContext();
  dc.size = new Size(W, H);
  dc.opaque = false;
  dc.respectScreenScale = true;
  const put = (str, x, y, size, o) => {
    const f = { light: Font.lightSystemFont, reg: Font.regularSystemFont, med: Font.mediumSystemFont, semi: Font.semiboldSystemFont, bold: Font.boldSystemFont }[(o && o.w) || "semi"];
    const w = (o && o.width) || 200;
    dc.setFont(f(size));
    if (o && o.center) dc.setTextAlignedCenter(); else if (o && o.right) dc.setTextAlignedRight(); else dc.setTextAlignedLeft();
    const left = o && o.center ? x - w / 2 : o && o.right ? x - w : x;
    const at = (dx, dy) => dc.drawTextInRect(str, new Rect(left + dx, y + dy, w, size * 1.35));
    if (!(o && o.flat)) {   // soft dark edge, so white holds up on any wall
      dc.setTextColor(new Color("#000000", 0.30));
      [[0.7, 0.7], [-0.7, 0.7], [0, 1.3], [0, -0.6]].forEach(([dx, dy]) => at(dx, dy));
    }
    dc.setTextColor((o && o.color) || WHITE);
    at(0, 0);
  };
  return { dc, put };
}

const AMBER = new Color("#FFC062");
const PANEL = "#14110F";

// every reading on the wall of its own room; `focus` (from pickHero) is ringed when it needs a look
function roomNumbers(L, s, v, size, focus) {
  const m = metrics(s);
  const pipesCold = s.crawl !== null && s.crawl < PIPE_LINE;
  const one = (key, px, py, color, scale) => {
    const sz = size * (scale || 1);
    const val = m[key].value, str = fmt(val) + (val === null || val === undefined ? "" : "°");
    L.put(str, v.x(px), v.y(py), sz, { color });
    const a = arrow(trend(s.hist, m[key].col));
    if (a && a !== "→") L.put(a, v.x(px) + str.length * sz * 0.56 + 1, v.y(py) + sz * 0.16, sz * 0.78, { w: "bold", color });
  };
  const lamp = (s.devices || []).some((d) => d.name === "Heat lamp" && d.on === 1);   // white reads best over its glow
  ["bedroom", "main", "basement", "crawl"].forEach((key) => {
    const [px, py, scale] = s.look[key];
    one(key, px, py, key === "crawl" && pipesCold && !lamp ? new Color("#FFB4AC") : null, scale);
  });
  L.put(fmt(s.fridge, 0) + (s.fridge === null || s.fridge === undefined ? "" : "°"), v.x(s.look.fridge[0]), v.y(s.look.fridge[1]), size * 0.76,
    { w: "bold", flat: true, center: true, width: 40, color: new Color(m.fridge.warn ? "#C21A10" : "#17202B") });
  const box = s.look.box[focus];
  if (box) {
    const p = new Path();
    p.addRoundedRect(new Rect(v.x(box[0]), v.y(box[1]), v.x(box[2]) - v.x(box[0]), v.y(box[3]) - v.y(box[1])), 2.5, 2.5);
    L.dc.addPath(p);
    L.dc.setStrokeColor(new Color(pipesCold && focus === "crawl" ? "#FF5A4E" : "#FFC062"));
    L.dc.setLineWidth(1.8);
    L.dc.strokePath();
  }
}

// ---------- what to show where ----------
// Each reading the widget knows: label, symbol, symbol colour, value, history column.
function metrics(s) {
  const fridgeBad = s.fridgeWarm !== undefined ? s.fridgeWarm : (s.fridge !== null && s.fridge > 40);
  return {
    outside: { label: "Outside", icon: s.outdoorLive ? "cloud.sun.fill" : "cloud.fill", tint: "#FFD60A", value: s.outdoor, digits: 0,
               sub: s.tonight ? "low " + fmt(s.tonight.low, 0) + "°" : "", col: null },
    main:    { label: "Main floor", short: "Main", icon: "house.fill", tint: "#64D2FF", value: s.main, col: 3, rh: s.mainRH },
    crawl:   { label: "Crawlspace", short: "Crawl", icon: "thermometer.snowflake", tint: "#64D2FF", value: s.crawl, col: 1,
               threshold: PIPE_LINE, rh: s.crawlRH, color: crawlColor(s.crawl) },
    basement:{ label: "Basement", icon: "stairs", tint: "#BF5AF2", value: s.basement, col: 2, rh: s.basementRH },
    fridge:  { label: "Fridge", icon: "refrigerator.fill", tint: fridgeBad ? "#FF453A" : "#5AC8FA", value: s.fridge, col: 4,
               threshold: 40, color: fridgeBad ? new Color("#FF453A") : null, warn: fridgeBad },
    bedroom: { label: "Bedroom", icon: "bed.double.fill", tint: "#FF9F0A", value: s.bedroom, col: 5 },
  };
}

// The big spot goes to whatever matters right now; the crawlspace only when it needs watching.
function pickHero(s, stale) {
  const on = (name) => (s.devices || []).some((d) => d.name === name && d.on === 1);
  const t = s.tonight || {};
  if (stale) return ["crawl", null];
  if (s.crawl !== null && s.crawl < 45) return ["crawl", s.crawl < PIPE_LINE ? "Below 40°" : "Under 45°"];
  if (s.fridgeWarm !== undefined ? s.fridgeWarm : (s.fridge !== null && s.fridge > 40)) return ["fridge", "Too warm"];
  if (t.crawlLow !== undefined && t.crawlLow !== null && t.crawlLow < 45) return ["crawl", "Cold night ahead"];
  if (t.low !== undefined && t.low !== null && t.low <= 25) return ["crawl", "Hard freeze tonight"];
  if (on("Heat lamp")) return ["crawl", "Lamp on"];
  if (on("Front cable") || on("Rear cable")) return ["crawl", "Cable on"];
  if (on("Bedroom heater") && s.bedroom !== null && s.bedroom !== undefined) return ["bedroom", "Heater on"];
  return ["main", null];
}

// ---------- CarPlay / whole-house ("car" in the widget's Parameter box) ----------
// Six temperatures in a grid, then what's switched on and today's cost. Turns orange when
// something you might have left on is running or a spot needs a look; red on an alert.
function carTheme(s, stale) {
  if (stale) return THEMES.stale;
  if (s.level === "alert") return THEMES.alert;
  const on = (name) => (s.devices || []).some((d) => d.name === name && d.on === 1);
  const busy = on("Heat lamp") || on("Front cable") || on("Rear cable") || on("Bedroom heater");
  return (s.level === "watch" || busy) ? THEMES.watch : THEMES.ok;
}

// ---- car dials: each spot gets a 270° dial over its own range ----
// Shaded arc = that spot's normal zone, dot = now, red tick = danger line. Edit the numbers to taste.
const DIALS = {
  main:     { label: "Main",   lo: 55, hi: 80, zone: [66, 72], color: "#FF9A5C" },
  bedroom:  { label: "Bed",    lo: 55, hi: 80, zone: [64, 72], color: "#FFC95E" },
  basement: { label: "Base",   lo: 50, hi: 75, zone: [58, 66], color: "#3FD6AC" },
  crawl:    { label: "Crawl",  lo: 30, hi: 65, zone: [45, 65], color: "#62B0FF", danger: 40, bad: "below" },
  fridge:   { label: "Fridge", lo: 30, hi: 50, zone: [33, 40], color: "#B9E3FF", danger: 40, bad: "above" },
  outside:  { label: "Out",    lo: 0,  hi: 90, zone: [32, 90], color: "#E3E8EE", danger: 32 },
};
const CAR_RED = "#FF6257", CAR_AMBER = "#FFB340", SOFT = new Color("#FFFFFF", 0.8);

// colour of the number: red past the danger line, amber outside the normal zone, otherwise white (null)
function dialAlarm(d, v) {
  if (d.danger !== undefined && (d.bad === "above" ? v > d.danger : v < d.danger)) return CAR_RED;
  return d.bad && (v < d.zone[0] || v > d.zone[1]) ? CAR_AMBER : null;
}

// one dial on the drawing L: zone, danger tick, dot for now, number, 2 h change, name
function drawDial(L, d, v, trend, cx, cy) {
  const R = 21.5, known = v !== null && v !== undefined, alarm = known ? dialAlarm(d, v) : null;
  const tone = alarm === CAR_RED ? CAR_RED : d.color;
  const ang = (t) => 135 + 270 * Math.max(0, Math.min(1, (t - d.lo) / (d.hi - d.lo)));
  const arc = (r, width, a0, a1, color) => {
    const p = new Path(), n = Math.max(2, Math.ceil(Math.abs(a1 - a0) / 3)), pts = [];
    for (let i = 0; i <= n; i++) {
      const a = (a0 + (a1 - a0) * i / n) * Math.PI / 180;
      pts.push(new Point(cx + r * Math.cos(a), cy + r * Math.sin(a)));
    }
    p.addLines(pts);
    L.dc.addPath(p);
    L.dc.setStrokeColor(color);
    L.dc.setLineWidth(width);
    L.dc.strokePath();
  };
  const dot = (r, color) => {
    const a = ang(v) * Math.PI / 180, x = cx + R * Math.cos(a), y = cy + R * Math.sin(a);
    L.dc.setFillColor(new Color(color));
    L.dc.fillEllipse(new Rect(x - r, y - r, 2 * r, 2 * r));
  };
  arc(R, 4.5, 135, 405, new Color("#FFFFFF", 0.17));
  arc(R, 4.5, ang(d.zone[0]), ang(d.zone[1]), new Color(tone, 0.7));
  if (known) dot(6.3, "#0B0D10");
  if (d.danger !== undefined) arc(R + 1, 9.5, ang(d.danger) - 3.2, ang(d.danger) + 3.2, new Color("#FF453A"));
  if (known) { dot(4.3, tone); dot(2.5, "#FFFFFF"); }
  const put = (str, x, y, size, w, color) => L.put(str, x, y, size, { w, center: true, width: 60, flat: true, color });
  const str = known ? Math.round(v) + "°" : "--", size = str.length > 3 ? 14 : 17;
  put(str, cx + (known ? 1.5 : 0), cy - 13 + (17 - size) * 0.6, size, "semi", alarm ? new Color(alarm) : WHITE);
  if (trend !== null && trend !== undefined) {
    const moving = Math.abs(trend) >= 0.5, wrongWay = moving && ((d.bad === "below" && trend < 0) || (d.bad === "above" && trend > 0));
    put(!moving ? "→" : (trend > 0 ? "↑" : "↓") + Math.abs(trend).toFixed(1), cx, cy + 6, 10.5, "bold",
      wrongWay ? new Color(CAR_AMBER) : moving ? new Color(d.color) : new Color("#FFFFFF", 0.6));
  }
  put(d.label, cx, cy + 19.4, 11, "semi", SOFT);
}

// change over roughly the last 2 hours for one spot (null if not enough data)
function carTrend(s, m, key) {
  const now = m[key].value;
  if (now === null || now === undefined) return null;
  let rows;
  if (key === "outside") rows = (s.outHours || []).filter((r) => parse(r[0]).getTime() <= Date.now()).map((r) => [r[0], r[1]]);
  else rows = (s.hist || []).map((r) => [r[0], r[m[key].col]]);
  rows = rows.filter((r) => r[1] !== null && r[1] !== undefined);
  if (!rows.length) return null;
  const target = Date.now() - 2 * 3600000;
  let best = null;
  for (const r of rows) { const t = parse(r[0]).getTime(); if (!best || Math.abs(t - target) < Math.abs(best[0] - target)) best = [t, r[1]]; }
  if (!best || Math.abs(best[0] - target) > 1.5 * 3600000) return null;
  return now - best[1];
}

function car(s, age, stale) {
  const theme = carTheme(s, stale), w = base(theme), m = metrics(s);
  const W = 154, H = 123, L = layer(W, H);
  w.setPadding(0, 0, 0, 0);
  ["main", "bedroom", "basement", "crawl", "fridge", "outside"].forEach((key, i) =>
    drawDial(L, DIALS[key], m[key].value, carTrend(s, m, key), 26 + (i % 3) * 51, 27 + Math.floor(i / 3) * 61));
  w.addSpacer();
  const across = hstack(w, 0);
  across.addSpacer();
  const tile = vstack(across, 0);
  across.addSpacer();
  w.addSpacer();
  tile.addImage(L.dc.getImage()).imageSize = new Size(W, H);
  // CarPlay drops the widget background, so the status colour also rides on this line
  const line = tile.addStack();
  line.size = new Size(W, 3);
  line.cornerRadius = 1.5;
  line.backgroundColor = theme === THEMES.ok ? new Color("#34D27B", 0.75) : new Color(theme.accent);
  tile.addSpacer(5);
  const bottom = hstack(tile, 2);
  bottom.size = new Size(W, 23);
  bottom.addSpacer(6);   // clear of the rounded corner
  const byName = {};
  (s.devices || []).forEach((d) => { byName[d.name] = d; });
  for (const [name, , icon, color] of DEVICES) {
    const on = byName[name] && byName[name].on === 1;
    const chip = hstack(bottom, 0);
    chip.size = new Size(17, 20);
    chip.cornerRadius = 5.5;
    chip.backgroundColor = on ? new Color(color) : new Color("#FFFFFF", 0.09);
    chip.addSpacer(3);
    sym(chip, icon, 9, on ? new Color("#0B0D10") : new Color("#FFFFFF", 0.42));
    chip.addSpacer(3);
  }
  bottom.addSpacer();
  const cost = vstack(bottom, 0);
  text(cost, stale ? Math.floor(age / 60) + "h old" : "$" + (s.costToday || 0).toFixed(2), 14, stale ? new Color(CAR_AMBER) : WHITE, "bold");
  text(cost, stale ? "reading" : "on today", 8.5, SOFT, "med");
  bottom.addSpacer(4);
  return w;
}

// ---------- widget families ----------
function base(theme) {
  const w = new ListWidget();
  w.url = PAGE;
  const g = new LinearGradient();
  g.colors = [new Color(theme.bg[0]), new Color(theme.bg[1])];
  g.locations = [0, 1];
  g.startPoint = new Point(0, 0);
  g.endPoint = new Point(1, 1);
  w.backgroundGradient = g;
  w.refreshAfterDate = new Date(Date.now() + 15 * 60000);
  return w;
}

// what needs a look, if anything (what's merely switched on is already lit in the picture)
function flagged(s, stale) {
  const [hero, reason] = pickHero(s, stale);
  const why = reason && !/ on$/.test(reason) ? reason : null;
  return [why ? hero : null, why];
}

function framed(img, layerImg, W, H) {
  const w = new ListWidget();
  w.url = PAGE;
  w.setPadding(0, 0, 0, 0);
  w.backgroundImage = img;
  w.refreshAfterDate = new Date(Date.now() + 15 * 60000);
  const words = w.addImage(layerImg);
  words.imageSize = new Size(W, H);
  return w;
}

const statusLine = (s, stale, why) => stale ? "No new reading" : (s.level !== "ok" ? s.message.replace("Crawlspace", "Crawl") : why || s.message);

function small(s, pic, age, stale) {
  const [W, H] = widgetSize("small");
  const [across, start, side] = s.look.small, unit = W / across, v = view(unit, W / 2, start * unit);
  const [focus, why] = flagged(s, stale);
  const L = layer(W, H), k = W / 158;
  const deg = fmt(s.outdoor, 0) + "°", low = lowText(s, true);
  if (side === "left") {
    L.put(deg, 12 * k, 8 * k, 27 * k, { w: "light" });
    L.put("outside", 13 * k, 39 * k, 9.5 * k, { w: "med" });
    if (low) L.put(low, W - 50 * k, 13 * k, 10.5 * k, { w: "semi", width: 48 * k });
  } else {   // the chimney has the left corner
    const tx = 68 * k + deg.length * 14 * k;
    L.put(deg, 64 * k, 4 * k, 25 * k, { w: "light" });
    L.put("outside", tx, 8 * k, 9.5 * k, { w: "med" });
    if (low) L.put(low, tx, 19.5 * k, 9.5 * k, { w: "med" });
  }
  roomNumbers(L, s, v, 11.5 * k, focus);
  const warn = stale || why || s.level !== "ok";
  L.put(warn ? statusLine(s, stale, why) : s.message + ", " + ageText(age), W / 2, H - 16 * k, 9.5 * k, { center: true, width: W - 14, color: warn ? AMBER : WHITE });
  return framed(backdrop(s, pic, W, H, v, { shade: "top", stale }), L.dc.getImage(), W, H);
}

// the forecast low, never above what it already is outside, and gone once its hour has passed
function lowText(s, short) {
  if (!s.tonight || s.tonight.low === null || s.tonight.low === undefined) return "";
  const mins = (parse(s.tonight.at).getTime() - Date.now()) / 60000;
  if (mins < -60) return "";
  if (mins < 45) return short ? "warming" : "Warming from here";
  const low = typeof s.outdoor === "number" ? Math.min(s.tonight.low, s.outdoor) : s.tonight.low;
  return short ? "low " + fmt(low, 0) + "°" : "Low " + fmt(low, 0) + "° at " + clock(s.tonight.at);
}

// large: the words beside the house, outside and tonight in the sky, status and what's on in the ground
function beside(L, s, v, age, stale, why, k) {
  const x = 15 * k, ground = v.y(70.4);
  L.put(fmt(s.outdoor, 0) + "°", x - 1, 11 * k, 42 * k, { w: "light" });
  L.put(s.outdoorLive ? "outside now" : "outside, by forecast", x, 60 * k, 11.5 * k, { w: "semi" });
  const low = lowText(s);
  if (low) L.put(low, x, 76 * k, 11 * k, { w: "med" });
  if (s.tonight && s.tonight.crawlLow !== undefined && s.tonight.crawlLow !== null) L.put("Crawl low ~" + fmt(s.tonight.crawlLow, 0) + "°", x, (low ? 90 : 76) * k, 11 * k, { w: "med" });
  const warn = stale || why || s.level !== "ok";
  const names = { "Heat lamp": "lamp", "Front cable": "front cable", "Rear cable": "rear cable", "Crawlspace fan": "fan", "Bedroom heater": "heater" };
  const on = (s.devices || []).filter((d) => d.on === 1).map((d) => names[d.name] || d.name);
  const list = on.length > 2 ? on.length + " plugs on" : on.length ? on.join(", ") + " on" : "nothing on";
  const said = statusLine(s, stale, why), roomy = said.length < 14;   // a long message takes the first line to itself
  const cost = s.costToday >= 0.005 && roomy ? ", $" + s.costToday.toFixed(2) + " today" : "";
  L.put(roomy ? said + ", " + ageText(age) : said, x, ground + 6 * k, 12 * k, { color: warn ? AMBER : WHITE, width: 156 * k });
  L.put(list.charAt(0).toUpperCase() + list.slice(1) + (roomy ? cost : ", " + ageText(age)), x, ground + 21.5 * k, 10.5 * k, { w: "med", width: 156 * k });
}

// Medium: made to be read at a glance, so whole degrees, large, on a plain dark background.
// The big spot is the main floor unless pickHero says something else needs watching.
const CELLS = [["outside", "Outside"], ["crawl", "Crawl"], ["main", "Main floor"], ["basement", "Basement"], ["fridge", "Fridge"], ["bedroom", "Bedroom"]];

function box(L, x, y, w, h, r, color) {
  const p = new Path();
  p.addRoundedRect(new Rect(x, y, w, h), r, r);
  L.dc.addPath(p);
  L.dc.setFillColor(color);
  L.dc.fillPath();
}

// red or amber behind a reading that needs a look, else null
function alarmColor(m, key) {
  const v = m[key].value;
  if (v === null || v === undefined) return null;
  if (key === "fridge" ? m.fridge.warn : key === "crawl" && v < PIPE_LINE) return new Color("#D92D20");
  return key === "crawl" && v < 45 ? new Color("#B26200") : null;
}

// a whole-degree number with its 2-hour arrow
function degrees(L, s, m, key, x, y, size, old, plain) {
  const v = m[key].value, none = v === null || v === undefined;
  const str = none ? "--" : Math.round(v) + "°";
  const sz = str.length > 3 ? size * 0.8 : size;
  L.put(str, x - size * 0.04, y + (size - sz) * 0.9, sz, { flat: true, color: old ? new Color("#FFFFFF", 0.6) : WHITE });
  const t = key === "outside" ? carTrend(s, m, key) : trend(s.hist, m[key].col);
  if (none || old || t === null || Math.abs(t) < (key === "outside" ? 0.5 : 0.3)) return;
  const a = Math.max(14, size * 0.36);
  L.put(arrow(t), x + ((str.length - 1) * 0.63 + 0.43) * sz, y + size * 0.42, a, { w: "bold", flat: true, color: plain ? WHITE : new Color(DIALS[key].color) });
}

// the last 24 hours of one reading
function dayLine(L, hist, col, x, y, w, h, color) {
  const pts = (hist || []).filter((r) => r[col] !== null && r[col] !== undefined).map((r) => [parse(r[0]).getTime(), r[col]]);
  if (pts.length < 2) return;
  const t0 = pts[0][0], t1 = pts[pts.length - 1][0], v = pts.map((p) => p[1]);
  const mid = (Math.max(...v) + Math.min(...v)) / 2, span = Math.max(2, Math.max(...v) - Math.min(...v));
  const at = (p) => new Point(x + (w - 4) * (p[0] - t0) / Math.max(1, t1 - t0), y + h / 2 - (p[1] - mid) / span * h);
  const line = new Path();
  line.move(at(pts[0]));
  pts.slice(1).forEach((p) => line.addLine(at(p)));
  L.dc.addPath(line);
  L.dc.setStrokeColor(color);
  L.dc.setLineWidth(2.2);
  L.dc.strokePath();
  const end = at(pts[pts.length - 1]);
  L.dc.setFillColor(WHITE);
  L.dc.fillEllipse(new Rect(end.x - 3, end.y - 3, 6, 6));
}

function medium(s, age, stale) {
  const [full, H] = widgetSize("medium"), k = H / 165, m = metrics(s);
  // Scriptable keeps 8 points free after a row; anything wider gets pushed off the left side
  const W = full - 8, edge = 12 * k, right = full - edge, left = 19 * k;
  const hero = pickHero(s, stale)[0], why = flagged(s, stale)[1];
  const old = (key) => stale && key !== "outside";   // outside is fetched live
  const low = lowText(s, true), soon = /^low/.test(low), crawlLow = s.tonight ? s.tonight.crawlLow : null;
  const lows = { outside: soon && low !== "low " + fmt(s.outdoor, 0) + "°" ? low : "", crawl: soon && crawlLow !== null && crawlLow !== undefined ? "low ~" + fmt(crawlLow, 0) + "°" : "" };
  const others = CELLS.filter(([key]) => key !== hero);

  const w = base({ bg: ["#0A1422", "#0F2036"] });
  w.setPadding(0, 0, 0, 0);

  // the big spot, top left
  const L = layer(W, 117 * k), tile = new Color("#FFFFFF", 0.09);
  const tw = 98 * k, th = 50.5 * k, gap = 5 * k, y0 = 7 * k, bottom = y0 + 2 * th + gap;
  const pw = right - 2 * (tw + gap) - edge, hw = pw - 13 * k, split = 68 * k;
  const alarm = alarmColor(m, hero), tint = new Color(DIALS[hero].color), rh = m[hero].rh;
  box(L, edge, y0, pw, split, 11 * k, alarm || tile);
  L.put(CELLS.find(([key]) => key === hero)[1], left, 10 * k, 12.5 * k, { flat: true, color: alarm ? WHITE : tint });
  if (lows[hero]) L.put(lows[hero], left + hw, 11 * k, 11.5 * k, { flat: true, right: true, width: 70 * k, color: alarm ? WHITE : SOFT });
  else if (rh !== null && rh !== undefined) L.put(fmt(rh, 0) + "% RH", left + hw, 12 * k, 10 * k, { flat: true, right: true, width: 60 * k, color: SOFT });
  degrees(L, s, m, hero, left, 19 * k, 42 * k, old(hero), alarm);
  if (hero !== "outside") dayLine(L, s.hist, m[hero].col, left, 65.5 * k, hw - 2 * k, 5.5 * k, alarm ? WHITE : tint);

  // under it a wide tile, name and number side by side (the bedroom, unless that is the big spot)
  const [wide, wideName] = others[4], wy = y0 + split + gap, wh = bottom - wy, wideBad = alarmColor(m, wide);
  box(L, edge, wy, pw, wh, 11 * k, wideBad || tile);
  L.put(wideName, left, wy + wh / 2 - 7.5 * k, 11.5 * k, { flat: true, color: wideBad ? WHITE : new Color(DIALS[wide].color) });
  degrees(L, s, m, wide, left + 55 * k, wy + wh / 2 - 17 * k, 27 * k, old(wide), wideBad);

  // four tiles
  others.slice(0, 4).forEach(([key, name], i) => {
    const x = right - 2 * tw - gap + (i % 2) * (tw + gap), y = y0 + Math.floor(i / 2) * (th + gap), bad = alarmColor(m, key);
    box(L, x, y, tw, th, 11 * k, bad || tile);
    L.put(name, x + 8 * k, y + 4 * k, 11.5 * k, { flat: true, color: bad ? WHITE : new Color(DIALS[key].color) });
    if (lows[key]) L.put(lows[key], x + tw - 6 * k, y + 4.5 * k, 10.5 * k, { flat: true, right: true, width: 60 * k, color: bad ? WHITE : SOFT });
    degrees(L, s, m, key, x + 8 * k, y + 14.5 * k, 31 * k, old(key), bad);
  });
  w.addImage(L.dc.getImage()).imageSize = new Size(W, 117 * k);

  // what's on: the CarPlay icons, with a name beside the ones that are on while there's room
  const row = hstack(w, 0);
  row.size = new Size(W, 24 * k);
  row.addSpacer(edge);
  const named = (s.devices || []).filter((d) => d.on === 1).length <= 3;
  DEVICES.forEach(([name, short, icon, color]) => {
    const on = (s.devices || []).some((d) => d.name === name && d.on === 1);
    const chip = hstack(row, 3 * k);
    chip.size = new Size(0, 21 * k);   // as wide as it needs: a fixed width cut the names off
    chip.setPadding(0, 6.5 * k, 0, 6.5 * k);
    chip.cornerRadius = 7 * k;
    chip.backgroundColor = on ? new Color(color) : new Color("#FFFFFF", 0.09);
    const ink = on ? new Color("#0B0D10") : new Color("#FFFFFF", 0.42);
    sym(chip, icon, 11 * k, ink);
    if (on && named) text(chip, short, 11 * k, ink, "semi");
    row.addSpacer(4 * k);
  });
  row.addSpacer();
  text(row, "$" + (s.costToday || 0).toFixed(2), 13 * k, WHITE, "semi");
  row.addSpacer(W - right + 3 * k);

  const foot = layer(W, 19 * k), warn = stale || why || s.level !== "ok";
  const said = statusLine(s, stale, why).replace("°F", "°").replace(" twice", "");
  foot.dc.setFillColor(new Color(!warn ? "#34D27B" : s.level === "alert" && !stale ? CAR_RED : CAR_AMBER));
  foot.dc.fillEllipse(new Rect(edge + 4 * k, 5 * k, 7.5 * k, 7.5 * k));
  foot.put(said, edge + 16 * k, 0.5 * k, 12 * k, { flat: true, width: 200 * k });
  foot.put(ageText(age), right - 3 * k, 0.5 * k, 12 * k, { flat: true, right: true, width: 110 * k, color: stale ? new Color(CAR_AMBER) : SOFT });
  w.addImage(foot.dc.getImage()).imageSize = new Size(W, 19 * k);
  return w;
}

function large(s, pic, age, stale) {
  const [W, H] = widgetSize("large");
  const k = W / 338, top = Math.round(166 * k), unit = 158 * k / s.look.wide[0], v = view(unit, W - 6.15 * unit, (s.look.wide[1] + 0.25) * unit);
  const [focus, why] = flagged(s, stale);
  const L = layer(W, top);
  beside(L, s, v, age, stale, why, k);
  roomNumbers(L, s, v, 13.5 * k, focus);
  const w = framed(backdrop(s, pic, W, H, v, { shade: "left", stale, solidFrom: top }), L.dc.getImage(), W, top);

  const body = vstack(w);
  body.setPadding(8, 15, 0, 15);
  const legend = hstack(body, 10);
  [["Crawl", PLACE.crawl], ["Basement", PLACE.base], ["Outside", "#FFFFFF"], ["40° pipe line", "#FF6B60"]].forEach(([n, c]) => {
    const l = hstack(legend, 3);
    const d = l.addText("●");
    d.font = Font.systemFont(7);
    d.textColor = new Color(c, n === "Outside" ? 0.6 : 1);
    text(l, n, 10, new Color("#FFFFFF", 0.8), "med");
  });
  legend.addSpacer();
  body.addSpacer(4);
  const cw = W - 32, ch = H - top - 90;
  const chart = body.addImage(bigChart(s, cw, ch, PLACE.crawl));
  chart.imageSize = new Size(cw, ch);
  body.addSpacer(6);
  const list = vstack(body, 4);
  const shown = (s.devices || []).filter((d) => d.on === 1 || d.hours > 0);
  if (!shown.length) text(list, "Nothing switched on today", 11, DIM, "med");
  shown.slice(0, 3).forEach((d) => {
    const def = DEVICES.find((x) => x[0] === d.name) || [d.name, d.name, "power", "#FFFFFF"];
    const r = hstack(list, 6);
    sym(r, def[2], 11, d.on === 1 ? new Color("#FFC44D") : FAINT);
    text(r, d.name, 12, WHITE, "semi");
    text(r, d.on === 1 ? (d.onSince ? "since " + (parse(d.onSince).toDateString() === new Date().toDateString() ? clock(d.onSince) : parse(d.onSince).toLocaleDateString("en-US", { month: "short", day: "numeric" })) : "on") : "off now", 11, DIM, "med");
    r.addSpacer();
    text(r, d.hours.toFixed(1) + " h" + (d.cost !== null ? ", $" + d.cost.toFixed(2) : ""), 11, WHITE, "med");
  });
  w.addSpacer();
  return w;
}

function lockRect(s, age, stale) {
  const w = new ListWidget();
  w.url = PAGE;
  const [hero] = pickHero(s, stale);
  const m = metrics(s)[hero];
  const a = hstack(w, 4);
  sym(a, m.icon, 11, WHITE);
  text(a, (m.short || m.label) + " " + fmt(m.value) + "°", 14, WHITE, "bold");
  a.addSpacer();
  text(w, "Out " + fmt(s.outdoor, 0) + "° · " + (hero === "crawl" ? "Main " + fmt(s.main, 0) : "Crawl " + fmt(s.crawl, 0)) + "°", 12, WHITE, "med");
  text(w, (stale ? "No new reading" : (s.level === "ok" ? "Fridge " + fmt(s.fridge, 0) + "°" : s.message)) + " · " + ageText(age), 11, WHITE, "reg");
  return w;
}
function lockCircle(s) {
  const w = new ListWidget();
  w.url = PAGE;
  w.addSpacer();
  const t = text(w, fmt(s.crawl, 0) + "°", 20, WHITE, "heavy");
  t.centerAlignText();
  const l = text(w, "crawl", 9, WHITE, "med");
  l.centerAlignText();
  w.addSpacer();
  return w;
}
function lockInline(s) {
  const w = new ListWidget();
  text(w, "Crawl " + fmt(s.crawl) + "° · Out " + fmt(s.outdoor, 0) + "°", 12, WHITE, "med");
  return w;
}

function failed(family) {
  const w = base(THEMES.stale);
  w.setPadding(12, 14, 12, 14);
  text(w, "House Power", 12, DIM, "semi");
  w.addSpacer(4);
  text(w, "Couldn't load", 16, WHITE, "bold");
  text(w, "Will retry in 15 minutes", 11, DIM, "med");
  w.refreshAfterDate = new Date(Date.now() + 15 * 60000);
  return w;
}

async function build(family) {
  const s = await load();
  if (!s || !s.asOf) return failed(family);
  const age = minutesOld(s.asOf);
  const stale = age > STALE_MIN;
  const theme = THEMES[stale ? "stale" : s.level] || THEMES.ok;
  const param = String((typeof args !== "undefined" && args.widgetParameter) || "").trim().toLowerCase();
  if (param === "car" && !family.startsWith("accessory")) return car(s, age, stale);
  if (family === "accessoryRectangular") return lockRect(s, age, stale);
  if (family === "accessoryCircular") return lockCircle(s);
  if (family === "accessoryInline") return lockInline(s);
  if (family === "medium") return medium(s, age, stale);
  s.look = Object.assign({}, LOOK, s.look || {});
  const pic = await housePhoto(skyPhase(), s.look.id);
  return family === "small" ? small(s, pic, age, stale) : large(s, pic, age, stale);
}

const family = config.widgetFamily || "medium";
const widget = await build(family);
if (config.runsInWidget) {
  Script.setWidget(widget);
} else if (family === "large") {
  await widget.presentLarge();
} else {
  await widget.presentMedium();
}
Script.complete();
