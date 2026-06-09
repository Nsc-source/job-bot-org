"""Dice.com job search and apply automation."""
from __future__ import annotations

import hashlib
from urllib.parse import quote_plus

from ..browser import new_context, slow_type, human_click
from ..config import Config
from ..ai_helper import answer_application_question
from .base import BasePlatform, JobListing


class DicePlatform(BasePlatform):
    name = "dice"

    async def _login(self, context) -> bool:
        if not Config.DICE_EMAIL or not Config.DICE_PASSWORD:
            return False
        page = await context.new_page()
        try:
            await page.goto("https://www.dice.com/dashboard/login", timeout=30000)
            await slow_type(page, 'input[name="email"]', Config.DICE_EMAIL)
            await slow_type(page, 'input[name="password"]', Config.DICE_PASSWORD)
            await human_click(page, 'button[type="submit"]')
            await page.wait_for_load_state("networkidle", timeout=20000)
            return "dashboard" in page.url or "/home" in page.url
        except Exception:
            return False
        finally:
            await page.close()

    async def search(self, keywords: str, location: str, max_results: int = 25) -> list[JobListing]:
        jobs: list[JobListing] = []
        async with new_context() as ctx:
            page = await ctx.new_page()
            kw = quote_plus(keywords)
            loc = quote_plus(location)
            url = f"https://www.dice.com/jobs?q={kw}&location={loc}&radius=30&radiusUnit=mi&page=1&pageSize=50&filters.postedDate=ONE_WEEK&language=en"
            await page.goto(url, timeout=30000)
            await page.wait_for_load_state("domcontentloaded")
            await page.wait_for_timeout(3000)

            cards = await page.query_selector_all('dhi-search-card, [data-cy="card"]')
            for card in cards[:max_results]:
                try:
                    title_el = await card.query_selector('a[data-cy="card-title-link"], h5')
                    company_el = await card.query_selector('[data-cy="card-company"]')
                    location_el = await card.query_selector('[data-cy="card-location"]')
                    link_el = await card.query_selector('a[href*="/job-detail/"]')
                    title = await title_el.inner_text() if title_el else "Unknown"
                    company = await company_el.inner_text() if company_el else "Unknown"
                    loc_text = await location_el.inner_text() if location_el else ""
                    href = await link_el.get_attribute("href") if link_el else ""
                    full_url = href if href.startswith("http") else f"https://www.dice.com{href}"
                    job_id = hashlib.md5(full_url.encode()).hexdigest()[:12]
                    jobs.append(JobListing(
                        platform=self.name,
                        job_id=job_id,
                        title=title.strip(),
                        company=company.strip(),
                        location=loc_text.strip(),
                        url=full_url,
                        easy_apply=True,
                    ))
                except Exception:
                    continue
            await page.close()
        return jobs

    async def apply(self, job: JobListing, resume_path: str, cover_letter: str, resume_data) -> bool:
        async with new_context() as ctx:
            logged_in = await self._login(ctx)
            if not logged_in:
                return False
            page = await ctx.new_page()
            try:
                await page.goto(job.url, timeout=25000)
                await page.wait_for_load_state("domcontentloaded")
                await page.wait_for_timeout(2000)

                desc_el = await page.query_selector('#jobDescription, [data-cy="job-description"]')
                if desc_el:
                    job.description = await desc_el.inner_text()

                apply_btn = page.locator('apply-button-wc, button:has-text("Easy Apply"), button:has-text("Apply Now")')
                if await apply_btn.count() == 0:
                    return False
                await apply_btn.first.click()
                await page.wait_for_timeout(2000)

                return await self._fill_form(page, resume_path, cover_letter, resume_data)
            except Exception:
                return False
            finally:
                await page.close()

    async def _fill_form(self, page, resume_path, cover_letter, resume_data) -> bool:
        for _ in range(10):
            await page.wait_for_timeout(1500)

            file_input = page.locator('input[type="file"]')
            if await file_input.count() > 0:
                await file_input.first.set_input_files(resume_path)
                await page.wait_for_timeout(1000)

            text_inputs = page.locator('input[type="text"]:visible, input[type="tel"]:visible, textarea:visible')
            for i in range(await text_inputs.count()):
                inp = text_inputs.nth(i)
                if await inp.input_value():
                    continue
                placeholder = await inp.get_attribute("placeholder") or ""
                aria_label = await inp.get_attribute("aria-label") or ""
                question = placeholder or aria_label
                if question:
                    ans = answer_application_question(question, resume_data)
                    await inp.fill(ans[:300])

            next_btn = page.locator(
                'button:has-text("Next"), button:has-text("Continue"), '
                'button:has-text("Submit"), button:has-text("Apply")'
            )
            if await next_btn.count() == 0:
                break
            btn_text = (await next_btn.first.inner_text()).lower()
            await next_btn.first.click()
            if any(w in btn_text for w in ("submit", "apply", "send")):
                await page.wait_for_timeout(2000)
                return True

        return "successfully applied" in (await page.content()).lower()
