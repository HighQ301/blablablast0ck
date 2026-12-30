"""Check HP product pages (French store) and send a Discord alert for each in stock.

PRODUCT_URL holds one or more addresses, one per line.

This runs in a public repository, so its logs are public. Never print the URLs,
the page content, or exception messages (Playwright and requests include URLs
in theirs).
"""

import os
import sys
import unicodedata

import requests
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

# --------------------------- Edit these if HP changes its page ---------------------------

# The main product's buy button. Do not match on "Ajouter au panier" alone: the
# accessories further down the page have buttons with the same text.
BUY_BUTTON_SELECTOR = "#addtobasket-main, [data-cy='pdp__add-to-cart-button']"

# Button texts that mean "can be bought". Case and accents are ignored.
BUY_TEXTS = ["ajouter au panier", "acheter", "add to cart", "buy"]

# Texts that mean "cannot be bought". Case and accents are ignored.
OUT_OF_STOCK_TEXTS = [
    "stock epuise",
    "rupture de stock",
    "indisponible",
    "bientot disponible",
    "out of stock",
]

PAGE_TIMEOUT_MS = 60_000  # Loading the page
BUTTON_TIMEOUT_MS = 30_000  # Waiting for the buy button to appear
SETTLE_TIMEOUT_MS = 10_000  # Letting JavaScript finish once the button is there
ATTEMPTS = 2

# -----------------------------------------------------------------------------------------

IN_STOCK = "in stock"
OUT_OF_STOCK = "out of stock"
UNKNOWN = "unknown"


def normalize(text):
    """Lowercase, remove accents, and collapse whitespace."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    without_accents = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join(without_accents.split())


def contains_any(text, phrases):
    text = normalize(text)
    return any(normalize(phrase) in text for phrase in phrases)


def read_status(page, url):
    response = page.goto(url, wait_until="domcontentloaded", timeout=PAGE_TIMEOUT_MS)
    if response is None or not response.ok:
        return UNKNOWN

    button = page.locator(BUY_BUTTON_SELECTOR).first
    try:
        button.wait_for(state="visible", timeout=BUTTON_TIMEOUT_MS)
    except PlaywrightError:
        # No buy button. Missing "out of stock" text is not treated as in stock
        # here, because error and removed-product pages do not have it either.
        if contains_any(page.locator("body").inner_text(), OUT_OF_STOCK_TEXTS):
            return OUT_OF_STOCK
        return UNKNOWN

    try:
        page.wait_for_load_state("networkidle", timeout=SETTLE_TIMEOUT_MS)
    except PlaywrightError:
        pass  # Trackers can keep the network busy forever; the button is there.

    text = button.inner_text()
    if button.is_disabled() or contains_any(text, OUT_OF_STOCK_TEXTS):
        return OUT_OF_STOCK
    if contains_any(text, BUY_TEXTS):
        return IN_STOCK
    return UNKNOWN


def check_page(url):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            for _ in range(ATTEMPTS):
                page = browser.new_page(locale="fr-FR")
                try:
                    status = read_status(page, url)
                except PlaywrightError:
                    status = UNKNOWN
                finally:
                    page.close()
                if status != UNKNOWN:
                    return status
            return UNKNOWN
        finally:
            browser.close()


def send_alert(webhook_url, product_url):
    try:
        response = requests.post(
            webhook_url,
            json={"content": f"🟢 Le PC HP est en stock !\n{product_url}"},
            timeout=30,
        )
    except requests.RequestException:
        return False
    return response.ok


def check_product(product_url, webhook_url):
    """Check one product, print its status, and return whether all went well."""
    status = check_page(product_url)
    if status == OUT_OF_STOCK:
        print("Status: out of stock", flush=True)
        return True
    if status == UNKNOWN:
        print("Status: unknown - page did not load or its layout changed", flush=True)
        return False
    if not send_alert(webhook_url, product_url):
        print("Status: in stock - could not send the Discord alert", flush=True)
        return False
    print("Status: in stock - alert sent", flush=True)
    return True


def main():
    product_urls = os.environ.get("PRODUCT_URL", "").split()
    webhook_url = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
    if not product_urls or not webhook_url:
        print("Error: PRODUCT_URL and DISCORD_WEBHOOK_URL must both be set.")
        return 1

    all_ok = True
    for number, product_url in enumerate(product_urls, start=1):
        print(f"Checking page {number} of {len(product_urls)}...", flush=True)
        if not check_product(product_url, webhook_url):
            all_ok = False
    return 0 if all_ok else 1


if __name__ == "__main__":
    try:
        exit_code = main()
    except Exception as error:
        # Only the type: the message or traceback could contain a secret URL.
        print(f"Error: unexpected {type(error).__name__}")
        exit_code = 1
    sys.exit(exit_code)
