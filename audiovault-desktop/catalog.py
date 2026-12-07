"""AudioVault catalog, session, and download handling."""
from dataclasses import dataclass
from http.cookiejar import CookieJar
import os
from pathlib import Path
import tempfile
from urllib.parse import unquote, urlencode, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, HTTPCookieProcessor, Request, build_opener

from bs4 import BeautifulSoup

BASE = "https://direct.audiovault.net"
# Paradox created this public account for AudioVault Desktop.
PUBLIC_ACCOUNT = ("audiovaultaccess@gmail.com", "AudioVault2026!")


class SignInRequired(Exception):
    pass


@dataclass(frozen=True)
class Title:
    name: str
    category: str
    url: str


def site_url(href, prefix):
    url = urljoin(BASE, href)
    parsed = urlsplit(url)
    if parsed.scheme == "https" and parsed.netloc == urlsplit(BASE).netloc:
        if parsed.path.startswith(prefix):
            return url
    raise ValueError("AudioVault returned an unexpected link.")


class HTTPSRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urlsplit(newurl).scheme != "https":
            raise ValueError("AudioVault returned an insecure redirect.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class AudioVault:
    def __init__(self):
        self.browser = build_opener(HTTPSRedirects(), HTTPCookieProcessor(CookieJar()))

    def open(self, url, data=None):
        return self.browser.open(Request(url, data=data, headers={
            "User-Agent": "AudioVault Desktop/1.0",
        }), timeout=30)

    def page(self, category, url):
        with self.open(site_url(url, "/" + category)) as response:
            html = BeautifulSoup(response.read(), "html.parser")
        table = html.select_one("table tbody")
        if table is None:
            raise ValueError("AudioVault returned an unexpected catalog page.")
        titles = []
        for row in table.select("tr"):
            cells = row.find_all("td", recursive=False)
            link = row.select_one('a[href*="/download/"]')
            if len(cells) >= 3 and link:
                titles.append(Title(cells[1].get_text(" ", strip=True), category,
                                    site_url(link["href"], "/download/")))
        next_link = html.select_one('a[rel="next"]')
        return titles, site_url(next_link["href"], "/" + category) if next_link else None

    def sign_in(self, email, password):
        with self.open(BASE + "/login") as response:
            html = BeautifulSoup(response.read(), "html.parser")
        token = html.select_one('form input[name="_token"]')
        if token is None:
            raise ValueError("AudioVault’s sign-in form is unavailable.")
        data = urlencode({"_token": token["value"], "email": email, "password": password})
        with self.open(BASE + "/login", data.encode()) as response:
            if urlsplit(response.geturl()).path == "/login":
                raise ValueError("AudioVault rejected the sign-in. Check your email and password.")

    def download_with_sign_in(self, title, folder, credentials=None):
        if credentials:
            self.sign_in(*credentials)
            return self.download(title, folder)
        try:
            return self.download(title, folder)
        except SignInRequired:
            self.sign_in(*PUBLIC_ACCOUNT)
            return self.download(title, folder)

    def download(self, title, folder):
        with self.open(title.url) as response:
            if urlsplit(response.geturl()).path == "/login":
                raise SignInRequired
            filename = response.headers.get_filename()
            content_type = response.headers.get_content_type()
            if content_type in {"text/html", "application/json", "text/plain"}:
                raise ValueError("AudioVault returned a message instead of a file. Check your account or daily download limit.")
            if not filename:
                filename = Path(unquote(urlsplit(response.geturl()).path)).name
                if Path(filename).suffix.lower() not in {".mp3", ".zip", ".m4a", ".ogg", ".flac", ".7z", ".rar"}:
                    raise ValueError("AudioVault did not provide a download filename.")
            filename = Path(filename.replace(chr(92), "/")).name
            if filename in {"", ".", ".."}:
                raise ValueError("AudioVault returned an invalid filename.")
            folder.mkdir(parents=True, exist_ok=True)
            destination = folder / filename
            expected = response.headers.get("Content-Length")
            with tempfile.NamedTemporaryFile(dir=folder, prefix=".audiovault-", delete=False) as temporary:
                partial = Path(temporary.name)
                try:
                    size = 0
                    while chunk := response.read(256 * 1024):
                        temporary.write(chunk)
                        size += len(chunk)
                    if size == 0 or (expected and size != int(expected)):
                        raise ValueError("The download was incomplete.")
                    temporary.close()
                    number = 1
                    while True:
                        try:
                            os.link(partial, destination)
                            return destination
                        except FileExistsError:
                            number += 1
                            original = Path(filename)
                            destination = folder / f"{original.stem} ({number}){original.suffix}"
                finally:
                    partial.unlink(missing_ok=True)
