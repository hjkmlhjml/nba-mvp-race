import puppeteer from "puppeteer-core";
import path from "node:path";
import fs from "node:fs";

const BASE = process.env.BASE || "http://localhost:8766";
const OUT = process.env.OUT || new URL("./shots", import.meta.url).pathname;
fs.mkdirSync(OUT, { recursive: true });

const browser = await puppeteer.launch({
  executablePath: process.env.CHROME_PATH || "/home/hermes/.hermes/tools/chromium-1254/chrome-linux64/chrome",
  headless: true,
  args: ["--no-sandbox", "--disable-dev-shm-usage"],
  env: { ...process.env, ...(process.env.CHROME_LIB_PATH ? { LD_LIBRARY_PATH: process.env.CHROME_LIB_PATH } : {}) },
});
const page = await browser.newPage();
const wait = (ms) => new Promise((r) => setTimeout(r, ms));

await page.setViewport({ width: 1280, height: 900 });
await page.goto(`${BASE}/index.html`, { waitUntil: "networkidle0" });
await page.screenshot({ path: path.join(OUT, "home-light.png") });
await page.screenshot({ path: path.join(OUT, "home-light-full.png"), fullPage: true });

await page.evaluate(() => document.querySelector("[data-theme-toggle]").click());
await wait(500);
await page.screenshot({ path: path.join(OUT, "home-dark.png") });
await page.evaluate(() => document.querySelector("[data-theme-toggle]").click());
await wait(400);

await page.goto(`${BASE}/players.html`, { waitUntil: "networkidle0" });
await page.waitForSelector("#players-body tr");
await wait(300);
await page.screenshot({ path: path.join(OUT, "players-light.png") });

await page.goto(`${BASE}/method.html`, { waitUntil: "networkidle0" });
await page.screenshot({ path: path.join(OUT, "method-light.png") });

await page.goto(`${BASE}/players/antetgi01.html`, { waitUntil: "networkidle0" });
await page.screenshot({ path: path.join(OUT, "player-light.png") });
await page.screenshot({ path: path.join(OUT, "player-light-full.png"), fullPage: true });

await page.setViewport({ width: 320, height: 700, isMobile: true, hasTouch: true, deviceScaleFactor: 2 });
await page.goto(`${BASE}/index.html`, { waitUntil: "networkidle0" });
await page.screenshot({ path: path.join(OUT, "home-320.png") });
await page.goto(`${BASE}/players.html`, { waitUntil: "networkidle0" });
await page.waitForSelector("#players-body tr");
await wait(300);
await page.screenshot({ path: path.join(OUT, "players-320.png") });
await page.goto(`${BASE}/players/antetgi01.html`, { waitUntil: "networkidle0" });
await page.screenshot({ path: path.join(OUT, "player-320.png") });
await browser.close();
console.log("shots done");
