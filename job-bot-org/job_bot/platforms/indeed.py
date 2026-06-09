"""Indeed job search and Easy Apply automation."""
from __future__ import annotations

import re
from urllib.parse import quote_plus

from ..browser import new_context, slow_type, human_click, google_oauth_login
from ..config import Config
from ..ai_helper import answer_application_question
from .base import BasePlatform, JobListing


class IndeedPlatform(BasePlatform):
    name = "indeed"

    async def _login(self, context) -> bool:
        email = Config.email_for("indeed")
        password = Config.password_for("indeed")
        if not email or not password:
            return False
        page = await context.new_page()
        try:
            await page.goto("https://secure.indeed.com/account/login", timeout=30000)
            await page.wait_for_load_state("domcontentloaded")

            # Try Google sign-in
            google_btn = page.locator('a[href*="google"], button:has-text("Google"), [data-tn-element*="google"]')
            if await google_btn.count() > 0:
                await google_btn.first.click()
                await page.wait_for_timeout(2000)
                if "accounts.google.com" in page.url:
                    await google_oauth_login(page, email, password)
                    await page.wait_for_load_state("networkidle", timeout=20000)
                    if "indeed.com" in page.url and "login" not in page.url:
                        return True

            # Fallback: email/password
            await page.goto("https://secure.indeed.com/account/login", timeout=20000)
            email_inp = page.locator('input[name="__email"], input[type="email"]')
            if await email_inp.count() > 0:
                await slow_type(page, 'input[name="__email"]', email)
                await human_click(page, 'button[type="submit"]')
                await page.wait_for_timeout(1500)
            pwd_inp = page.locator('input[name="__password"], input[type="password"]')
            if await pwd_inp.count() > 0:
                await slow_type(page, 'input[type="password"]', password)
                await human_click(page, 'button[type="submit"]')
                await page.wait_for_load_state("networkidle", timeout=15000)
            return "indeed.com" in page.url and "login" not in page.url
        except Exception:
            return False
        finally:
            await page.close()

    async def search(self, keywords: str, location: str, max_results: int = 25) -> list[JobListing]:
        jobs: list[JobListing] = []
        async with new_context() as ctx:
            page = await ctx.new_page()
            q = quote_plus(keywords)
            l = quote_plus(location)
            url = f"https://in.indeed.com/jobs?q={q}&l={l}&sort=date&limit=50"
            await page.goto(url, timeout=30000)
            await page.wait_for_load_state("domcontentloaded")
            await page.wait_for_timeout(2000)
            cards = await page.query_selector_all('[data-jk]')
            for card in cards[:max_results]:
                try:
                    jk = await card.get_attribute("data-jk")
                    title_el = await card.query_selector('[class*="jobTitle"]')
                    company_el = await card.query_selector('[data-testid="company-name"]')
                    location_el = await card.query_selector('[data-testid="text-location"]')
                    title = await title_el.inner_text() if title_el else "Unknown"
                    company = await company_el.inner_text() if company_el else "Unknown"
                    location_text = await location_el.inner_text() if location_el else ""
                    job_url = f"https://in.indeed.com/viewjob?jk={jk}"
                    jobs.append(JobListing(
                        platform=self.name, job_id=jk,
                        title=title.strip(), company=company.strip(),
                        location=location_text.strip(), url=job_url, easy_apply=True,
                    ))
                except Exception:
                    continue
            await page.close()
        return jobs

    async def _fetch_description(self, context, job: JobListing) -> str:
        page = await context.new_page()
        try:
            await page.goto(job.url, timeout=20000)
            await page.wait_for_load_state("domcontentloaded")
            el = await page.query_selector("#jobDescriptionText")
            if el:
                return await el.inner_text()
        except Exception:
            pass
        finally:
            await page.close()
        return ""

    async def apply(self, job: JobListing, resume_path: str, cover_letter: str, resume_data) -> bool:
        async with new_context() as ctx:
            logged_in = await self._login(ctx)
            if not logged_in:
                return False
            job.description = await self._fetch_description(ctx, job)
            page = await ctx.new_page()
            try:
                await page.goto(job.url, timeout=20000)
                apply_btn = page.locator('button:has-text("Apply"), a:has-text("Apply"), button:has-text("Easily Apply")')
                await apply_btn.first.click(timeout=8000)
                await page.wait_for_load_state("domcontentloaded")
                return await self._fill_application(page, resume_path, cover_letter, resume_data)
            except Exception:
                return False
            finally:
                await page.close()

    async def _fill_application(self, page, resume_path, cover_letter, resume_data) -> bool:
        for _ in range(10):
            await page.wait_for_timeout(1500)
            file_input = page.locator('input[type="file"]')
            if await file_input.count() > 0:
                await file_input.first.set_input_files(resume_path)
                await page.wait_for_timeout(1000)
            cl_area = page.locator('textarea[name*="cover"], textarea[placeholder*="cover"]')
            if await cl_area.count() > 0:
                await cl_area.first.fill(cover_letter)
            inputs = page.locator('input[type="text"]:visible, textarea:visible')
            for i in range(await inputs.count()):
                inp = inputs.nth(i)
                input_id = await inp.get_attribute("id")
                label_text = ""
                if input_id:
                    label = page.locator(f'label[for="{input_id}"]')
                    if await label.count() > 0:
                        label_text = await label.inner_text()
                if label_text and not await inp.input_value():
                    answer = answer_application_question(label_text, resume_data)
                    await inp.fill(answer)
            selects = page.locator("select:visible")
            for i in range(await selects.count()):
                sel = selects.nth(i)
                opts = await sel.locator("option").all()
                if opts and await sel.input_value() == "":
                    for opt in opts:
                        val = await opt.get_attribute("value")
                        if val:
                            await sel.select_option(value=val)
                            break
            next_btn = page.locator(
                'button:has-text("Next"), button:has-text("Continue"), '
                'button:has-text("Submit"), button:has-text("Review")'
            )
            if await next_btn.count() == 0:
                break
            btn_text = await next_btn.first.inner_text()
            await next_btn.first.click()
            if any(word in btn_text.lower() for word in ("submit", "send")):
                await page.wait_for_timeout(2000)
                return True
        content = await page.content()
        return any(kw in content.lower() for kw in ("application submitted", "you applied", "thank you"))
