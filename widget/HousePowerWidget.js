// House Power widget for Scriptable (iOS).
// Shows the crawlspace temperature, the overall status, the other key readings,
// what's running, and how old the latest reading is. Tap it to open the dashboard.
// Data: https://tfpleebo.github.io/Home_Report/status.json (rebuilt after each reading).
// Setup: Scriptable app -> + -> paste this -> name it "House Power". Then add a
// Scriptable widget (small or medium) to the home screen, long-press it -> Edit Widget
// -> Script: House Power.

const URL = "https://tfpleebo.github.io/Home_Report/status.json";
const PAGE = "https://tfpleebo.github.io/Home_Report/";
const STALE_MIN = 150;   // readings normally come every 1.5-2 h

const COLORS = {
  ok: new Color("#34C759"), watch: new Color("#FF9F0A"), alert: new Color("#FF3B30"),
  stale: new Color("#8E8E93"),
};

async function load() {
  try {
    const req = new Request(URL + "?t=" + Date.now());
    req.timeoutInterval = 10;
    return await req.loadJSON();
  } catch (e) {
    return null;
  }
}

function minutesOld(asOf) {
  // asOf is local time in Ohio, e.g. "2026-12-10T09:37"
  const d = new Date(asOf);
  return Math.round((Date.now() - d.getTime()) / 60000);
}

function ageText(m) {
  if (m < 60) return m + " min ago";
  const h = Math.floor(m / 60);
  return h + " h " + (m % 60) + " min ago";
}

function addText(stack, text, size, color, weight) {
  const t = stack.addText(text);
  t.font = weight === "bold" ? Font.boldSystemFont(size) : Font.systemFont(size);
  t.textColor = color || Color.dynamic(Color.black(), Color.white());
  t.lineLimit = 1;
  t.minimumScaleFactor = 0.7;
  return t;
}

async function build() {
  const s = await load();
  const w = new ListWidget();
  w.url = PAGE;
  w.backgroundColor = Color.dynamic(new Color("#FFFFFF"), new Color("#1C1C1E"));
  w.setPadding(12, 14, 12, 14);
  w.refreshAfterDate = new Date(Date.now() + 15 * 60000);
  const grey = Color.dynamic(new Color("#6E6E73"), new Color("#98989D"));
  const family = config.widgetFamily || "medium";

  if (!s) {
    addText(w, "House Power", 13, grey, "bold");
    w.addSpacer(6);
    addText(w, "Couldn't load", 16, null, "bold");
    addText(w, "Check the connection", 12, grey);
    return w;
  }

  const age = minutesOld(s.asOf);
  const stale = age > STALE_MIN;
  const level = stale ? "stale" : s.level;
  const msg = stale ? "No new reading for " + ageText(age).replace(" ago", "") : s.message;

  const head = w.addStack();
  head.centerAlignContent();
  const dot = head.addText("●");
  dot.font = Font.systemFont(12);
  dot.textColor = COLORS[level] || grey;
  head.addSpacer(4);
  addText(head, "Crawlspace", 13, grey, "bold");

  w.addSpacer(2);
  addText(w, (s.crawl != null ? s.crawl.toFixed(1) : "--") + "°F", family === "small" ? 30 : 34, null, "bold");
  addText(w, msg, 12, COLORS[level] || grey, "bold");

  if (family !== "small") {
    w.addSpacer(6);
    const row = w.addStack();
    const cell = (label, v) => {
      const c = row.addStack();
      c.layoutVertically();
      addText(c, label, 11, grey);
      addText(c, v != null ? v.toFixed(1) + "°" : "--", 15, null, "bold");
      row.addSpacer();
    };
    cell("Main", s.main);
    cell("Basement", s.basement);
    cell("Fridge", s.fridge);
    w.addSpacer(4);
    const run = s.running && s.running.length ? "On: " + s.running.join(", ") : "Nothing switched on";
    addText(w, run + (s.costToday > 0 ? " · $" + s.costToday.toFixed(2) + " today" : ""), 11, grey);
  }
  w.addSpacer();
  addText(w, "Updated " + ageText(age), 10, stale ? COLORS.watch : grey);
  return w;
}

const widget = await build();
if (config.runsInWidget) {
  Script.setWidget(widget);
} else {
  await widget.presentMedium();
}
Script.complete();
