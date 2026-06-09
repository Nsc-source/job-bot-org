"""Shared Playwright browser context factory with anti-detection measures."""
from __future__ import annotations

import random
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from playwright.async_api import async_playwright, Browser, BrowserContext, Page

from .config import Config

_VIEWPORTS = [
    {"width": 1920, "height": 1080},
    {"width": 1440, "height": 900},
    {"width": 1366, "height": 768},
    {"width": 1280, "height": 800},
]

_USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
]


@asynccontextmanager
async def new_context() -> AsyncGenerator[BrowserContext, None]:
    async with async_playwright() as p:
        browser: Browser = await p.chromium.launch(
            headless=Config.HEADLESS,
            args=[
                "--no-sandbox",
                "--disable-blink-features=AutomationControlled",
                "--disable-dev-shm-usage",
            ],
        )
        viewport = random.choice(_VIEWPORTS)
        ua = random.choice(_USER_AGENTS)
        context: BrowserContext = await browser.new_context(
            viewport=viewport,
            user_agent=ua,
            locale="en-US",
            timezone_id="Asia/Kolkata",
        )
        await context.add_init_script(
            "Object.defineProperty(navigator,'webdriver',{get:()=>undefined})"
        )
        try:
            yield context
        finally:
            await context.close()
            await browser.close()


async def slow_type(page: Page, selector: str, text: str, delay: int = 80) -> None:
    """Type text character-by-character to mimic human speed."""
    await page.click(selector)
    await page.type(selector, text, delay=delay)


async def human_click(page: Page, selector: str) -> None:
    """Move mouse to element then click, like a human."""
    elem = page.locator(selector).first
    await elem.scroll_into_view_if_needed()
    box = await elem.bounding_box()
    if box:
        x = box["x"] + box["width"] / 2 + random.uniform(-5, 5)
        y = box["y"] + box["height"] / 2 + random.uniform(-3, 3)
        await page.mouse.move(x, y)
        await page.mouse.click(x, y)
    else:
        await elem.click()


async def google_oauth_login(page: Page, email: str, password: str) -> bool:
    """Complete Google OAuth flow (accounts.google.com sign-in page)."""
    try:
        await page.wait_for_load_state("domcontentloaded", timeout=10000)

        # Enter email
        email_input = page.locator('input[type="email"]')
        if await email_input.count() > 0:
            await slow_type(page, 'input[type="email"]', email, delay=60)
            await page.wait_for_timeout(500)
            next_btn = page.locator('#identifierNext, button:has-text("Next")')
            if await next_btn.count() > 0:
                await next_btn.first.click()
                await page.wait_for_timeout(2000)

        # Enter password
        pwd_input = page.locator('input[type="password"]')
        if await pwd_input.count() > 0:
            await slow_type(page, 'input[type="password"]', password, delay=60)
            await page.wait_for_timeout(500)
            pwd_next = page.locator('#passwordNext, button:has-text("Next")')
            if await pwd_next.count() > 0:
                await pwd_next.first.click()
                await page.wait_for_load_state("networkidle", timeout=15000)
            return True

    except Exception:
        pass
    return False
