// Gerçek web sayfasının temiz ekran görüntüsü (kartlarda "kanıt" olarak kullanılır).
// Kullanım: node tools/shot.mjs <url> <cikti.png> [--w 900] [--h 1300] [--selector "css"] [--scroll 0]
// Kurulu Chrome kullanılır (channel: "chrome"); giriş yapılmamış, geçici profil. Çerez/oturum yok.
import { chromium } from "playwright";

const args = process.argv.slice(2);
const url = args[0];
const out = args[1];
const opt = (name, def) => {
  const i = args.indexOf(`--${name}`);
  return i >= 0 ? args[i + 1] : def;
};
if (!url || !out) {
  console.error("kullanim: node tools/shot.mjs <url> <cikti.png> [--w N] [--h N] [--selector css] [--scroll px]");
  process.exit(2);
}
const width = Number(opt("w", 900));
const height = Number(opt("h", 1300));
const selector = opt("selector", null);
const scroll = Number(opt("scroll", 0));

const browser = await chromium.launch({ channel: "chrome", headless: true });
try {
  const ctx = await browser.newContext({
    viewport: { width, height },
    deviceScaleFactor: 2,
    colorScheme: "light",
    locale: "en-US",
  });
  const page = await ctx.newPage();
  await page.goto(url, { waitUntil: "networkidle", timeout: 60000 });
  // Çerez bannerları vb. sabit öğeleri gizle (yalnızca görüntüde; siteye hiçbir şey gönderilmez)
  await page.addStyleTag({
    content: `[class*="cookie"],[id*="cookie"],.js-notice,.flash-full{display:none!important}`,
  });
  if (scroll) await page.evaluate((y) => window.scrollTo(0, y), scroll);
  if (selector) {
    const el = page.locator(selector).first();
    await el.scrollIntoViewIfNeeded();
    await el.screenshot({ path: out });
  } else {
    await page.screenshot({ path: out });
  }
  console.log(JSON.stringify({ ok: true, url, out, width, height, selector, captured_at: new Date().toISOString() }));
} finally {
  await browser.close();
}
