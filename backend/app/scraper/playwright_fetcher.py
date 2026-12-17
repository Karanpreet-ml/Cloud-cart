"""
Playwright-based Page Fetcher.
Navigates to authorized Amazon & Flipkart listing pages using headless Chromium.
Features strict SSRF validation, safe redirect checks, and structured extraction logging.
"""
import time
import logging
from typing import Optional, Tuple
from playwright.sync_api import sync_playwright, Browser, Page, TimeoutError as PlaywrightTimeoutError

from app.scraper import config
from app.scraper.validator import MarketplaceURLValidator, URLValidationError

logger = logging.getLogger("cloudcart.scraper.fetcher")


class PlaywrightFetcher:
    """
    Modular page fetcher using Playwright sync API.
    Handles browser launch, realistic browser contexts, navigation, and HTML extraction
    with strict security validation against SSRF and unsafe redirects.
    """

    def __init__(self, headless: bool = config.HEADLESS):
        self.headless = headless

    def fetch_page_html(self, url: str) -> Tuple[Optional[str], Optional[str]]:
        """
        Navigates to the specified URL using Playwright Chromium and returns (html_content, error_message).
        Validates the URL prior to navigation and verifies redirects to prevent SSRF.
        """
        # Step 1: Pre-navigation URL security validation
        try:
            valid_url, platform = MarketplaceURLValidator.validate_url(url)
        except URLValidationError as uve:
            logger.warning(f"Security validation blocked navigation to URL: {uve}")
            return None, f"Security validation failed: {str(uve)}"
        except Exception as e:
            logger.error(f"Unexpected error validating URL: {e}")
            return None, f"URL validation error: {str(e)}"

        logger.info(f"Initiating Playwright navigation to [{platform}]: {valid_url}")
        start_time = time.time()

        with sync_playwright() as p:
            browser: Optional[Browser] = None
            try:
                browser = p.chromium.launch(
                    headless=self.headless,
                    args=[
                        "--disable-blink-features=AutomationControlled",
                        "--no-sandbox",
                        "--disable-setuid-sandbox",
                        "--disable-dev-shm-usage",
                    ],
                )

                context = browser.new_context(
                    user_agent=config.USER_AGENT,
                    viewport=config.VIEWPORT,
                    locale="en-US",
                    timezone_id="Asia/Kolkata",
                )

                # Set extra standard HTTP headers
                context.set_extra_http_headers({
                    "Accept-Language": "en-US,en;q=0.9",
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
                    "Upgrade-Insecure-Requests": "1",
                })

                page: Page = context.new_page()
                page.set_default_timeout(config.PAGE_TIMEOUT_MS)
                page.set_default_navigation_timeout(config.NAVIGATION_TIMEOUT_MS)

                # Navigate to target page
                status_code = 200
                try:
                    response = page.goto(valid_url, wait_until="domcontentloaded", timeout=config.NAVIGATION_TIMEOUT_MS)
                    if response:
                        status_code = response.status
                except PlaywrightTimeoutError:
                    logger.warning("domcontentloaded timeout; attempting to inspect available page DOM...")
                    html_candidate = page.content()
                    if html_candidate and len(html_candidate) > 2000:
                        status_code = 200
                    else:
                        raise

                # Post-navigation SSRF check: ensure page did not redirect to internal/disallowed address
                final_url = page.url
                try:
                    MarketplaceURLValidator.validate_url(final_url)
                except URLValidationError as uve:
                    logger.error(f"Post-navigation redirect was blocked by SSRF policy: {final_url} ({uve})")
                    return None, f"Unsafe redirect blocked: {str(uve)}"

                # Wait briefly for hydrated marketplace cards / PDP content, then scroll for lazy images
                try:
                    page.wait_for_selector(
                        "div[data-id], div[data-asin], a[href*='/p/'], a[href*='/dp/'], h1",
                        timeout=5000,
                    )
                except Exception:
                    pass

                try:
                    page.evaluate("window.scrollBy(0, 900)")
                    time.sleep(0.9)
                    page.evaluate("window.scrollBy(0, 900)")
                    time.sleep(0.8)
                except Exception:
                    time.sleep(1.0)

                html = page.content()
                duration = round(time.time() - start_time, 2)

                # Anti-bot detection
                if (
                    "Type the characters you see in this image" in html
                    or "Enter the characters you see below" in html
                    or "/errors/validateCaptcha" in html
                ):
                    logger.warning(f"Anti-bot challenge detected on target page ({valid_url}) after {duration}s.")
                    return None, "Marketplace anti-bot challenge detected on target page. Access restricted."

                if status_code >= 400:
                    logger.warning(f"Target page returned HTTP {status_code} ({valid_url})")
                    return None, f"Target page returned HTTP error code {status_code}."

                logger.info(
                    f"Successfully retrieved HTML from {platform} ({len(html)} bytes in {duration}s).",
                    extra={
                        "platform": platform,
                        "url": valid_url,
                        "bytes": len(html),
                        "duration_seconds": duration,
                        "status_code": status_code,
                    }
                )
                return html, None

            except PlaywrightTimeoutError as te:
                err_msg = f"Timeout navigating to target page ({config.PAGE_TIMEOUT_MS}ms): {str(te)}"
                logger.error(err_msg)
                return None, err_msg
            except Exception as exc:
                err_msg = f"Extraction error during Playwright navigation: {str(exc)}"
                logger.error(err_msg, exc_info=True)
                return None, err_msg
            finally:
                if browser:
                    browser.close()
