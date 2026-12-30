const puppeteer = require('puppeteer-core');
const path = require('path');
const fs = require('fs');

async function run() {
  const browser = await puppeteer.launch({
    executablePath: 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
    headless: 'new',
    args: ['--no-sandbox', '--disable-setuid-sandbox', '--window-size=1920,1080'],
    defaultViewport: { width: 1920, height: 1080 }
  });

  const page = await browser.newPage();
  await page.goto('http://localhost:3000/', { waitUntil: 'networkidle2', timeout: 30000 });
  await page.evaluate(() => new Promise(resolve => setTimeout(resolve, 1500)));

  const outDir = path.resolve(__dirname, '../../test_screenshots');
  if (!fs.existsSync(outDir)) {
    fs.mkdirSync(outDir, { recursive: true });
  }

  const positions = [
    { name: '01_hero', y: 0 },
    { name: '02_features_entering', y: 500 },
    { name: '03_features_resting', y: 950 },
    { name: '04_projects', y: 1800 },
    { name: '05_pricing', y: 2700 },
    { name: '06_faqs', y: 4350 },
    { name: '07_join_now', y: 5100 },
    { name: '08_footer', y: 6000 }
  ];

  for (const pos of positions) {
    await page.evaluate((y) => {
      window.scrollTo(0, y);
    }, pos.y);
    // wait for GSAP scrub to catch up
    await page.evaluate(() => new Promise(resolve => setTimeout(resolve, 800)));

    const file = path.join(outDir, `${pos.name}.png`);
    await page.screenshot({ path: file });
    console.log(`Saved screenshot: ${file}`);
  }

  await browser.close();
  console.log('All screenshots captured successfully.');
}

run().catch((err) => {
  console.error('Error capturing screenshots:', err);
  process.exit(1);
});
