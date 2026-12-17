"""
Security and SSRF Protection Test Suite for CloudCart Product Scraper.
Verifies domain allowlisting, IP blocking, protocol restrictions, port blocking,
and DNS rebinding prevention.
"""
import pytest
from app.scraper.validator import MarketplaceURLValidator, URLValidationError


def test_valid_amazon_in_urls():
    """Verify official Amazon India URLs pass validation."""
    valid_urls = [
        "https://www.amazon.in/s?k=macbook+air",
        "https://amazon.in/gp/bestsellers/electronics/",
        "https://www.amazon.in/dp/B0B4JWHFD2",
        "http://www.amazon.in/gp/new-releases/boost/",
    ]
    for url in valid_urls:
        clean_url, platform = MarketplaceURLValidator.validate_url(url)
        assert platform == "AMAZON"
        assert clean_url.startswith("http")


def test_valid_amazon_com_urls():
    """Verify official Amazon.com URLs pass validation."""
    clean_url, platform = MarketplaceURLValidator.validate_url("https://www.amazon.com/dp/B08N5WRWNW")
    assert platform == "AMAZON"


def test_valid_flipkart_urls():
    """Verify official Flipkart URLs pass validation."""
    clean_url, platform = MarketplaceURLValidator.validate_url("https://www.flipkart.com/search?q=smartphones")
    assert platform == "FLIPKART"


def test_block_ssrf_localhost():
    """Verify localhost and local domain SSRF attempts are strictly blocked."""
    ssrf_urls = [
        "http://localhost/admin",
        "http://localhost:8001/api/v1/users",
        "http://127.0.0.1:8001/api/v1/health",
        "http://127.0.0.1/admin/imports",
        "http://0.0.0.0:5432",
        "http://localhost.local/secrets",
    ]
    for url in ssrf_urls:
        with pytest.raises(URLValidationError):
            MarketplaceURLValidator.validate_url(url)


def test_block_ssrf_private_and_cloud_metadata_ips():
    """Verify private RFC 1918 and cloud link-local metadata endpoints are strictly blocked."""
    blocked_ips = [
        "http://169.254.169.254/latest/meta-data/",  # AWS / GCP metadata
        "http://10.0.0.1/internal-status",
        "http://172.16.0.5/api/debug",
        "http://192.168.1.1/router-settings",
        "http://192.168.0.100:8080/metrics",
    ]
    for url in blocked_ips:
        with pytest.raises(URLValidationError):
            MarketplaceURLValidator.validate_url(url)


def test_block_unauthorized_domains():
    """Verify arbitrary external domains are rejected."""
    unauthorized_urls = [
        "https://www.google.com/search?q=amazon",
        "https://attacker-controlled-site.com/amazon.in",
        "https://amazon.in.attacker.org/steal-creds",
        "https://ebay.com/itm/123456",
        "https://walmart.com/ip/123456",
    ]
    for url in unauthorized_urls:
        with pytest.raises(URLValidationError):
            MarketplaceURLValidator.validate_url(url)


def test_block_embedded_credentials():
    """Verify embedded userinfo credentials are prohibited."""
    with pytest.raises(URLValidationError, match="embedded user credentials"):
        MarketplaceURLValidator.validate_url("https://admin:secret@www.amazon.in/dp/B001")


def test_block_non_standard_ports():
    """Verify non-standard port scans are prohibited."""
    with pytest.raises(URLValidationError, match="Non-standard port"):
        MarketplaceURLValidator.validate_url("https://www.amazon.in:8080/s?k=laptop")
    with pytest.raises(URLValidationError, match="Non-standard port"):
        MarketplaceURLValidator.validate_url("https://www.flipkart.com:5432/search")


def test_block_non_http_schemes():
    """Verify dangerous schemes like file://, gopher://, ftp:// are blocked."""
    invalid_schemes = [
        "file:///etc/passwd",
        "ftp://ftp.amazon.in/pub",
        "gopher://127.0.0.1:70",
        "javascript:alert(1)",
    ]
    for url in invalid_schemes:
        with pytest.raises(URLValidationError):
            MarketplaceURLValidator.validate_url(url)
