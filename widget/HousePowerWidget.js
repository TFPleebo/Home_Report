// Variables used by Scriptable.
// These must be at the very top of the file. Do not edit.
// icon-color: light-brown; icon-glyph: sf:wand.and.stars;
// House Power widget for Scriptable (iOS) - v3
// The house from the dashboard, cut open: each reading sits in its own room, coloured by
// temperature, with a 2-hour trend arrow. The sky follows sunrise and sunset, and turns
// orange when something needs a look, red on an alert, grey when readings stop.
//   Small  - the reading that matters most right now, its 24 h line, outside, status
//   Medium - the house, outside and tonight, what's on (recommended)
//   Large  - plus a 24 h chart (crawl, basement, outside + forecast) and device run times
//   Lock screen (rectangular / circular / inline) - crawlspace and outside
//   CarPlay / whole house - add a small widget and type  car  in its Parameter box:
//     six dials (normal zone shaded, dot = now, red tick = danger line), what's on, and today's cost
// Data: status.json on the dashboard site, rebuilt a few minutes after every reading.
// Outside temperature is fetched live from Open-Meteo, falling back to the saved forecast.
// Setup: Scriptable -> + -> paste -> name "House Power". Add a Scriptable widget, long-press
// -> Edit Widget -> Script: House Power, When Interacting: Open URL (or Run Script).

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
// sky (top, horizon) over the ground, for the small, medium and large widgets
const SKY = {
  night: ["#0B1830", "#2B5282"], dusk: ["#232F5E", "#A65C55"], day: ["#1F64AB", "#4A8FCB"],
  watch: ["#6B3A08", "#B8690F"], alert: ["#7A1512", "#B82A22"], stale: ["#33373D", "#5B6068"],
};
const EARTH = "#33281F";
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

// 24 h sparkline of one history column, with a threshold line (e.g. 40°) when it's in view
function sparkline(hist, col, w, h, accent, threshold) {
  const pts = hist.filter((r) => r[col] !== null && r[col] !== undefined).map((r) => [parse(r[0]).getTime(), r[col]]);
  const dc = new DrawContext();
  dc.size = new Size(w, h);
  dc.opaque = false;
  dc.respectScreenScale = true;
  if (pts.length < 2) return dc.getImage();
  const t0 = pts[0][0], t1 = pts[pts.length - 1][0];
  let lo = Math.min(...pts.map((p) => p[1])), hi = Math.max(...pts.map((p) => p[1]));
  const showLine = threshold !== null && threshold !== undefined && Math.abs(lo - threshold) < 6;
  if (showLine) { lo = Math.min(lo, threshold - 0.5); hi = Math.max(hi, threshold + 0.5); }
  if (hi - lo < 2) { const m = (hi + lo) / 2; lo = m - 1; hi = m + 1; }
  const X = (t) => 2 + (w - 6) * (t - t0) / Math.max(1, t1 - t0);
  const Y = (v) => 3 + (h - 6) * (1 - (v - lo) / (hi - lo));
  const area = new Path();
  area.move(new Point(X(t0), h));
  pts.forEach((p) => area.addLine(new Point(X(p[0]), Y(p[1]))));
  area.addLine(new Point(X(t1), h));
  area.closeSubpath();
  dc.addPath(area);
  dc.setFillColor(new Color(accent, 0.18));
  dc.fillPath();
  if (showLine) dashed(dc, 0, w, Y(threshold), new Color("#FF453A", 0.8), 1.5);
  const line = new Path();
  line.move(new Point(X(pts[0][0]), Y(pts[0][1])));
  pts.slice(1).forEach((p) => line.addLine(new Point(X(p[0]), Y(p[1]))));
  dc.addPath(line);
  dc.setStrokeColor(new Color(accent));
  dc.setLineWidth(2.2);
  dc.strokePath();
  const lx = X(t1), ly = Y(pts[pts.length - 1][1]);
  dc.setFillColor(WHITE);
  dc.fillEllipse(new Rect(lx - 3, ly - 3, 6, 6));
  return dc.getImage();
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
  const crawl = s.hist.filter((r) => r[1] !== null).map((r) => [parse(r[0]).getTime(), r[1]]);
  const base = s.hist.filter((r) => r[2] !== null).map((r) => [parse(r[0]).getTime(), r[2]]);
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
// room colour from temperature: blue = cold, green = cool, amber = warm (same scale as the page)
function roomColor(t) {
  const S = [[32, 36, 89, 160], [45, 38, 106, 158], [54, 38, 112, 134], [60, 62, 114, 88], [64, 122, 104, 44], [68, 150, 91, 30], [76, 168, 64, 28]];
  let c = [84, 92, 102];
  if (t !== null && t !== undefined) {
    const v = Math.max(32, Math.min(76, t));
    for (let i = 1; i < S.length; i++) if (v <= S[i][0]) {
      const p = (v - S[i - 1][0]) / (S[i][0] - S[i - 1][0]);
      c = [1, 2, 3].map((k) => S[i - 1][k] + p * (S[i][k] - S[i - 1][k]));
      break;
    }
  }
  return new Color("#" + c.map((x) => Math.round(x).toString(16).padStart(2, "0")).join(""));
}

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

// sky down to the horizon (0-1 from the top), then solid ground
function scenery(s, stale, horizon) {
  const c = SKY[stale ? "stale" : s.level === "alert" ? "alert" : s.level === "watch" ? "watch" : skyPhase()];
  const g = new LinearGradient();
  g.colors = [new Color(c[0]), new Color(c[1]), new Color(EARTH), new Color(EARTH)];
  g.locations = [0, horizon, horizon + 0.001, 1];
  g.startPoint = new Point(0, 0);
  g.endPoint = new Point(0, 1);
  return g;
}

const HOUSE_W = 162, HOUSE_H = 134, GROUND = 82;   // ground line, measured from the image's top

// The cutaway. `focus` (from pickHero) gets a bright outline when there's a reason to look at it.
function houseImage(s, focus) {
  const dc = new DrawContext();
  dc.size = new Size(HOUSE_W, HOUSE_H);
  dc.opaque = false;
  dc.respectScreenScale = true;
  const on = (name) => (s.devices || []).some((d) => d.name === name && d.on === 1);
  const m = metrics(s);
  const rect = (x, y, w, h, c) => { dc.setFillColor(c); dc.fillRect(new Rect(x, y, w, h)); };
  const poly = (pts, c) => {
    const p = new Path();
    p.move(new Point(pts[0][0], pts[0][1]));
    pts.slice(1).forEach((q) => p.addLine(new Point(q[0], q[1])));
    p.closeSubpath();
    dc.addPath(p);
    dc.setFillColor(c);
    dc.fillPath();
  };
  const outline = (pts) => {
    const p = new Path();
    p.move(new Point(pts[0][0], pts[0][1]));
    pts.slice(1).forEach((q) => p.addLine(new Point(q[0], q[1])));
    p.closeSubpath();
    dc.addPath(p);
    dc.setStrokeColor(new Color("#FFD27A"));
    dc.setLineWidth(2);
    dc.strokePath();
  };
  const box = (x, y, w, h) => [[x, y], [x + w, y], [x + w, y + h], [x, y + h]];
  const roomText = (x, y, key, name) => {
    const v = m[key].value;
    dc.setTextAlignedLeft();
    dc.setTextColor(new Color("#FFFFFF", 0.9));
    dc.setFont(Font.semiboldSystemFont(9));
    dc.drawTextInRect(name, new Rect(x, y, 60, 12));
    dc.setTextColor(WHITE);
    const tight = key === "crawl";
    dc.setFont(Font.boldRoundedSystemFont(tight ? 15 : 16));
    const str = fmt(v) + (v === null || v === undefined ? "" : "°");
    dc.drawTextInRect(str, new Rect(x, y + 10, 60, 20));
    const a = arrow(trend(s.hist, m[key].col));
    if (a && a !== "→") {   // steady rooms show no arrow
      dc.setFont(Font.boldSystemFont(10));
      dc.drawTextInRect(a, new Rect(x + (tight ? 38 : 42), y + 14, 12, 14));
    }
  };

  const brick = new Color("#8C4A38"), roof = new Color("#171D26"), trim = new Color("#D8D3C8"), wall = new Color("#B9B5AB"), block = new Color("#85868A");
  rect(119, 1, 11, 18, brick);
  rect(117, 0, 15, 3, trim);
  poly([[2, 44], [31, 6], [131, 6], [160, 44]], roof);
  const attic = [[36, 11], [126, 11], [148, 42], [14, 42]];
  poly(attic, roomColor(s.bedroom));
  rect(0, 42, 162, 4, trim);
  rect(8, 46, 146, 36, wall);
  rect(12, 49, 138, 31, roomColor(s.main));
  rect(8, 82, 86, 51, block);
  rect(12, 83, 79, 46, roomColor(s.basement));
  poly([[91, 83], [91, 129], [67, 129], [67, 121], [73, 121], [73, 113], [79, 113], [79, 105], [85, 105], [85, 83]], new Color("#000000", 0.17));
  rect(94, 82, 60, 47, block);
  const pipesCold = s.crawl !== null && s.crawl < PIPE_LINE;
  rect(97, 83, 53, 42, pipesCold ? new Color("#B3261E") : roomColor(s.crawl));
  const cable = on("Front cable") || on("Rear cable");
  rect(97, 85, 53, cable ? 3 : 2, new Color(cable ? "#FFC44D" : "#D98A54"));   // the pipes

  // fridge
  const f = new Path();
  f.addRoundedRect(new Rect(110, 51, 36, 29), 3, 3);
  dc.addPath(f);
  dc.setFillColor(new Color(m.fridge.warn ? "#FFC9C3" : "#EDF1F4"));
  dc.fillPath();
  rect(110, 60, 36, 1, new Color("#9AA5B0"));
  dc.setTextAlignedCenter();
  dc.setTextColor(new Color(m.fridge.warn ? "#A3170F" : "#17202B"));
  dc.setFont(Font.semiboldSystemFont(7));
  dc.drawTextInRect("Fridge", new Rect(110, 51.5, 36, 9));
  dc.setFont(Font.boldRoundedSystemFont(12));
  dc.drawTextInRect(fmt(s.fridge) + (s.fridge === null ? "" : "°"), new Rect(108, 63, 40, 16));

  roomText(38, 12, "bedroom", "Bedroom");
  roomText(17, 50, "main", "Main");
  roomText(17, 88, "basement", "Basement");
  roomText(101, 89, "crawl", "Crawl");

  // what's on, drawn where it is
  if (on("Bedroom heater")) {
    dc.setFillColor(new Color("#FFB23E", 0.35));
    dc.fillEllipse(new Rect(110, 19, 21, 21));
    [115, 119, 123, 127].forEach((x) => rect(x - 1, 24, 1.6, 11, new Color("#FFD58A")));
    [26, 32].forEach((y) => rect(112.5, y, 16, 1.6, new Color("#FFD58A")));
  }
  if (on("Crawlspace fan")) {
    dc.setFillColor(WHITE);
    const cx = 142.5, cy = 95.5;
    [[-1.8, -5, 3.6, 5], [0, -1.8, 5, 3.6], [-1.8, 0, 3.6, 5], [-5, -1.8, 5, 3.6]].forEach(([x, y, w, h]) => dc.fillEllipse(new Rect(cx + x, cy + y, w, h)));
  }
  if (on("Heat lamp")) {
    dc.setFillColor(new Color("#FFB23E", 0.35));
    dc.fillEllipse(new Rect(124.5, 89, 13, 13));
    dc.setFillColor(new Color("#FFE08A"));
    dc.fillEllipse(new Rect(128, 91, 6, 6));
    rect(129.4, 96.6, 3.2, 2.6, new Color("#FFE08A"));
  }
  if (focus) outline({ bedroom: attic, main: box(12, 49, 138, 31), crawl: box(97, 83, 53, 42), fridge: box(110, 51, 36, 29) }[focus] || attic);
  return dc.getImage();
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

function heroBlock(parent, s, key, reason, theme, width, sparkH) {
  const m = metrics(s)[key];
  const col = vstack(parent, 2);
  col.size = new Size(width, 0);
  const head = hstack(col, 4);
  sym(head, m.icon, 10, DIM);
  text(head, m.label, 12, WHITE, "semi");
  head.addSpacer();
  const big = hstack(col, 2);
  big.bottomAlignContent();
  text(big, fmt(m.value), 34, WHITE, "heavy");
  const unit = vstack(big);
  text(unit, "°F", 13, DIM, "bold");
  unit.addSpacer(5);
  big.addSpacer();
  const accent = "#FFFFFF";   // reads on every sky, orange and red included
  const img = col.addImage(sparkline(s.hist || [], m.col, width, sparkH, accent, m.threshold));
  img.imageSize = new Size(width, sparkH);
  const cap = hstack(col, 3);
  const d = trend(s.hist, m.col);
  const lead = d === null ? "" : arrow(d) + fmt(Math.abs(d)) + "° 2h";
  let tail = "";
  if (reason) tail = reason;
  else if (key === "crawl" && m.value !== null) {
    const margin = m.value - PIPE_LINE;
    tail = fmt(Math.abs(margin)) + (margin >= 0 ? "° above 40" : "° BELOW 40");
  } else if (m.rh !== undefined && m.rh !== null) tail = fmt(m.rh, 0) + "% humidity";
  const capColor = new Color(reason ? "#FFE1B0" : "#FFFFFF");
  text(cap, [lead, tail].filter(Boolean).join(" · "), 10, capColor, "semi");
  cap.addSpacer();
  return col;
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
  main:     { label: "Main",   lo: 55, hi: 80, zone: [66, 72], color: "#64D2FF" },
  bedroom:  { label: "Bed",    lo: 55, hi: 80, zone: [64, 72], color: "#FF9F0A" },
  basement: { label: "Base",   lo: 50, hi: 75, zone: [58, 66], color: "#BF5AF2" },
  crawl:    { label: "Crawl",  lo: 30, hi: 65, zone: [45, 65], color: "#64D2FF", danger: 40, bad: "below" },
  fridge:   { label: "Fridge", lo: 30, hi: 50, zone: [33, 40], color: "#5AC8FA", danger: 40, bad: "above" },
  outside:  { label: "Out",    lo: 0,  hi: 90, zone: [32, 90], color: "#FFD60A", danger: 32 },
};

function dialImage(v, d, W, H, trend) {
  const dc = new DrawContext();
  dc.size = new Size(W, H);
  dc.opaque = false;
  dc.respectScreenScale = true;
  const cx = W / 2, cy = 21, R = 17, A0 = 135, SPAN = 270;
  const ang = (t) => A0 + SPAN * Math.max(0, Math.min(1, (t - d.lo) / (d.hi - d.lo)));
  const pt = (a, r) => new Point(cx + r * Math.cos(a * Math.PI / 180), cy + r * Math.sin(a * Math.PI / 180));
  const stroke = (a1, a2, color, width) => {
    const path = new Path();
    const n = Math.max(2, Math.ceil(Math.abs(a2 - a1) / 4));
    const pts = [];
    for (let i = 0; i <= n; i++) pts.push(pt(a1 + (a2 - a1) * i / n, R));
    path.addLines(pts);
    dc.addPath(path);
    dc.setStrokeColor(color);
    dc.setLineWidth(width);
    dc.strokePath();
  };
  stroke(A0, A0 + SPAN, new Color("#FFFFFF", 0.16), 3.5);                       // track
  stroke(ang(d.zone[0]), ang(d.zone[1]), new Color(d.color, 0.55), 3.5);         // normal zone
  if (d.danger !== undefined) {                                                  // danger tick
    const a = ang(d.danger), p1 = pt(a, R - 3), p2 = pt(a, R + 5);
    const tk = new Path();
    tk.move(p1);
    tk.addLine(p2);
    dc.addPath(tk);
    dc.setStrokeColor(new Color("#FF453A"));
    dc.setLineWidth(2);
    dc.strokePath();
  }
  let valueColor = WHITE;
  if (v !== null && v !== undefined) {
    const dangerNow = d.danger !== undefined && (d.bad === "above" ? v > d.danger : v < d.danger);
    const outside = v < d.zone[0] || v > d.zone[1];
    if (dangerNow) valueColor = new Color("#FF453A");
    else if (outside && d.bad) valueColor = new Color("#FF9F0A");
    const p = pt(ang(v), R);                                                     // "now" dot
    dc.setFillColor(new Color(d.color));
    dc.fillEllipse(new Rect(p.x - 4.2, p.y - 4.2, 8.4, 8.4));
    dc.setFillColor(WHITE);
    dc.fillEllipse(new Rect(p.x - 2.6, p.y - 2.6, 5.2, 5.2));
  }
  dc.setTextAlignedCenter();
  dc.setFont(Font.boldRoundedSystemFont(12));
  dc.setTextColor(valueColor);
  dc.drawTextInRect((v === null || v === undefined) ? "--" : Math.round(v) + "°", new Rect(0, cy - 9, W, 18));
  // trend arrow under the number: change over the last ~2 h
  if (trend !== null && trend !== undefined) {
    const a = Math.abs(trend) < 0.5 ? "→" : trend > 0 ? "↑" : "↓";
    let tc = DIM;
    if (Math.abs(trend) >= 0.5) tc = new Color(d.color);
    if (d.bad === "below" && trend <= -0.5) tc = new Color("#FF9F0A");
    if (d.bad === "above" && trend >= 0.5) tc = new Color("#FF9F0A");
    dc.setFont(Font.boldSystemFont(9));
    dc.setTextColor(tc);
    dc.drawTextInRect(a + (Math.abs(trend) >= 0.5 ? " " + Math.abs(trend).toFixed(1) : ""), new Rect(0, cy + 7, W, 11));
  }
  dc.setFont(Font.semiboldSystemFont(9));
  dc.setTextColor(DIM);
  dc.drawTextInRect(d.label, new Rect(0, H - 12, W, 12));
  return dc.getImage();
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
  const theme = carTheme(s, stale);
  const w = base(theme);
  w.setPadding(10, 12, 8, 12);
  const m = metrics(s);
  const order = ["main", "bedroom", "basement", "crawl", "fridge", "outside"];
  const grid = vstack(w, 2);
  for (let i = 0; i < order.length; i += 3) {
    const row = hstack(grid, 1);
    for (const key of order.slice(i, i + 3)) {
      const tr = carTrend(s, m, key);
      const img = row.addImage(dialImage(m[key].value, DIALS[key], 44, 54, tr));
      img.imageSize = new Size(44, 54);
    }
  }
  w.addSpacer();
  const line = w.addStack();
  // CarPlay drops the widget background, so the status colour also rides on this line
  line.size = new Size(134, 2);
  line.cornerRadius = 1;
  line.backgroundColor = new Color(theme.accent, theme === THEMES.ok ? 0.45 : 0.95);
  w.addSpacer(5);
  const bottom = hstack(w, 2);
  const byName = {};
  (s.devices || []).forEach((d) => { byName[d.name] = d; });
  for (const [name, , icon, color] of DEVICES) {
    const on = byName[name] && byName[name].on === 1;
    const chip = hstack(bottom, 0);
    chip.size = new Size(16, 16);
    chip.cornerRadius = 5;
    chip.backgroundColor = on ? new Color(color, 0.30) : new Color("#FFFFFF", 0.07);
    sym(chip, icon, 8, on ? new Color(color) : FAINT);
  }
  bottom.addSpacer();
  const cost = vstack(bottom, 0);
  if (stale) {
    text(cost, Math.floor(age / 60) + "h old", 13, new Color("#FF9F0A"), "bold");
    text(cost, "no reading", 8, DIM, "med");
  } else {
    text(cost, "$" + (s.costToday || 0).toFixed(2), 13, WHITE, "bold");
    text(cost, "on today", 8, DIM, "med");
  }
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

function small(s, theme, age, stale) {
  const w = base(theme);
  w.backgroundGradient = scenery(s, stale, 0.8);
  w.setPadding(12, 12, 8, 12);
  const [hero, why] = pickHero(s, stale);
  heroBlock(w, s, hero, why, theme, 134, 28);
  w.addSpacer(5);
  const o = hstack(w, 4);
  text(o, "Outside " + fmt(s.outdoor, 0) + "°" + (hero === "crawl" ? (s.tonight ? ", low " + fmt(s.tonight.low, 0) + "°" : "")
    : ", crawl " + fmt(s.crawl) + "°"), 11, WHITE, "semi");
  o.addSpacer();
  w.addSpacer();
  const f = hstack(w, 3);
  text(f, stale ? "No new reading" : s.message, 10, stale ? new Color("#FFC062") : WHITE, "semi");
  f.addSpacer();
  text(f, ageText(age), 10, stale ? new Color("#FFC062") : DIM, "med");
  return w;
}

// the words beside the house: outside and tonight in the sky, status and what's on in the ground
function beside(parent, s, age, stale, why) {
  const col = vstack(parent);
  const sky = vstack(col, 1);
  sky.size = new Size(0, GROUND);
  const top = hstack(sky, 5);
  text(top, fmt(s.outdoor, 0) + "°", 34, WHITE, "bold");
  const what = vstack(top);
  text(what, "outside", 11, WHITE, "semi");
  text(what, s.outdoorLive ? "now" : "by forecast", 11, WHITE, "med");
  top.addSpacer();
  if (s.tonight) {
    sky.addSpacer(1);
    text(sky, "Low " + fmt(s.tonight.low, 0) + "° at " + clock(s.tonight.at), 11, WHITE, "semi");
    if (s.tonight.crawlLow !== undefined && s.tonight.crawlLow !== null) text(sky, "Crawl low ~" + fmt(s.tonight.crawlLow, 0) + "°", 11, WHITE, "med");
  }
  sky.addSpacer();
  col.addSpacer(5);
  const late = new Color("#FFC062");
  const attention = stale || why || s.level !== "ok";
  text(col, stale ? "No new reading" : (s.level !== "ok" ? s.message.replace("Crawlspace", "Crawl") : why || s.message), 12, attention ? late : WHITE, "semi");
  const names = { "Heat lamp": "lamp", "Front cable": "front cable", "Rear cable": "rear cable", "Crawlspace fan": "fan", "Bedroom heater": "heater" };
  const on = (s.devices || []).filter((d) => d.on === 1).map((d) => names[d.name] || d.name);
  const list = on.length ? on.join(", ") + " on" : "nothing on";
  text(col, list.charAt(0).toUpperCase() + list.slice(1), 11, WHITE, "med");
  text(col, (s.costToday > 0 ? "$" + s.costToday.toFixed(2) + " today, " : "") + ageText(age), 11, stale ? late : new Color("#FFFFFF", 0.75), "med");
  return col;
}

function medium(s, theme, age, stale) {
  const w = base(theme);
  w.backgroundGradient = scenery(s, stale, 0.6);
  w.setPadding(0, 12, 0, 12);
  const [hero, reason] = pickHero(s, stale);
  const why = reason && !/ on$/.test(reason) ? reason : null;   // what's on is already drawn in the house
  w.addSpacer();
  const row = hstack(w, 12);
  const img = row.addImage(houseImage(s, why ? hero : null));
  img.imageSize = new Size(HOUSE_W, HOUSE_H);
  beside(row, s, age, stale, why);
  row.addSpacer();
  w.addSpacer();
  return w;
}

function large(s, theme, age, stale) {
  const w = base(theme);
  const ground = new LinearGradient();
  ground.colors = [new Color(EARTH), new Color(EARTH)];
  ground.locations = [0, 1];
  w.backgroundGradient = ground;
  w.setPadding(0, 0, 12, 0);
  const [hero, reason] = pickHero(s, stale);
  const why = reason && !/ on$/.test(reason) ? reason : null;
  const top = hstack(w, 12);
  top.size = new Size(0, HOUSE_H + 18);
  top.setPadding(14, 14, 4, 12);
  top.backgroundGradient = scenery(s, stale, (14 + GROUND) / (HOUSE_H + 18));
  const img = top.addImage(houseImage(s, why ? hero : null));
  img.imageSize = new Size(HOUSE_W, HOUSE_H);
  beside(top, s, age, stale, why);
  top.addSpacer();

  const body = vstack(w);
  body.setPadding(8, 14, 0, 14);
  const legend = hstack(body, 10);
  [["Crawl", PLACE.crawl], ["Basement", PLACE.base], ["Outside", "#FFFFFF"], ["40° pipe line", "#FF6B60"]].forEach(([n, c]) => {
    const l = hstack(legend, 3);
    const d = l.addText("●");
    d.font = Font.systemFont(8);
    d.textColor = new Color(c, n === "Outside" ? 0.6 : 1);
    text(l, n, 10, new Color("#FFFFFF", 0.8), "med");
  });
  legend.addSpacer();
  body.addSpacer(4);
  const chart = body.addImage(bigChart(s, 306, 112, PLACE.crawl));
  chart.imageSize = new Size(306, 112);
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
  if (family === "small") return small(s, theme, age, stale);
  if (family === "large" || family === "extraLarge") return large(s, theme, age, stale);
  if (family === "accessoryRectangular") return lockRect(s, age, stale);
  if (family === "accessoryCircular") return lockCircle(s);
  if (family === "accessoryInline") return lockInline(s);
  return medium(s, theme, age, stale);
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
