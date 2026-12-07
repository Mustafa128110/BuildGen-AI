import assert from "node:assert/strict";
import { existsSync } from "node:fs";
import puppeteer from "puppeteer-core";

export function launchBrowser() {
  const executablePath = process.env.CHROME_PATH || "C:/Program Files/Google/Chrome/Application/chrome.exe";
  assert.ok(existsSync(executablePath), "Set CHROME_PATH to the installed Chrome executable");
  const args = process.env.CHROME_NO_SANDBOX === "1" ? ["--no-sandbox", "--disable-gpu"] : [];
  return puppeteer.launch({ executablePath, headless: true, pipe: true, args });
}
