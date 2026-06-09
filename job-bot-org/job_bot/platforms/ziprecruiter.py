"""ZipRecruiter 1-click and standard apply automation."""
from __future__ import annotations

from urllib.parse import quote_plus

from ..browser import new_context, slow_type, human_click
from ..config import Config
from ..ai_helper import answer_application_question
from .base import BasePlatform, JobListing


class ZipRecruiterPlatform(BasePlatform):
    name = "ziprecruiter"

    async def _login(self, context) -> bool:
        if not Config.ZIPRECRUITER_EMAIL or not Config.ZIPRECRUITER_PASSWORD:
            return False
        page = await context.new_page()
        try:
            await page.goto("https://www.ziprecruiter.com/login", timeout=30000)
            await slow_type(page, 'input[name="email"]', Config.ZIPRECRUITER_EMAIL)
            await slow_type(page, 'input[name="password"]', Config.ZIPRECRUITER_PASSWORD)
            await human_click(page, 'button[type="submit"]')
            await page.wait_for_load_state("networkidle", timeout=20000)
            return "dashboard" in page.url or "candidate" in page.url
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
            url = f"https://www.ziprecruiter.com/jobs-search?search={kw}&location={loc}&days=7"
            await page.goto(url, timeout=30000)
            await page.wait_for_load_state("domcontentloaded")
            await page.wait_for_timeout(2000)

            cards = await page.query_selector_all('[data-job-id], .job_item, article[class*="job"]')
            for card in cards[:max_results]:
                try:
                    job_id = await card.get_attribute("data-job-id") or ""
                    title_el = await card.query_selector('h2, [class*="title"]')
                    company_el = await card.query_selector('[class*="company"]')
                    location_el = await card.query_selector('[class*="location"]')
                    link_el = await card.query_selector('a[href*="/jobs/"]')
                    title = await title_el.inner_text() if title_el else "Unknown"
                    company = await company_el.inner_text() if company_el else "Unknown"
                    loc_text = await location_el.inner_text() if location_el else ""
                    href = await link_el.get_attribute("href") if link_el else ""
                    if not job_id:
                        import re
                        m = re.search(r"[?&]job_id=([^&]+)", href)
                        if m:
                            job_id = m.group(1)
                        else:
                            import hashlib
                            job_id = hashlib.md5(href.encode()).hexdigest()[:12]
                    jobs.append(JobListing(
                        platform=self.name,
                        job_id=job_id,
                        title=title.strip(),
                        company=company.strip(),
                        location=loc_text.strip(),
                        url=href if href.startswith("http") else f"https://www.ziprecruiter.com{href}",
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
                await page.wait_for_timeout(1500)

                # Grab description
                desc_el = await page.query_selector('[class*="description"], [class*="jobDesc"]')
                if desc_el:
                    job.description = await desc_el.inner_text()

                # 1-Click apply
                one_click = page.locator('button:has-text("1-Click Apply"), button:has-text("Quick Apply")')
                if await one_click.count() > 0:
                    await one_click.first.click()
                    await page.wait_for_timeout(2500)
                    content = await page.content()
                    return "applied" in content.lower() or "thank you" in content.lower()

                # Standard apply
                apply_btn = page.locator('button:has-text("Apply"), a:has-text("Apply Now")')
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
            await page.wait_for_timeout(1200)

            file_input = page.locator('input[type="file"]')
            if await file_input.count() > 0:
                await file_input.first.set_input_files(resume_path)
                await page.wait_for_timeout(800)

            cl = page.locator('textarea[name*="cover"], textarea[placeholder*="cover"]')
            if await cl.count() > 0 and not await cl.first.input_value():
                await cl.first.fill(cover_letter[:2000])

            text_fields = page.locator('input[type="text"]:visible, input[type="tel"]:visible')
            for i in range(await text_fields.count()):
                inp = text_fields.nth(i)
                if await inp.input_value():
                    continue
                placeholder = await inp.get_attribute("placeholder") or ""
                if placeholder:
                    ans = answer_application_question(placeholder, resume_data)
                    await inp.fill(ans[:200])

            next_btn = page.locator('button:has-text("Next"), button:has-text("Submit"), button:has-text("Apply")')
            if await next_btn.count() == 0:
                break
            btn_text = (await next_btn.first.inner_text()).lower()
            await next_btn.first.click()
            if "submit" in btn_text or "apply" in btn_text:
                await page.wait_for_timeout(2000)
                return True

        return "thank you" in (await page.content()).lower()
