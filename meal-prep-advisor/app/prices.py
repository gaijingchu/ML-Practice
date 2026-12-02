import json
import re
from collections import defaultdict
from html import unescape
from pathlib import Path
from urllib.parse import urlsplit


def observed_pages(work: Path, method: str) -> dict[str, list[str]]:
    """Index only retrieved page content, excluding prompts and model replies."""
    pages = defaultdict(list)
    if method == "curl":
        for receipt in work.glob("lookup-*.url"):
            body = receipt.with_suffix(".html")
            if body.is_file():
                url = receipt.read_text().strip().partition("#")[0]
                pages[url].append(unescape(body.read_text(errors="replace")))
    elif method == "webpage":
        for log in (work / ".store-pages").glob("session-*/session.md"):
            content = log.read_text()
            for match in re.finditer(r"(?m)^- Result\n```json\n", content):
                try:
                    result, _ = json.JSONDecoder().raw_decode(content, match.end())
                except json.JSONDecodeError:
                    continue  # A browser that closed mid-call may leave a partial record.
                page = re.search(r"(?m)^- Page URL: (\S+)", result.get("page", ""))
                if page:
                    snapshot = result.get("inlineSnapshot") or result.get("snapshot")
                    if snapshot:
                        pages[page[1].partition("#")[0]].append(snapshot)
    return pages


def confirmed_price(item: dict, store: str, pages: dict[str, list[str]]) -> bool:
    source = item.get("source_url") or ""
    snapshots = pages.get(source.partition("#")[0], [])
    if item.get("price_source") != "scraped" or not snapshots:
        return False
    try:
        url = urlsplit(source)
        host = url.hostname or ""
    except ValueError:
        return False
    if (
        url.scheme not in ("https", "http")
        or url.username
        or "\\" in source
        or not url.path.strip("/")
    ):
        return False
    domains = {"aldi": "aldi.us", "giant eagle": "gianteagle.com"}
    if not any(
        re.search(rf"\b{name}\b", store.casefold())
        and (host == domain or host.endswith("." + domain))
        for name, domain in domains.items()
    ):
        return False

    amount = re.search(
        r"\$\s*(\d+(?:\.\d{1,2})?)(?![\d.])", item.get("price_evidence") or ""
    )
    package = (item.get("package_size") or "").strip().casefold()
    location = (item.get("store_context") or "").strip().casefold()
    if not amount or not package or not location or location in domains:
        return False
    price = re.compile(rf"(?<![\d.]){re.escape(amount[1])}(?![\d.])")
    for snapshot in snapshots:
        visible = " ".join(re.sub(r"<[^>]+>", " ", snapshot).casefold().split())
        if package in visible and location in visible and price.search(visible):
            return True
    return False


def check_prices(
    items: list[dict], pages: dict[str, list[str]], store: str | None = None
):
    """Keep a store price only when the source supports its location, package and price."""
    for item in items:
        if not confirmed_price(item, store or item["store"], pages):
            item.update(
                price_source="estimated",
                source_url=None,
                price_evidence=None,
                package_size=None,
                store_context=None,
            )
