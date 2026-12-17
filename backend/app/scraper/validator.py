"""
Marketplace URL & SSRF Validation Security Module.
Strictly validates URLs to prevent Server-Side Request Forgery (SSRF), DNS rebinding,
internal port scanning, and unsafe redirects.
"""
import ipaddress
import re
import socket
from typing import Tuple, Optional
from urllib.parse import urlparse

# Permitted e-commerce marketplace domains and subdomains
ALLOWED_MARKETPLACE_DOMAINS = {
    "amazon.in",
    "amazon.com",
    "flipkart.com",
}

# Subdomain pattern regex for authorized marketplaces
MARKETPLACE_DOMAIN_REGEX = re.compile(
    r"^(?:[a-zA-Z0-9-]+\.)*(amazon\.(?:in|com)|flipkart\.com)$",
    re.IGNORECASE,
)

# Blocked IP networks (Private, Loopback, Link-Local, Cloud Metadata, etc.)
BLOCKED_IP_NETWORKS = [
    ipaddress.ip_network("0.0.0.0/8"),
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("100.64.0.0/10"),
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("169.254.0.0/16"),  # AWS/GCP/Azure link-local metadata
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.0.0.0/24"),
    ipaddress.ip_network("192.0.2.0/24"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("198.18.0.0/15"),
    ipaddress.ip_network("198.51.100.0/24"),
    ipaddress.ip_network("203.0.113.0/24"),
    ipaddress.ip_network("224.0.0.0/4"),     # Multicast
    ipaddress.ip_network("240.0.0.0/4"),     # Reserved
    ipaddress.ip_network("::/128"),
    ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("fc00::/7"),        # Unique Local IPv6
    ipaddress.ip_network("fe80::/10"),       # Link-Local IPv6
]


class URLValidationError(ValueError):
    """Raised when a URL fails security or validation checks."""
    pass


class MarketplaceURLValidator:
    """
    Validates target URLs for scraping to ensure they strictly point to authorized
    public marketplaces and do not pose any SSRF or redirect risks.
    """

    @classmethod
    def is_ip_blocked(cls, ip_str: str) -> bool:
        """Checks if an IP address belongs to any private or reserved network."""
        try:
            ip = ipaddress.ip_address(ip_str)
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved:
                return True
            for network in BLOCKED_IP_NETWORKS:
                if ip in network:
                    return True
            return False
        except ValueError:
            return True

    @classmethod
    def validate_url(cls, raw_url: str) -> Tuple[str, str]:
        """
        Validates target URL against SSRF, unauthorized domains, and malformed inputs.
        Returns (canonical_url, marketplace_name) on success.
        Raises URLValidationError on failure.
        """
        if not raw_url or not isinstance(raw_url, str):
            raise URLValidationError("Target URL must be a non-empty string.")

        clean_url = raw_url.strip()

        # Enforce maximum safe URL length
        if len(clean_url) > 2048:
            raise URLValidationError("URL length exceeds the maximum allowed limit of 2048 characters.")

        # 1. Scheme check (strictly HTTP/HTTPS)
        try:
            parsed = urlparse(clean_url)
        except Exception as exc:
            raise URLValidationError(f"Invalid URL structure: {exc}")

        if parsed.scheme.lower() not in ("http", "https"):
            raise URLValidationError("Invalid URL scheme. Only HTTP and HTTPS URLs are permitted.")

        # 2. Reject credentials in URL (e.g. https://user:pass@evil.com)
        if parsed.username or parsed.password:
            raise URLValidationError("URLs containing embedded user credentials are strictly prohibited.")

        hostname = (parsed.hostname or "").strip().lower()
        if not hostname:
            raise URLValidationError("URL must contain a valid domain hostname.")

        # 3. Prevent raw IP addresses as hostnames
        try:
            ip = ipaddress.ip_address(hostname)
            if cls.is_ip_blocked(str(ip)):
                raise URLValidationError("Access to internal, loopback, or private IP addresses is blocked.")
            raise URLValidationError("Direct IP access is not permitted. Please use official marketplace domains.")
        except ValueError:
            pass  # Hostname is a domain name, not an IP literal

        # 4. Check for localhost or local TLDs
        if hostname == "localhost" or hostname.endswith(".local") or hostname.endswith(".internal"):
            raise URLValidationError("Access to localhost or local internal domains is strictly forbidden.")

        # 5. Check permitted marketplace domain
        if not MARKETPLACE_DOMAIN_REGEX.match(hostname):
            raise URLValidationError(
                f"Unsupported domain '{hostname}'. Scraping is strictly restricted to official Amazon "
                f"(amazon.in, amazon.com) and Flipkart (flipkart.com) domains."
            )

        # 6. Verify permitted ports (only standard 80/443)
        port = parsed.port
        if port is not None and port not in (80, 443):
            raise URLValidationError(f"Non-standard port '{port}' is prohibited. Only standard HTTP/HTTPS ports are allowed.")

        # 7. DNS Rebinding / SSRF Resolution Verification
        try:
            addr_info = socket.getaddrinfo(hostname, port or 443, proto=socket.IPPROTO_TCP)
            for _, _, _, _, sockaddr in addr_info:
                ip_addr = sockaddr[0]
                if cls.is_ip_blocked(ip_addr):
                    raise URLValidationError(
                        f"Domain '{hostname}' resolved to blocked private or internal address: {ip_addr}."
                    )
        except socket.gaierror as e:
            # If DNS resolution fails completely
            raise URLValidationError(f"Unable to resolve domain '{hostname}': {e}")

        # Determine marketplace platform
        if "flipkart.com" in hostname:
            platform = "FLIPKART"
        else:
            platform = "AMAZON"

        return clean_url, platform
