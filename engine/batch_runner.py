"""
Autonomous Multi-Platform Batch & Overnight Job Runner.
Iterates through search results across LinkedIn, Naukri, Indeed, and Wellfound,
filters out blacklisted companies, and applies automatically with human pacing.
Provides live telemetry via log callbacks to Web Studio and CLI.
"""

import asyncio
import random
import re
import urllib.parse
from typing import Dict, Any, List, Optional, Union, Callable
from playwright.async_api import Page
from adapters.base_adapter import BaseAdapter
from adapters.linkedin_adapter import LinkedInAdapter
from core.storage import ApplicationStore
from core.stealth import StealthDriver


class BatchRunner:
    def __init__(
        self,
        adapters: Union[Dict[str, BaseAdapter], LinkedInAdapter],
        storage: ApplicationStore,
        stealth: StealthDriver,
        settings: Dict[str, Any],
        log_callback: Optional[Callable] = None
    ):
        if isinstance(adapters, dict):
            self.adapters = adapters
        else:
            self.adapters = {"linkedin": adapters}

        self.storage = storage
        self.stealth = stealth
        self.settings = settings
        self.log_callback = log_callback

        self.limits = settings.get("limits", {})
        self.max_daily = self.limits.get("max_daily_applications", 35)
        self.min_pause = self.limits.get("pause_between_applications_min_sec", 15)
        self.max_pause = self.limits.get("pause_between_applications_max_sec", 30)

        self.filters = settings.get("filters", {})
        self.blacklist_companies = [c.lower() for c in self.filters.get("blacklist_companies", [])]
        self.blacklist_titles = [t.lower() for t in self.filters.get("blacklist_title_keywords", [])]

    async def log(self, message: str, level: str = "info"):
        """Logs to stdout and broadcasts to Web Studio WebSocket clients."""
        print(message)
        if self.log_callback:
            try:
                res = self.log_callback(message, level=level)
                if asyncio.iscoroutine(res):
                    await res
            except Exception:
                pass

    async def run_batch_search(
        self,
        page: Page,
        platform: str = "all",
        keywords: str = "Flutter Developer",
        location: str = "Remote",
        mode: str = "autonomous",
        max_jobs: int = 20
    ) -> List[Dict[str, Any]]:
        """
        Runs batch search for a specific platform or distributes across all supported platforms.
        """
        platform = platform.lower().strip()
        all_results = []

        if platform == "all":
            enabled_platforms = ["linkedin", "naukri", "indeed", "wellfound"]
            per_platform = max(1, max_jobs // len(enabled_platforms))

            for plat in enabled_platforms:
                if len(all_results) >= max_jobs:
                    break
                remaining = max_jobs - len(all_results)
                limit = min(per_platform, remaining)
                await self.log(f"\n🔄 [Multi-Platform] Starting {plat.upper()} batch (Target: {limit})...", level="info")

                if plat == "linkedin":
                    res = await self.run_linkedin_search(page, keywords, location, mode, limit)
                elif plat == "naukri":
                    res = await self.run_naukri_search(page, keywords, location, mode, limit)
                elif plat == "indeed":
                    res = await self.run_indeed_search(page, keywords, location, mode, limit)
                elif plat == "wellfound":
                    res = await self.run_wellfound_search(page, keywords, location, mode, limit)
                else:
                    res = []

                all_results.extend(res)
                await asyncio.sleep(random.uniform(4.0, 7.0))

            return all_results

        elif platform == "naukri":
            return await self.run_naukri_search(page, keywords, location, mode, max_jobs)
        elif platform == "indeed":
            return await self.run_indeed_search(page, keywords, location, mode, max_jobs)
        elif platform == "wellfound":
            return await self.run_wellfound_search(page, keywords, location, mode, max_jobs)
        else:
            return await self.run_linkedin_search(page, keywords, location, mode, max_jobs)

    async def run_linkedin_search(
        self,
        page: Page,
        keywords: str = "Flutter Developer",
        location: str = "Remote",
        mode: str = "autonomous",
        max_jobs: int = 25
    ) -> List[Dict[str, Any]]:
        adapter = self.adapters.get("linkedin")
        if not adapter:
            await self.log("⚠️ LinkedIn adapter not registered.", level="warning")
            return []

        encoded_kw = urllib.parse.quote_plus(keywords)
        encoded_loc = urllib.parse.quote_plus(location)
        # Use past week (r604800) instead of past 24h to ensure an abundant pool of Easy Apply jobs
        search_url = (
            f"https://www.linkedin.com/jobs/search/?"
            f"keywords={encoded_kw}&location={encoded_loc}&f_AL=true&f_TPR=r604800"
        )

        await self.log(f"🌐 Navigating to LinkedIn Search: {keywords} ({location}) [Easy Apply]", level="info")
        await page.goto(search_url, wait_until="domcontentloaded")
        await asyncio.sleep(3.5)

        results = []
        applied_today = self.storage.get_today_application_count()

        if applied_today >= self.max_daily:
            await self.log(f"🛑 Daily limit reached ({applied_today}/{self.max_daily}). Stopping to keep account safe.", level="warning")
            return results

        page_num = 1
        max_pages = 5

        while page_num <= max_pages and applied_today < self.max_daily and len(results) < max_jobs:
            await self.stealth.smooth_scroll(page, 600)
            await asyncio.sleep(1.5)

            cards = await page.locator("div.job-card-container, li.jobs-search-results__list-item").all()
            await self.log(f"📄 LinkedIn Page {page_num}: Found {len(cards)} job cards.", level="info")

            if not cards:
                break

            for card in cards:
                if applied_today >= self.max_daily or len(results) >= max_jobs:
                    break

                try:
                    title_elem = card.locator("a.job-card-list__title, a.job-card-container__link, strong, .artdeco-entity-lockup__title").first
                    comp_elem = card.locator("span.job-card-container__primary-description, .artdeco-entity-lockup__subtitle, a[class*='company']").first

                    title = (await title_elem.inner_text()).strip() if await title_elem.is_visible() else "Flutter Developer"
                    company = (await comp_elem.inner_text()).strip() if await comp_elem.is_visible() else "Company"

                    if any(b in company.lower() for b in self.blacklist_companies) or any(t in title.lower() for t in self.blacklist_titles):
                        await self.log(f"⏭️ Skipping blacklisted: {title} at {company}", level="warning")
                        continue

                    # Extract unique job ID / URL
                    job_id = await card.get_attribute("data-job-id") or await card.get_attribute("data-occludable-job-id")
                    card_href = await title_elem.get_attribute("href") if await title_elem.is_visible() else None
                    if card_href and "/jobs/view/" in card_href:
                        m = re.search(r'(/jobs/view/\d+)', card_href)
                        job_url = f"https://www.linkedin.com{m.group(1)}/" if m else card_href
                    elif job_id:
                        job_url = f"https://www.linkedin.com/jobs/view/{job_id}/"
                    else:
                        job_url = f"https://www.linkedin.com/jobs/search/?currentJobId={title.replace(' ', '_')}"

                    if self.storage.has_applied(job_url, job_id=job_id):
                        await self.log(f"ℹ️ Already applied previously: {title} at {company}. Skipping.", level="info")
                        continue

                    await self.log(f"👉 [{len(results) + 1}/{max_jobs}] Inspecting LinkedIn: {title} at {company}", level="info")
                    await self.stealth.human_click(page, title_elem if await title_elem.is_visible() else card)
                    await asyncio.sleep(random.uniform(2.0, 3.5))

                    res = await adapter.process_application(page, mode=mode)
                    status = res.get("status", "FAILED")
                    msg = res.get("message", "")

                    if status in ["SUBMITTED", "AUTOFILLED_PENDING_REVIEW"]:
                        await self.log(f"🎉 {title} at {company}: {msg}", level="success")
                        self.storage.log_application(
                            platform="linkedin",
                            job_id=job_id,
                            job_title=title,
                            company_name=company,
                            job_url=job_url,
                            status=status,
                            mode=mode,
                            notes=msg
                        )
                        results.append(res)
                        applied_today += 1

                        delay = random.uniform(self.min_pause, self.max_pause)
                        await self.log(f"⏳ Human pacing wait: {delay:.1f}s before next application...", level="info")
                        await asyncio.sleep(delay)
                    else:
                        await self.log(f"   Outcome: {status} - {msg}", level="warning")

                except Exception as e:
                    await self.log(f"⚠️ Error handling LinkedIn card: {e}", level="error")
                    continue

            next_page_btn = page.locator(f"button[aria-label='Page {page_num + 1}']").first
            if await next_page_btn.is_visible():
                page_num += 1
                await self.stealth.human_click(page, next_page_btn)
                await asyncio.sleep(3.0)
            else:
                break

        return results

    async def run_naukri_search(
        self,
        page: Page,
        keywords: str = "Flutter Developer",
        location: str = "Remote",
        mode: str = "autonomous",
        max_jobs: int = 25
    ) -> List[Dict[str, Any]]:
        adapter = self.adapters.get("naukri")
        if not adapter:
            await self.log("⚠️ Naukri adapter not registered.", level="warning")
            return []

        kw_slug = keywords.lower().replace(" ", "-")
        search_url = f"https://www.naukri.com/{kw_slug}-jobs?k={urllib.parse.quote_plus(keywords)}&l={urllib.parse.quote_plus(location)}"

        await self.log(f"🌐 Navigating to Naukri Search: {keywords} ({location})", level="info")
        await page.goto(search_url, wait_until="domcontentloaded")
        await asyncio.sleep(3.5)

        results = []
        applied_today = self.storage.get_today_application_count()

        if applied_today >= self.max_daily:
            await self.log(f"🛑 Daily limit reached ({applied_today}/{self.max_daily}). Stopping.", level="warning")
            return results

        card_selectors = "div.srp-jobtuple-wrapper, article.jobTuple, div.cust-job-tuple"
        cards = await page.locator(card_selectors).all()
        await self.log(f"📄 Found {len(cards)} Naukri job listings.", level="info")

        for card in cards:
            if applied_today >= self.max_daily or len(results) >= max_jobs:
                break

            try:
                title_elem = card.locator("a.title, a[class*='title']").first
                comp_elem = card.locator("a.comp-name, span.comp-name, a[class*='company']").first

                title = (await title_elem.inner_text()).strip() if await title_elem.is_visible() else "Flutter Developer"
                company = (await comp_elem.inner_text()).strip() if await comp_elem.is_visible() else "Company"

                if any(b in company.lower() for b in self.blacklist_companies) or any(t in title.lower() for t in self.blacklist_titles):
                    await self.log(f"⏭️ Skipping blacklisted: {title} at {company}", level="warning")
                    continue

                link_href = await title_elem.get_attribute("href") if await title_elem.is_visible() else None
                if not link_href:
                    continue

                if not link_href.startswith("http"):
                    link_href = f"https://www.naukri.com{link_href}"

                if self.storage.has_applied(link_href):
                    await self.log(f"ℹ️ Already applied previously: {title} at {company}. Skipping.", level="info")
                    continue

                await self.log(f"👉 [{len(results) + 1}/{max_jobs}] Inspecting Naukri: {title} at {company}", level="info")

                job_page = await page.context.new_page()
                try:
                    await job_page.goto(link_href, wait_until="domcontentloaded", timeout=20000)
                    await asyncio.sleep(2.5)

                    res = await adapter.process_application(job_page, mode=mode)
                    status = res.get("status", "FAILED")
                    msg = res.get("message", "")

                    if status in ["SUBMITTED", "AUTOFILLED_PENDING_REVIEW"]:
                        await self.log(f"🎉 {title} at {company}: {msg}", level="success")
                        self.storage.log_application(
                            platform="naukri",
                            job_title=title,
                            company_name=company,
                            job_url=link_href,
                            status=status,
                            mode=mode,
                            notes=msg
                        )
                        results.append(res)
                        applied_today += 1

                        if mode == "autonomous":
                            await job_page.close()
                        else:
                            await self.log("   ✨ Review tab left open in Chrome for 1-click confirmation!", level="info")

                        delay = random.uniform(self.min_pause, self.max_pause)
                        await self.log(f"⏳ Human pacing wait: {delay:.1f}s before next application...", level="info")
                        await asyncio.sleep(delay)
                    else:
                        await self.log(f"   Outcome: {status} - {msg}", level="warning")
                        await job_page.close()

                except Exception as inner_e:
                    await self.log(f"⚠️ Error applying to Naukri listing: {inner_e}", level="error")
                    await job_page.close()

            except Exception as e:
                await self.log(f"⚠️ Error handling Naukri card: {e}", level="error")
                continue

        return results

    async def run_indeed_search(
        self,
        page: Page,
        keywords: str = "Flutter Developer",
        location: str = "Remote",
        mode: str = "autonomous",
        max_jobs: int = 25
    ) -> List[Dict[str, Any]]:
        adapter = self.adapters.get("indeed")
        if not adapter:
            await self.log("⚠️ Indeed adapter not registered.", level="warning")
            return []

        encoded_kw = urllib.parse.quote_plus(keywords)
        encoded_loc = urllib.parse.quote_plus(location)
        # Use &iafilter=1 to specifically filter for Indeed Apply / Easily Apply jobs!
        search_url = f"https://in.indeed.com/jobs?q={encoded_kw}&l={encoded_loc}&iafilter=1"

        await self.log(f"🌐 Navigating to Indeed Search: {keywords} ({location}) [Easily Apply]", level="info")
        await page.goto(search_url, wait_until="domcontentloaded")
        await asyncio.sleep(3.5)

        results = []
        applied_today = self.storage.get_today_application_count()

        if applied_today >= self.max_daily:
            await self.log(f"🛑 Daily limit reached ({applied_today}/{self.max_daily}). Stopping.", level="warning")
            return results

        cards = await page.locator("div.job_seen_beacon, div.cardOutline, div[data-jk]").all()
        await self.log(f"📄 Found {len(cards)} Indeed job listings.", level="info")

        for card in cards:
            if applied_today >= self.max_daily or len(results) >= max_jobs:
                break

            try:
                jk = await card.get_attribute("data-jk")
                title_elem = card.locator("h2.jobTitle span, a.jcs-JobTitle, a[id^='job_']").first
                comp_elem = card.locator("span.companyName, span[data-testid='company-name']").first

                title = (await title_elem.inner_text()).strip() if await title_elem.is_visible() else "Job"
                company = (await comp_elem.inner_text()).strip() if await comp_elem.is_visible() else "Company"

                if any(b in company.lower() for b in self.blacklist_companies) or any(t in title.lower() for t in self.blacklist_titles):
                    await self.log(f"⏭️ Skipping blacklisted: {title} at {company}", level="warning")
                    continue

                if not jk:
                    link = card.locator("a[data-jk]").first
                    jk = await link.get_attribute("data-jk") if await link.is_visible() else None

                job_url = f"https://in.indeed.com/viewjob?jk={jk}" if jk else f"https://in.indeed.com/jobs?q={encoded_kw}&vjk={title.replace(' ', '_')}"

                if self.storage.has_applied(job_url, job_id=jk):
                    await self.log(f"ℹ️ Already applied previously: {title} at {company}. Skipping.", level="info")
                    continue

                await self.log(f"👉 [{len(results) + 1}/{max_jobs}] Inspecting Indeed: {title} at {company}", level="info")
                await self.stealth.human_click(page, title_elem if await title_elem.is_visible() else card)
                await asyncio.sleep(random.uniform(2.5, 4.0))

                res = await adapter.process_application(page, mode=mode)
                status = res.get("status", "FAILED")
                msg = res.get("message", "")

                if status in ["SUBMITTED", "AUTOFILLED_PENDING_REVIEW"]:
                    await self.log(f"🎉 {title} at {company}: {msg}", level="success")
                    self.storage.log_application(
                        platform="indeed",
                        job_id=jk,
                        job_title=title,
                        company_name=company,
                        job_url=job_url,
                        status=status,
                        mode=mode,
                        notes=msg
                    )
                    results.append(res)
                    applied_today += 1

                    delay = random.uniform(self.min_pause, self.max_pause)
                    await self.log(f"⏳ Human pacing wait: {delay:.1f}s before next application...", level="info")
                    await asyncio.sleep(delay)
                else:
                    await self.log(f"   Outcome: {status} - {msg}", level="warning")

            except Exception as e:
                await self.log(f"⚠️ Error handling Indeed card: {e}", level="error")
                continue

        return results

    async def run_wellfound_search(
        self,
        page: Page,
        keywords: str = "Flutter Developer",
        location: str = "Remote",
        mode: str = "autonomous",
        max_jobs: int = 20
    ) -> List[Dict[str, Any]]:
        adapter = self.adapters.get("wellfound")
        if not adapter:
            await self.log("⚠️ Wellfound adapter not registered.", level="warning")
            return []

        search_url = "https://wellfound.com/jobs"
        await self.log(f"🌐 Navigating to Wellfound Startup Search: {keywords}", level="info")
        await page.goto(search_url, wait_until="domcontentloaded")
        await asyncio.sleep(3.5)

        results = []
        applied_today = self.storage.get_today_application_count()

        if applied_today >= self.max_daily:
            await self.log(f"🛑 Daily limit reached ({applied_today}/{self.max_daily}). Stopping.", level="warning")
            return results

        cards = await page.locator("div[data-test='JobListingCard'], div[class*='styles_jobListing']").all()
        await self.log(f"📄 Found {len(cards)} Wellfound startup roles.", level="info")

        for card in cards:
            if applied_today >= self.max_daily or len(results) >= max_jobs:
                break

            try:
                title_elem = card.locator("a[data-test='JobListingTitle'], h2").first
                comp_elem = card.locator("a[data-test='StartupName']").first

                title = (await title_elem.inner_text()).strip() if await title_elem.is_visible() else "Flutter Developer"
                company = (await comp_elem.inner_text()).strip() if await comp_elem.is_visible() else "Startup"

                if any(b in company.lower() for b in self.blacklist_companies) or any(t in title.lower() for t in self.blacklist_titles):
                    await self.log(f"⏭️ Skipping blacklisted: {title} at {company}", level="warning")
                    continue

                href = await title_elem.get_attribute("href") if await title_elem.is_visible() else None
                job_url = f"https://wellfound.com{href}" if href and href.startswith("/") else (href or page.url)

                if self.storage.has_applied(job_url):
                    await self.log(f"ℹ️ Already applied previously: {title} at {company}. Skipping.", level="info")
                    continue

                await self.log(f"👉 [{len(results) + 1}/{max_jobs}] Inspecting Wellfound: {title} at {company}", level="info")
                await self.stealth.human_click(page, title_elem if await title_elem.is_visible() else card)
                await asyncio.sleep(random.uniform(2.0, 3.5))

                res = await adapter.process_application(page, mode=mode)
                status = res.get("status", "FAILED")
                msg = res.get("message", "")

                if status in ["SUBMITTED", "AUTOFILLED_PENDING_REVIEW"]:
                    await self.log(f"🎉 {title} at {company}: {msg}", level="success")
                    self.storage.log_application(
                        platform="wellfound",
                        job_title=title,
                        company_name=company,
                        job_url=job_url,
                        status=status,
                        mode=mode,
                        notes=msg
                    )
                    results.append(res)
                    applied_today += 1

                    delay = random.uniform(self.min_pause, self.max_pause)
                    await self.log(f"⏳ Human pacing wait: {delay:.1f}s before next application...", level="info")
                    await asyncio.sleep(delay)
                else:
                    await self.log(f"   Outcome: {status} - {msg}", level="warning")

            except Exception as e:
                await self.log(f"⚠️ Error handling Wellfound card: {e}", level="error")
                continue

        return results
