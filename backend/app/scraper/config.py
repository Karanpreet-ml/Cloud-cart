"""
CloudCart URL-Based Product Scraper Configuration.
Edit this file to configure the target Amazon category or search listing URL.
"""
import os

# ==============================================================================
# 🎯 AMAZON SCRAPER TARGET CONFIGURATION
# Put your Amazon listing / search / category URL here:
# ==============================================================================
AMAZON_TARGET_URL = "https://www.amazon.in/s?k=macbook+air"

# Number of listing pages to scrape (supports pagination where permitted by source)
MAX_PAGES = 1

# Playwright browser settings
HEADLESS = True
PAGE_TIMEOUT_MS = 30000  # 30 seconds
NAVIGATION_TIMEOUT_MS = 45000  # 45 seconds

# Realistic Chrome User-Agent header (zero AI, standard web navigation)
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
)

# Viewport dimensions
VIEWPORT = {"width": 1440, "height": 900}

# Default CloudCart catalog settings for imported products
DEFAULT_CATEGORY_ID = 2  # Default to Laptops (Category ID 2)
DEFAULT_MERCHANT_ID = None  # None for CloudCart Official, or integer seller ID
DEFAULT_STORE_NAME = "Amazon Curated Store"
DEFAULT_STOCK = 25

# Duplicate Detection Settings (Prompt 2)
# RapidFuzz similarity threshold (0 - 100). Higher than this triggers duplicate inspection
FUZZY_SIMILARITY_THRESHOLD = 85.0
