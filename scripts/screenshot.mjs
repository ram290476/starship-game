import puppeteer from "puppeteer-core";

const url = process.argv[2] ?? "http://127.0.0.1:5173/?vehicle=ship&site=starbase&pad=A&dest=earth&autopilot=1";
const out = process.argv[3] ?? "docs/screenshots/starbase-descent.png";

const browser = await puppeteer.launch({
  executablePath: "/usr/local/bin/google-chrome",
  headless: true,
  args: ["--no-sandbox", "--disable-dev-shm-usage", "--use-gl=angle", "--enable-webgl", "--ignore-gpu-blocklist"],
});
const page = await browser.newPage();
page.setDefaultTimeout(90000);
await page.setViewport({ width: 1440, height: 900, deviceScaleFactor: 1 });
const logs = [];
page.on("console", (msg) => logs.push(`${msg.type()}: ${msg.text()}`));
page.on("pageerror", (err) => logs.push(`pageerror: ${err.message}`));
page.on("requestfailed", (req) => logs.push(`failed ${req.url()} ${req.failure()?.errorText ?? ""}`));
page.on("response", (res) => {
  if (res.status() >= 400) logs.push(`http ${res.status()} ${res.url()}`);
});
await page.goto(url, { waitUntil: "domcontentloaded", timeout: 30000 });
await page.waitForSelector("#hud-alt", { timeout: 20000 });
try {
  await page.waitForFunction(() => {
    const alt = Number(document.querySelector("#hud-alt")?.textContent ?? "99999");
    const thr = document.querySelector("#hud-thr")?.textContent ?? "0%";
    const canvas = document.querySelector("#view canvas");
    return canvas && alt < 460 && alt > 160 && thr !== "0%";
  }, { timeout: 70000 });
} catch (err) {
  logs.push(`wait: ${err.message}`);
}
await new Promise((r) => setTimeout(r, 400));
await page.screenshot({ path: out, type: "png" });
const hud = await page.evaluate(() => ({
  alt: document.querySelector("#hud-alt")?.textContent,
  vy: document.querySelector("#hud-vy")?.textContent,
  thr: document.querySelector("#hud-thr")?.textContent,
  phase: document.querySelector("#phase-label")?.textContent,
  title: document.querySelector("#mission-title")?.textContent,
  canvas: Boolean(document.querySelector("#view canvas")),
}));
console.log(JSON.stringify({ out, hud, logs: logs.slice(-30) }, null, 2));
await browser.close();
