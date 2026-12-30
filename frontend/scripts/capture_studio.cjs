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

  // Listen for console logs & errors
  page.on('console', msg => console.log('PAGE LOG:', msg.text()));
  page.on('pageerror', err => console.log('PAGE ERROR:', err.toString()));

  console.log('Navigating to http://localhost:3000/studio...');
  await page.goto('http://localhost:3000/studio', { waitUntil: 'networkidle2', timeout: 30000 });
  await page.evaluate(() => new Promise(resolve => setTimeout(resolve, 2000)));

  const outDir = path.resolve(__dirname, '../../test_screenshots');
  if (!fs.existsSync(outDir)) {
    fs.mkdirSync(outDir, { recursive: true });
  }

  // 1. Studio default overview
  const studioMainPath = path.join(outDir, '09_studio_main.png');
  await page.screenshot({ path: studioMainPath });
  console.log(`Saved screenshot: ${studioMainPath}`);

  // 2. Click 3D button in TopHeader via DOM evaluation
  console.log('Testing 3D Modal trigger...');
  const clicked3D = await page.evaluate(() => {
    const btns = Array.from(document.querySelectorAll('button'));
    const btn = btns.find(b => b.innerText && b.innerText.includes('3D Viewport'));
    if (btn) {
      btn.click();
      return true;
    }
    return false;
  });

  console.log('3D button clicked:', clicked3D);

  if (clicked3D) {
    await page.evaluate(() => new Promise(resolve => setTimeout(resolve, 1000)));
    const studio3dPath = path.join(outDir, '10_studio_3d_modal.png');
    await page.screenshot({ path: studio3dPath });
    console.log(`Saved screenshot: ${studio3dPath}`);

    // Close 3D Modal
    await page.evaluate(() => {
      const closeBtn = document.querySelector('.bg-slate-900.text-white button');
      if (closeBtn) closeBtn.click();
    });
    await page.evaluate(() => new Promise(resolve => setTimeout(resolve, 500)));
  }

  // 3. Test sending a prompt to AI Copilot
  console.log('Testing Copilot Chat input...');
  const textarea = await page.$('textarea');
  if (textarea) {
    await textarea.type('Add a bedroom to the floor plan');
    await page.keyboard.press('Enter');
    await page.evaluate(() => new Promise(resolve => setTimeout(resolve, 2000)));

    const studioChatPath = path.join(outDir, '11_studio_copilot_response.png');
    await page.screenshot({ path: studioChatPath });
    console.log(`Saved screenshot: ${studioChatPath}`);
  }

  await browser.close();
  console.log('Studio verification finished successfully.');
}

run().catch((err) => {
  console.error('Error verifying studio:', err);
  process.exit(1);
});
