"""LinkedIn Easy Apply automation."""
from __future__ import annotations

import re
from urllib.parse import quote_plus

from ..browser import new_context, slow_type, human_click, google_oauth_login
from ..config import Config
from ..ai_helper import answer_application_question
from .base import BasePlatform, JobListing


class LinkedInPlatform(BasePlatform):
    name = "linkedin"

    async def _login(self, context) -> bool:
        email = Config.email_for("linkedin")
        password = Config.password_for("linkedin")
        if not email or not password:
            return False
        page = await context.new_page()
        try:
            await page.goto("https://www.linkedin.com/login", timeout=30000)
            await page.wait_for_load_state("domcontentloaded")

            # Try "Sign in with Google" first
            google_btn = page.locator('a[href*="google"], button:has-text("Google")')
            if await google_btn.count() > 0:
                await google_btn.first.click()
                await page.wait_for_timeout(2000)
                if "accounts.google.com" in page.url:
                    await google_oauth_login(page, email, password)
                    await page.wait_for_load_state("networkidle", timeout=20000)
                    if "linkedin.com/feed" in page.url or "linkedin.com/in/" in page.url:
                        return True

            # Fallback: direct email/password login
            await page.goto("https://www.linkedin.com/login", timeout=20000)
            await slow_type(page, '#username', email)
            await slow_type(page, '#password', password)
            await human_click(page, 'button[type="submit"]')
            await page.wait_for_load_state("networkidle", timeout=20000)
            return "feed" in page.url or "/in/" in page.url or "mynetwork" in page.url
        except Exception:
            return False
        finally:
            await page.close()

    async def search(self, keywords: str, location: str, max_results: int = 25) -> list[JobListing]:
        jobs: list[JobListing] = []
        async with new_context() as ctx:
            await self._login(ctx)
            page = await ctx.new_page()
            kw = quote_plus(keywords)
            loc = quote_plus(location)
            url = (
                f"https://www.linkedin.com/jobs/search/?keywords={kw}"
                f"&location={loc}&f_AL=true&sortBy=DD"
            )
            await page.goto(url, timeout=30000)
            await page.wait_for_load_state("domcontentloaded")
            await page.wait_for_timeout(3000)

            for _ in range(3):
                await page.keyboard.press("End")
                await page.wait_for_timeout(1000)

            cards = await page.query_selector_all('.job-search-card, [data-job-id]')
            for card in cards[:max_results]:
                try:
                    job_id = await card.get_attribute("data-job-id") or ""
                    title_el = await card.query_selector('.job-search-card__title, h3')
                    company_el = await card.query_selector('.job-search-card__company-name, h4')
                    location_el = await card.query_selector('.job-search-card__location')
                    link_el = await card.query_selector('a[href*="/jobs/"]')
                    title = await title_el.inner_text() if title_el else "Unknown"
                    company = await company_el.inner_text() if company_el else "Unknown"
                    loc_text = await location_el.inner_text() if location_el else ""
                    href = await link_el.get_attribute("href") if link_el else ""
                    if not job_id and href:
                        m = re.search(r"/jobs/view/(\d+)", href)
                        if m:
                            job_id = m.group(1)
                    if not job_id:
                        continue
                    jobs.append(JobListing(
                        platform=self.name, job_id=job_id,
                        title=title.strip(), company=company.strip(),
                        location=loc_text.strip(),
                        url=f"https://www.linkedin.com/jobs/view/{job_id}/",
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
                desc_el = await page.query_selector('.job-view-layout, #job-details')
                if desc_el:
                    job.description = await desc_el.inner_text()
                easy_btn = page.locator('button:has-text("Easy Apply")')
                if await easy_btn.count() == 0:
                    return False
                await easy_btn.first.click()
                await page.wait_for_timeout(2000)
                return await self._fill_modal(page, resume_path, cover_letter, resume_data)
            except Exception:
                return False
            finally:
                await page.close()

    async def _fill_modal(self, page, resume_path, cover_letter, resume_data) -> bool:
        for _ in range(12):
            await page.wait_for_timeout(1500)

            file_input = page.locator('input[type="file"]')
            if await file_input.count() > 0:
                await file_input.first.set_input_files(resume_path)
                await page.wait_for_timeout(1000)

            cl = page.locator('textarea[name*="coverLetter"], textarea[placeholder*="cover"]')
            if await cl.count() > 0 and not await cl.first.input_value():
                await cl.first.fill(cover_letter[:2000])

            text_inputs = page.locator('input[type="text"]:visible, input[type="number"]:visible')
            for i in range(await text_inputs.count()):
                inp = text_inputs.nth(i)
                if await inp.input_value():
                    continue
                label_text = await _get_label(page, inp)
                if label_text:
                    val = answer_application_question(label_text, resume_data)
                    await inp.fill(val[:200])

            textareas = page.locator('textarea:visible')
            for i in range(await textareas.count()):
                ta = textareas.nth(i)
                if await ta.input_value():
                    continue
                label_text = await _get_label(page, ta)
                if label_text:
                    val = answer_application_question(label_text, resume_data)
                    await ta.fill(val[:500])

            selects = page.locator('select:visible')
            for i in range(await selects.count()):
                sel = selects.nth(i)
                if await sel.input_value():
                    continue
                opts = await sel.locator("option").all()
                for opt in opts:
                    v = await opt.get_attribute("value")
                    if v and v not in ("", "Select an option", "-- Select --"):
                        await sel.select_option(value=v)
                        break

            radios = page.locator('input[type="radio"]:visible')
            if await radios.count() > 0:
                yes = page.locator('input[type="radio"][value*="yes" i], input[type="radio"][value*="true" i]')
                target = yes.first if await yes.count() > 0 else radios.first
                await target.check()

            next_btn = page.locator(
                'button:has-text("Next"), button:has-text("Review"), '
                'button:has-text("Submit application"), button:has-text("Done")'
            )
            if await next_btn.count() == 0:
                break
            btn_text = (await next_btn.first.inner_text()).lower()
            await next_btn.first.click()
            if "submit" in btn_text:
                await page.wait_for_timeout(2000)
                return True

        content = await page.content()
        return "application submitted" in content.lower() or "applied" in content.lower()


async def _get_label(page, element) -> str:
    try:
        el_id = await element.get_attribute("id")
        if el_id:
            label = page.locator(f'label[for="{el_id}"]')
            if await label.count() > 0:
                return await label.inner_text()
        aria = await element.get_attribute("aria-label")
        if aria:
            return aria
        placeholder = await element.get_attribute("placeholder")
        if placeholder:
            return placeholder
    except Exception:
        pass
    return ""
