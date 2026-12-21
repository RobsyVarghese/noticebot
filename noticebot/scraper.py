"""Fetch notice listings and notice bodies; detect changes with content hashes."""
import hashlib
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

from . import documents

HEADERS = {"User-Agent": "NoticeBot/1.0 (college project; contact: admin)"}


def fetch(url):
    resp = requests.get(url, headers=HEADERS, timeout=30)
    resp.raise_for_status()
    return resp


def parse_listing(html, base_url, item_selector):
    """Return [{'title', 'url'}] for every link matched by a CSS selector."""
    soup = BeautifulSoup(html, "html.parser")
    seen, items = set(), []
    for a in soup.select(item_selector):
        href = a.get("href")
        title = " ".join(a.get_text(" ").split())
        if not href or not title:
            continue
        url = urljoin(base_url, href)
        if url not in seen:
            seen.add(url)
            items.append({"title": title, "url": url})
    return items


def html_to_text(html):
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "nav", "header", "footer", "noscript"]):
        tag.decompose()
    return documents.normalise(soup.get_text("\n"))


def get_notice_text(url, http=fetch):
    resp = http(url)
    ctype = resp.headers.get("content-type", "").lower()
    if "pdf" in ctype or url.lower().split("?")[0].endswith(".pdf"):
        return documents.extract_pdf_text(resp.content)
    return html_to_text(resp.text)


def content_hash(text):
    return hashlib.sha256(" ".join(text.split()).encode("utf-8")).hexdigest()


def fetch_listing(source, http=fetch):
    """source = {'name', 'listing_url', 'item_selector'}"""
    resp = http(source["listing_url"])
    return parse_listing(resp.text, source["listing_url"], source["item_selector"])
