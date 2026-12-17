"""
CloudCart Modular Product Scraper Package.
"""
from app.scraper.config import AMAZON_TARGET_URL
from app.scraper.playwright_fetcher import PlaywrightFetcher
from app.scraper.parser import AmazonParser
from app.scraper.duplicate_detector import DuplicateDetector, DuplicateCheckResult
from app.scraper.pipeline import ImportPipeline
from app.scraper.validator import MarketplaceURLValidator, URLValidationError

__all__ = [
    "AMAZON_TARGET_URL",
    "PlaywrightFetcher",
    "AmazonParser",
    "DuplicateDetector",
    "DuplicateCheckResult",
    "ImportPipeline",
    "MarketplaceURLValidator",
    "URLValidationError",
]
