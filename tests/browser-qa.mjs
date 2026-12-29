import puppeteer from "puppeteer-core";
import fs from "node:fs";
import path from "node:path";

const BASE = (process.env.BASE || "http://localhost:8766").replace(/\/$/, "");
const OUT = process.env.OUT || new URL("./shots", import.meta.url).pathname;
fs.mkdirSync(OUT, { recursive: true });

const browser = await puppeteer.launch({
  executablePath: process.env.CHROME_PATH || "/home/hermes/.hermes/tools/chromium-1254/chrome-linux64/chrome",
  headless: true,
  args: ["--no-sandbox", "--disable-dev-shm-usage", "--font-render-hinting=none"],
  env: { ...process.env, ...(process.env.CHROME_LIB_PATH ? { LD_LIBRARY_PATH: process.env.CHROME_LIB_PATH } : {}) },
});

const results = { checks: [], axe: {} };
const log = (name, ok, detail = "") => {
  results.checks.push({ name, ok, detail });
  console.log(`${ok ? "PASS" : "FAIL"} ${name}${detail ? " :: " + detail : ""}`);
};
const wait = (ms) => new Promise((r) => setTimeout(r, ms));

const axeSource = fs.readFileSync(new URL("./node_modules/axe-core/axe.min.js", import.meta.url), "utf8");
async function runAxe(page, label) {
  await page.evaluate(axeSource);
  const res = await page.evaluate(async () =>
    await window.axe.run(document, {
      runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"] },
    })
  );
  const serious = res.violations.filter((v) => ["critical", "serious"].includes(v.impact));
  results.axe[label] = res.violations.map((v) => ({ id: v.id, impact: v.impact, nodes: v.nodes.length, help: v.help }));
  log(`axe ${label} (no serious/critical)`, serious.length === 0, serious.map((v) => `${v.id}(${v.nodes.length})`).join(", "));
  for (const v of res.violations.filter((v) => !["critical", "serious"].includes(v.impact))) {
    console.log(`  minor/moderate: ${v.id} ${v.impact} x${v.nodes.length} - ${v.help}`);
  }
}

const consoleErrors = [];
const page = await browser.newPage();
page.on("pageerror", (e) => consoleErrors.push(String(e)));
page.on("console", (m) => { if (m.type() === "error") consoleErrors.push(m.text()); });

// ---------- home, light ----------
await page.setViewport({ width: 1280, height: 900 });
await page.goto(`${BASE}/index.html`, { waitUntil: "networkidle0" });
await page.screenshot({ path: path.join(OUT, "home-light.png") });
await runAxe(page, "home light");

const home = await page.evaluate(() => {
  const html = document.documentElement;
  return {
    theme: html.dataset.theme,
    h1: document.querySelectorAll("h1").length,
    sw: html.scrollWidth, cw: html.clientWidth,
    font: getComputedStyle(document.body).fontFamily,
    shadows: [...document.querySelectorAll("*")].filter((el) => getComputedStyle(el).boxShadow !== "none").length,
    backdrop: [...document.querySelectorAll("*")].filter((el) => getComputedStyle(el).backdropFilter !== "none").length,
    capsule: [...document.querySelectorAll(".button, .tag, .leader-card")].filter((el) => parseFloat(getComputedStyle(el).borderRadius) > 20).length,
    leader: document.querySelector(".chart__plot li:first-child .chart__name a").textContent.trim(),
    score: document.querySelector(".chart__plot li:first-child .chart__val").textContent.trim(),
    chartRows: document.querySelectorAll(".chart__plot li").length,
    chartDots: document.querySelectorAll(".chart__plot .chart__dot").length,
    chartMono: getComputedStyle(document.querySelector(".chart__name a")).fontFamily,
    thMono: getComputedStyle(document.querySelector(".board thead th")).fontFamily,
    thTransform: getComputedStyle(document.querySelector(".board thead th")).textTransform,
    boardRows: document.querySelectorAll(".board tbody tr").length,
    firstRow: document.querySelector(".board tbody tr td.player-cell").textContent.trim(),
    lastRow: [...document.querySelectorAll(".board tbody tr td.player-cell")].pop().textContent.trim(),
  };
});
log("home h1 count is 1", home.h1 === 1, String(home.h1));
log("home no horizontal overflow @1280", home.sw <= home.cw, `${home.sw}/${home.cw}`);
log("body font is Public Sans", /Public Sans/.test(home.font), home.font);
log("no box-shadow computed on home", home.shadows === 0, `count=${home.shadows}`);
log("no backdrop-filter computed on home", home.backdrop === 0, `count=${home.backdrop}`);
log("no capsule radii on controls", home.capsule === 0, `count=${home.capsule}`);
log("chart leader shows #1 Cooper Flagg 87.7", home.leader === "Cooper Flagg" && home.score === "87.7", `${home.leader} ${home.score}`);
log("race chart plots the top 10 on one scale", home.chartRows === 10 && home.chartDots === 10, `${home.chartRows} rows, ${home.chartDots} dots`);
log("chart labels and table headers use the UI sans", /Public Sans/.test(home.chartMono) && /Public Sans/.test(home.thMono), `${home.chartMono} | ${home.thMono}`);
log("table headers are sentence case, not uppercase mono labels", home.thTransform === "none", home.thTransform);
const monoUses = await page.evaluate(() => [...document.querySelectorAll("body *")].filter((el) => /mono|Menlo|Consolas/i.test(getComputedStyle(el).fontFamily) && !el.closest(".formula") && !["CODE", "PRE", "KBD", "SAMP"].includes(el.tagName)).map((el) => el.className || el.tagName).slice(0, 5));
log("no mono font outside the formula block on home", monoUses.length === 0, monoUses.join(" | "));
log("board has 10 rows and starts with the leader", home.boardRows === 10 && home.firstRow === home.leader, `${home.boardRows} rows, first=${home.firstRow}, last=${home.lastRow}`);
const boardHeads = await page.evaluate(() => [...document.querySelectorAll(".board thead th")].map((th) => th.textContent.trim()));
log("board carries advanced columns (TS%, BPM, WS/48)", ["TS%", "BPM", "WS/48"].every((h) => boardHeads.includes(h)), boardHeads.join(" | "));
const homeAdvancedNote = await page.evaluate(() => document.body.textContent.includes("Advanced stats in the tables"));
log("home formula section carries the advanced stats note", homeAdvancedNote, String(homeAdvancedNote));
const headingCaps = await page.evaluate(() => [...document.querySelectorAll("h1, h2")].map((h) => h.textContent.trim()));
const headingOk = headingCaps.every((h) => !h.endsWith(":") && !h.endsWith("."));
log("every heading is plain sentence case with no trailing colon", headingOk, headingCaps.join(" | "));
const siteTitle = await page.title();
log("site name is NBA MVP Race Tracker", siteTitle === "NBA MVP Race Tracker", siteTitle);
const caps = await page.evaluate(() => ({
  h1: getComputedStyle(document.querySelector("h1")).textTransform,
  button: getComputedStyle(document.querySelector(".button")).textTransform,
  nav: getComputedStyle(document.querySelector(".site-nav a")).textTransform,
}));
log("capitalization: headings, buttons and nav all sentence case, no uppercase transform", caps.h1 === "none" && caps.button === "none" && caps.nav === "none", JSON.stringify(caps));

// ---------- theme toggle by keyboard ----------
await page.focus("[data-theme-toggle]");
await page.keyboard.press("Enter");
await page.waitForFunction(() => document.documentElement.dataset.theme === "dark");
await wait(400);
const darkBg = await page.evaluate(() => getComputedStyle(document.body).backgroundColor);
log("keyboard Enter toggles to dark", darkBg === "rgb(16, 16, 16)", darkBg);
await page.screenshot({ path: path.join(OUT, "home-dark.png") });
await runAxe(page, "home dark");
await page.reload({ waitUntil: "networkidle0" });
log("theme choice persists across reload", (await page.evaluate(() => document.documentElement.dataset.theme)) === "dark");
await page.evaluate(() => document.querySelector("[data-theme-toggle]").click());
await page.waitForFunction(() => document.documentElement.dataset.theme === "light");
await wait(300);

// ---------- skip link ----------
await page.keyboard.press("Tab");
const focusInfo = await page.evaluate(() => {
  const el = document.activeElement;
  const cs = getComputedStyle(el);
  return { cls: el.className, outline: cs.outlineStyle };
});
log("first Tab lands on skip link with visible outline", /skip-link/.test(focusInfo.cls) && focusInfo.outline !== "none", JSON.stringify(focusInfo));

// ---------- players explorer ----------
await page.goto(`${BASE}/players.html`, { waitUntil: "networkidle0" });
await page.waitForSelector("#players-body tr");
await page.screenshot({ path: path.join(OUT, "players-light.png") });
await runAxe(page, "players");

const firstPage = await page.evaluate(() => ({
  rows: document.querySelectorAll("#players-body tr").length,
  status: document.getElementById("players-status").textContent,
  pageLabel: document.getElementById("page-label").textContent,
  prevDisabled: document.getElementById("page-prev").disabled,
  nextDisabled: document.getElementById("page-next").disabled,
  first: document.querySelector("#players-body tr .player-cell").textContent.trim(),
  last: [...document.querySelectorAll("#players-body tr .player-cell")].pop().textContent.trim(),
  sortAttr: document.querySelector('th[aria-sort="descending"]')?.textContent.trim(),
}));
log("players renders 50 rows, 501 total, page 1 of 11", firstPage.rows === 50 && /501/.test(firstPage.status) && firstPage.pageLabel === "Page 1 of 11" && firstPage.prevDisabled && !firstPage.nextDisabled, JSON.stringify(firstPage));
log("default sort is MVP score descending", firstPage.first === "Cooper Flagg" && /MVP/.test(firstPage.sortAttr || ""), `${firstPage.first} / ${firstPage.sortAttr}`);
const explorerHeads = await page.evaluate(() => [...document.querySelectorAll(".explorer thead th")].map((th) => th.textContent.trim()));
log("explorer exposes advanced columns (PER, WS/48, OBPM, DBPM, VORP, eFG%, AST%)", ["PER", "WS/48", "OBPM", "DBPM", "VORP", "eFG%", "AST%", "TRB%", "TOV%"].every((h) => explorerHeads.includes(h)), `${explorerHeads.length} columns: ${explorerHeads.join(" | ")}`);
const stickyColumn = await page.evaluate(() => getComputedStyle(document.querySelector(".explorer tbody td:first-child")).position);
log("player column is pinned while advanced columns scroll", stickyColumn === "sticky", stickyColumn);
const headerCaps = await page.evaluate(() => {
  const el = document.querySelector(".explorer .sort-btn");
  const cs = getComputedStyle(el);
  return { transform: cs.textTransform, family: cs.fontFamily };
});
log("explorer column headers are sentence-case UI sans", headerCaps.transform === "none" && /Public Sans/.test(headerCaps.family), JSON.stringify(headerCaps));

await page.click("#page-next");
await wait(150);
const page2 = await page.evaluate(() => ({
  label: document.getElementById("page-label").textContent,
  first: document.querySelector("#players-body tr .player-cell").textContent.trim(),
  prevDisabled: document.getElementById("page-prev").disabled,
}));
log("pager next moves to page 2", page2.label === "Page 2 of 11" && !page2.prevDisabled && page2.first !== firstPage.first, JSON.stringify(page2));
await page.click("#page-prev");
await wait(150);

// sort by points
await page.click('.sort-btn[data-sort="pts"]');
await wait(150);
const ptsSort = await page.evaluate(() => ({
  first: document.querySelector("#players-body tr .player-cell").textContent.trim(),
  th: document.querySelector('.sort-btn[data-sort="pts"]').closest("th").getAttribute("aria-sort"),
}));
log("sort by PTS descending lifts Luka Dončić to row 1", ptsSort.first === "Luka Dončić" && ptsSort.th === "descending", JSON.stringify(ptsSort));
await page.click('.sort-btn[data-sort="pts"]');
await wait(150);
const ptsAsc = await page.evaluate(() => document.querySelector("#players-body tr .player-cell").textContent.trim());
log("second click sorts ascending", ptsAsc !== "Luka Dončić", ptsAsc);
await page.click('.sort-btn[data-sort="score"]');
await wait(150);

// sort by an advanced column
await page.click('.sort-btn[data-sort="vorp"]');
await wait(200);
const vorpSort = await page.evaluate(() => ({
  first: document.querySelector("#players-body tr .player-cell").textContent.trim(),
  th: document.querySelector('.sort-btn[data-sort="vorp"]').closest("th").getAttribute("aria-sort"),
}));
log("sort by VORP descending puts Victor Wembanyama first", vorpSort.first === "Victor Wembanyama" && vorpSort.th === "descending", JSON.stringify(vorpSort));
await page.click('.sort-btn[data-sort="score"]');
await wait(200);

// search with accent folding
await page.type("#player-search", "jokic");
await wait(400);
const jokic = await page.evaluate(() => ({
  rows: document.querySelectorAll("#players-body tr").length,
  name: document.querySelector("#players-body tr .player-cell").textContent.trim(),
  status: document.getElementById("players-status").textContent,
}));
log("search 'jokic' finds Nikola Jokić (accent-insensitive)", jokic.rows === 1 && jokic.name === "Nikola Jokić", JSON.stringify(jokic));
await page.evaluate(() => {
  const input = document.getElementById("player-search");
  input.value = "";
  input.dispatchEvent(new Event("input", { bubbles: true }));
});
await wait(400);
const cleared = await page.evaluate(() => document.getElementById("players-status").textContent);
log("clearing search restores all 501", /501/.test(cleared), cleared);

// team filter
await page.select("#player-team", "LAL");
await wait(200);
const lal = await page.evaluate(() => ({
  rows: document.querySelectorAll("#players-body tr").length,
  allLal: [...document.querySelectorAll("#players-body tr td:nth-child(2)")].every((td) => td.textContent === "LAL"),
  status: document.getElementById("players-status").textContent,
}));
log("team filter LAL narrows list to Lakers only", lal.rows > 5 && lal.rows < 30 && lal.allLal, JSON.stringify(lal));
await page.select("#player-team", "");
await wait(200);

// qualified only
await page.click("#player-qualified");
await wait(200);
const qual = await page.evaluate(() => ({
  status: document.getElementById("players-status").textContent,
  label: document.getElementById("page-label").textContent,
}));
log("qualified-only filter gives 195 players and 4 pages", /195/.test(qual.status) && qual.label === "Page 1 of 4", JSON.stringify(qual));
await page.screenshot({ path: path.join(OUT, "players-qualified.png") });
await page.click("#player-qualified");
await wait(200);

// empty state + clear
await page.type("#player-search", "zzzznomatch");
await wait(400);
const empty = await page.evaluate(() => {
  const el = document.querySelector("#players-state .state");
  return { text: el ? el.textContent : "", pagerHidden: document.getElementById("players-pager").hidden };
});
log("empty state appears", /No players match/.test(empty.text) && empty.pagerHidden, empty.text.slice(0, 80));
await page.screenshot({ path: path.join(OUT, "players-empty.png") });
await page.click("#players-state .state .button");
await wait(400);
const restored = await page.evaluate(() => ({
  rows: document.querySelectorAll("#players-body tr").length,
  q: document.getElementById("player-search").value,
  status: document.getElementById("players-status").textContent,
}));
log("clear filters restores 501 players", restored.rows === 50 && restored.q === "" && /501/.test(restored.status), JSON.stringify(restored));

// error state + retry
const errPage = await browser.newPage();
await errPage.setRequestInterception(true);
errPage.on("request", (req) => {
  if (req.url().includes("data/players.json")) req.respond({ status: 500, body: "nope" });
  else req.continue();
});
await errPage.goto(`${BASE}/players.html`, { waitUntil: "networkidle0" });
await errPage.waitForSelector(".state--error");
const errText = await errPage.$eval(".state--error", (e) => e.textContent);
log("error state shows message + retry", /could not load/.test(errText) && /Try again/.test(errText), errText.slice(0, 90));
await errPage.screenshot({ path: path.join(OUT, "players-error.png") });
await errPage.setRequestInterception(false);
errPage.removeAllListeners("request");
await errPage.click(".state--error .button");
await errPage.waitForSelector("#players-body tr .player-cell");
log("retry recovers after failure", (await errPage.evaluate(() => document.querySelectorAll("#players-body tr").length)) === 50);
await errPage.close();

// ---------- player page ----------
await page.goto(`${BASE}/players/antetgi01.html`, { waitUntil: "networkidle0" });
await page.screenshot({ path: path.join(OUT, "player-light.png") });
await runAxe(page, "player");
const playerInfo = await page.evaluate(() => ({
  h1: document.querySelectorAll("h1").length,
  name: document.querySelector("h1").textContent.trim(),
  score: document.querySelector(".player-rank__value strong").textContent.trim(),
  rank: document.querySelector(".player-rank__value span").textContent.trim(),
  rows: document.querySelectorAll(".breakdown tbody tr").length,
  foot: [...document.querySelectorAll(".breakdown tfoot tr")].map((tr) => tr.textContent.replace(/\s+/g, " ").trim()),
  pcts: [...document.querySelectorAll(".breakdown tbody .percent-bar span")].map((s) => s.style.width),
  nextLink: document.querySelector(".neighbours a:last-child")?.getAttribute("href"),
}));
log("player page: one h1, name, score, rank", playerInfo.h1 === 1 && playerInfo.name === "Giannis Antetokounmpo" && playerInfo.score === "86.5" && /#3 of 195/.test(playerInfo.rank), JSON.stringify({ name: playerInfo.name, score: playerInfo.score, rank: playerInfo.rank }));
const facts = await page.evaluate(() => Object.fromEntries([...document.querySelectorAll(".facts div")].map((d) => [d.querySelector("dt").textContent.trim(), d.querySelector("dd").textContent.trim()])));
const blockTitles = await page.evaluate(() => [...document.querySelectorAll(".block-title")].map((e) => e.textContent.trim()));
log("player page shows per-game and advanced stats grids", ["Per game", "Advanced"].every((t) => blockTitles.includes(t)) && facts["PER"] === "29.4" && facts["VORP"] === "2.3" && facts["OBPM"] === "6.3" && facts["DBPM"] === "2.3" && facts["eFG%"] === "61.3" && facts["WS/48"] === "0.231", JSON.stringify({ titles: blockTitles, PER: facts["PER"], VORP: facts["VORP"], eFG: facts["eFG%"], WS48: facts["WS/48"] }));
log("breakdown has 6 components, 3 totals, bars", playerInfo.rows === 6 && playerInfo.foot.length === 3 && playerInfo.pcts.length === 6 && playerInfo.pcts.every((w) => parseFloat(w) > 0), `${playerInfo.rows} rows, ${playerInfo.pcts.join(",")}`);
log("worked total matches score: 89.7 x 0.965 = 86.5", /89\.7/.test(playerInfo.foot[0]) && /0\.965/.test(playerInfo.foot[1]) && /86\.5/.test(playerInfo.foot[2]), playerInfo.foot.join(" | "));

await Promise.all([
  page.waitForNavigation({ waitUntil: "networkidle0" }),
  page.click(".neighbours a:last-child"),
]);
log("next-on-board link opens Victor Wembanyama", (await page.evaluate(() => document.querySelector("h1").textContent.trim())) === "Victor Wembanyama", page.url());

await page.goto(`${BASE}/players/edwaran01.html`, { waitUntil: "networkidle0" });
const unqualified = await page.evaluate(() => ({
  h1: document.querySelector("h1").textContent.trim(),
  note: document.querySelector(".note")?.textContent || "",
  breakdown: !!document.querySelector(".breakdown"),
  score: !!document.querySelector(".player-rank"),
}));
const unqualifiedTitle = await page.evaluate(() => [...document.querySelectorAll(".block-title")].map((el) => el.textContent).join(" | "));
log("non-qualified player page explains why (Anthony Edwards, 4 games)", unqualified.h1 === "Anthony Edwards" && /Not on the MVP board/.test(unqualifiedTitle) && /4 games/.test(unqualified.note) && !unqualified.breakdown && !unqualified.score, JSON.stringify({ ...unqualified, title: unqualifiedTitle }));

// ---------- method ----------
await page.goto(`${BASE}/method.html`, { waitUntil: "networkidle0" });
await runAxe(page, "method");
const methodInfo = await page.evaluate(() => ({
  h1: document.querySelectorAll("h1").length,
  h2: [...document.querySelectorAll(".prose h2")].length,
  links: [...document.querySelectorAll(".note a")].map((a) => a.getAttribute("href")),
}));
log("method page: one h1, 11 sections, worked example links to #1", methodInfo.h1 === 1 && methodInfo.h2 === 11 && methodInfo.links.includes("players/flaggco01.html"), JSON.stringify(methodInfo));

// ---------- 320px ----------
await page.setViewport({ width: 320, height: 720, isMobile: true, hasTouch: true });
for (const url of ["index.html", "players.html", "players/antetgi01.html", "method.html"]) {
  await page.goto(`${BASE}/${url}`, { waitUntil: "networkidle0" });
  if (url === "players.html") await page.waitForSelector("#players-body tr");
  const m = await page.evaluate(() => {
    const html = document.documentElement;
    const small = [...document.querySelectorAll("a, button, input, select, summary, .neighbour")].filter((el) => {
      const r = el.getBoundingClientRect();
      if (r.width === 0 || r.height === 0) return false;
      if (el.closest("table") && el.tagName === "A" && el.closest("td")) return false; // inline table links
      if (el.closest(".source-note") || el.closest(".note")) return false; // inline text links
      if (el.classList.contains("sort-btn")) return false;
      if (el.tagName === "INPUT" && el.closest("label, .check-field")) return false; // the label is the 44px target
      return r.height < 44 || r.width < 24;
    }).map((el) => `${el.tagName}.${el.className || ""}:${Math.round(el.getBoundingClientRect().width)}x${Math.round(el.getBoundingClientRect().height)}`);
    return { sw: html.scrollWidth, cw: html.clientWidth, small: small.slice(0, 8) };
  });
  log(`no horizontal scroll @320 ${url}`, m.sw <= m.cw + 1, `${m.sw}/${m.cw}`);
  if (m.small.length) console.log(`  small targets on ${url}: ${m.small.join(" | ")}`);
}
await page.goto(`${BASE}/index.html`, { waitUntil: "networkidle0" });
await page.screenshot({ path: path.join(OUT, "home-320.png") });
await page.goto(`${BASE}/players.html`, { waitUntil: "networkidle0" });
await page.waitForSelector("#players-body tr");
await page.screenshot({ path: path.join(OUT, "players-320.png") });
await page.goto(`${BASE}/players/antetgi01.html`, { waitUntil: "networkidle0" });
await page.screenshot({ path: path.join(OUT, "player-320.png") });
await runAxe(page, "player 320");

// ---------- reduced motion ----------
const rmPage = await browser.newPage();
await rmPage.emulateMediaFeatures([{ name: "prefers-reduced-motion", value: "reduce" }]);
await rmPage.goto(`${BASE}/players.html`, { waitUntil: "networkidle0" });
const rm = await rmPage.evaluate(() => ({
  anim: getComputedStyle(document.querySelector(".skeleton-block") || document.body).animationDuration,
  scroll: getComputedStyle(document.documentElement).scrollBehavior,
}));
log("reduced motion disables animation + smooth scroll", rm.scroll === "auto" && parseFloat(rm.anim) < 0.01, JSON.stringify(rm));

log("no console errors during the run", consoleErrors.length === 0, consoleErrors.slice(0, 3).join(" | "));

fs.writeFileSync(path.join(OUT, "qa-results.json"), JSON.stringify(results, null, 2));
const failed = results.checks.filter((c) => !c.ok);
console.log(`\n${results.checks.length - failed.length}/${results.checks.length} checks passed`);
await browser.close();
process.exit(failed.length ? 1 : 0);
