#!/usr/bin/env python3
import argparse
import os
import re
import time
from collections import deque
from urllib.parse import urljoin, urlparse, urldefrag

import requests
from bs4 import BeautifulSoup


DEFAULT_HEADERS = {
	"User-Agent": "alfax-tech-static-mirror/1.0 (+https://www.alfax-tech.de/)"
}


def normalize_url(url: str) -> str:
	url, _frag = urldefrag(url)
	return url


def is_same_domain(url: str, base_netloc: str) -> bool:
	return urlparse(url).netloc == base_netloc


def safe_path_from_url(url: str, out_dir: str) -> str:
	parsed = urlparse(url)
	path = parsed.path
	if not path or path.endswith("/"):
		path = path.rstrip("/") + "/index.html"
	if path.startswith("/"):
		path = path[1:]
	path = re.sub(r"[\\:*?\"<>|]", "_", path)
	return os.path.join(out_dir, path)


def ensure_parent_dir(file_path: str) -> None:
	os.makedirs(os.path.dirname(file_path), exist_ok=True)


def save_binary(content: bytes, file_path: str) -> None:
	ensure_parent_dir(file_path)
	with open(file_path, "wb") as f:
		f.write(content)


def fetch(session: requests.Session, url: str, timeout: int) -> requests.Response:
	resp = session.get(url, timeout=timeout, allow_redirects=True)
	resp.raise_for_status()
	return resp


def extract_links(html: str, base_url: str) -> set[str]:
	soup = BeautifulSoup(html, "html.parser")
	links = set()

	for tag in soup.find_all(["a", "link", "script", "img", "source", "video", "audio"]):
		for attr in ("href", "src"):
			if tag.has_attr(attr):
				raw = tag.get(attr)
				if raw:
					links.add(urljoin(base_url, raw))

	return links


def scrape_site(base_url: str, out_dir: str, delay: float, timeout: int, max_pages: int) -> None:
	parsed_base = urlparse(base_url)
	base_netloc = parsed_base.netloc

	visited: set[str] = set()
	queue = deque([base_url])

	with requests.Session() as session:
		session.headers.update(DEFAULT_HEADERS)

		pages_processed = 0
		while queue:
			url = normalize_url(queue.popleft())
			if url in visited:
				continue
			if not is_same_domain(url, base_netloc):
				continue

			visited.add(url)

			try:
				resp = fetch(session, url, timeout)
			except requests.RequestException:
				continue

			content_type = resp.headers.get("Content-Type", "").lower()
			file_path = safe_path_from_url(url, out_dir)
			save_binary(resp.content, file_path)

			pages_processed += 1
			if 0 < max_pages <= pages_processed:
				break

			if "text/html" in content_type:
				try:
					html_text = resp.text
				except UnicodeDecodeError:
					html_text = resp.content.decode("utf-8", errors="ignore")

				for link in extract_links(html_text, resp.url):
					link = normalize_url(link)
					if is_same_domain(link, base_netloc) and link not in visited:
						queue.append(link)

			if delay > 0:
				time.sleep(delay)


def main() -> None:
	parser = argparse.ArgumentParser(description="Mirror a website to a local folder.")
	parser.add_argument("--url", default="https://www.alfax-tech.de/", help="Base URL to mirror")
	parser.add_argument("--out", default="./mirror", help="Output directory")
	parser.add_argument("--delay", type=float, default=0.5, help="Delay between requests (seconds)")
	parser.add_argument("--timeout", type=int, default=15, help="Request timeout (seconds)")
	parser.add_argument("--max-pages", type=int, default=0, help="Max pages to fetch (0 = unlimited)")

	args = parser.parse_args()
	scrape_site(args.url, args.out, args.delay, args.timeout, args.max_pages)


if __name__ == "__main__":
	main()
