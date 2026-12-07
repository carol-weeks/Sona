"""Keyboard-accessible GTK desktop application for AudioVault."""
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPException
from pathlib import Path
from urllib.parse import urlencode

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk

from catalog import AudioVault, BASE, SignInRequired


CATEGORIES = ("All movies and TV shows", "Movies", "TV shows")
KINDS = ("movies", "shows")
DISPLAY_NAMES = {"movies": "Movie", "shows": "TV show"}
CATALOG_REFRESH_SECONDS = 120


class Window(Gtk.ApplicationWindow):
    def __init__(self, application):
        super().__init__(application=application, title="AudioVault")
        self.set_default_size(800, 560)
        self.connect("delete-event", self.on_close)
        self.catalog_workers = ThreadPoolExecutor(max_workers=2)
        self.transfer_worker = ThreadPoolExecutor(max_workers=1)
        self.account = AudioVault()
        self.generation = 0
        self.timer = 0
        self.pending_catalog = None
        self.loading = False
        self.transferring = False
        downloads = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOWNLOAD)
        self.download_folder = Path(downloads) if downloads else Path.home() / "Downloads"
        self.closed = False
        self.first_pages = {}
        self.pages = {}
        self.page_counts = {}
        self.titles = []
        self.seen = set()
        self.focus_new_row = False

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, margin=16)
        self.add(content)

        self.category = Gtk.ComboBoxText()
        for category in CATEGORIES:
            self.category.append_text(category)
        self.category.set_active(0)
        self.add_field(content, "_Category", self.category, "Category")
        self.category.connect("changed", self.filters_changed)

        self.search = Gtk.Entry()
        self.add_field(content, "_Search titles", self.search, "Search titles")
        self.search.connect("changed", self.filters_changed)
        self.search.connect("activate", lambda *_: self.results.grab_focus())

        self.rows = Gtk.ListStore(str, str)
        self.results = Gtk.TreeView(model=self.rows)
        self.results.set_headers_clickable(False)
        self.results.get_accessible().set_name("Catalog results")
        self.results.get_accessible().set_description(
            "Use Up and Down to select a title. Press Enter to choose a download folder.")
        for column, heading in enumerate(("Title", "Category")):
            self.results.append_column(Gtk.TreeViewColumn(heading, Gtk.CellRendererText(), text=column))
        self.results.connect("row-activated", self.activate_title)
        self.results.connect("key-press-event", self.results_key)
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scroll.add(self.results)
        content.pack_start(scroll, True, True, 0)

        self.more = Gtk.Button.new_with_mnemonic("Load _more results")
        self.more.connect("clicked", lambda *_: self.load_more(move_focus=True))
        content.pack_start(self.more, False, False, 0)
        self.catalog_status = Gtk.Label(xalign=0, wrap=True, selectable=True)
        content.pack_start(self.catalog_status, False, False, 0)
        self.download_status = Gtk.Label(xalign=0, wrap=True, selectable=True)
        content.pack_start(self.download_status, False, False, 0)

        self.show_all()
        self.category.grab_focus()
        self.start_search()
        self.refresh_timer = GLib.timeout_add_seconds(
            CATALOG_REFRESH_SECONDS, self.refresh_catalog)

    @staticmethod
    def add_field(box, text, widget, name):
        label = Gtk.Label.new_with_mnemonic(text)
        label.set_xalign(0)
        label.set_mnemonic_widget(widget)
        widget.get_accessible().set_name(name)
        box.pack_start(label, False, False, 0)
        box.pack_start(widget, False, False, 0)

    def filters_changed(self, *_):
        self.generation += 1
        if self.pending_catalog is not None:
            self.pending_catalog.cancel()
        if self.timer:
            GLib.source_remove(self.timer)
        self.pages.clear()
        self.page_counts.clear()
        self.titles.clear()
        self.seen.clear()
        self.rows.clear()
        self.more.set_sensitive(False)
        self.catalog_status.set_text("Searching AudioVault…")
        self.timer = GLib.timeout_add(300, self.start_search)

    def start_search(self):
        self.timer = 0
        query = self.search.get_text().strip()
        categories = (KINDS[self.category.get_active() - 1],) if self.category.get_active() else KINDS
        suffix = "?" + urlencode({"search": query}) if query else ""
        self.first_pages = {kind: f"{BASE}/{kind}{suffix}" for kind in categories}
        self.pages = self.first_pages.copy()
        self.loading = False
        self.load_more()
        return GLib.SOURCE_REMOVE

    def load_more(self, move_focus=False):
        if self.loading or not self.pages:
            return
        self.loading = True
        self.focus_new_row = move_focus
        self.more.set_sensitive(False)
        self.more.set_label("Load _more results")
        self.catalog_status.set_text("Loading AudioVault catalog…")
        self.fetch_pages(self.pages.copy())

    def refresh_catalog(self):
        if not self.loading and not self.timer:
            self.loading = True
            self.more.set_sensitive(False)
            self.fetch_pages(self.first_pages.copy(), self.page_counts.copy())
        return GLib.SOURCE_CONTINUE

    def fetch_pages(self, pages, refresh_counts=None):
        generation = self.generation

        def fetch():
            client = AudioVault()
            results = []
            for kind, url in pages.items():
                titles = []
                count = 0
                depth = max(1, refresh_counts.get(kind, 0)) if refresh_counts is not None else 1
                try:
                    while url and count < depth:
                        items, url = client.page(kind, url)
                        titles.extend(items)
                        count += 1
                except (OSError, ValueError, HTTPException) as error:
                    results.append((kind, [], url, 0, str(error)))
                else:
                    results.append((kind, titles, url, count, None))
            GLib.idle_add(self.show_pages, generation, results, refresh_counts is not None)

        self.pending_catalog = self.catalog_workers.submit(fetch)

    def show_pages(self, generation, pages, refreshing):
        if self.closed or generation != self.generation:
            return
        self.loading = False
        if refreshing:
            if any(error for _, _, _, _, error in pages):
                self.more.set_sensitive(bool(self.pages))
                return
            self.show_refreshed_pages(pages)
            return
        start = len(self.titles)
        errors = []
        additions = []
        for kind, titles, next_url, count, error in pages:
            self.page_counts[kind] = self.page_counts.get(kind, 0) + count
            if next_url:
                self.pages[kind] = next_url
            else:
                self.pages.pop(kind, None)
            additions.extend(titles)
            if error:
                errors.append(f"{DISPLAY_NAMES[kind]} catalog: {error}")
        for title in sorted(additions, key=lambda item: item.name.casefold()):
            if title.url in self.seen:
                continue
            self.seen.add(title.url)
            self.titles.append(title)
            self.rows.append((title.name, DISPLAY_NAMES[title.category]))
        if len(self.titles) > start and (start == 0 or self.focus_new_row):
            self.results.set_cursor(Gtk.TreePath.new_from_indices([start]))
            if self.focus_new_row:
                self.results.grab_focus()
        self.update_catalog_status(errors)

    def show_refreshed_pages(self, pages):
        self.pages = {kind: url for kind, _, url, _, _ in pages if url}
        self.page_counts = {kind: count for kind, _, _, count, _ in pages}
        refreshed = {title.url: title for _, titles, _, _, _ in pages for title in titles}
        if refreshed != {title.url: title for title in self.titles}:
            cursor, _ = self.results.get_cursor()
            index = cursor.get_indices()[0] if cursor else 0
            selected = self.titles[index].url if self.titles else None
            self.titles = sorted(refreshed.values(), key=lambda title: title.name.casefold())
            self.seen = set(refreshed)
            self.rows.clear()
            for title in self.titles:
                self.rows.append((title.name, DISPLAY_NAMES[title.category]))
            if self.titles:
                fallback = min(index, len(self.titles) - 1)
                index = next((i for i, title in enumerate(self.titles) if title.url == selected),
                             fallback)
                self.results.set_cursor(Gtk.TreePath.new_from_indices([index]))
        self.more.set_label("Load _more results")
        self.update_catalog_status([])

    def update_catalog_status(self, errors):
        self.more.set_sensitive(bool(self.pages))
        count = len(self.titles)
        if errors:
            self.more.set_label("_Retry loading results")
            status = f"{count} results loaded. " + " ".join(errors)
        elif self.pages:
            status = f"{count} results loaded. Press Down on the last row to load more."
        elif count:
            status = f"{count} results. End of catalog."
        else:
            status = "No titles found."
        self.catalog_status.set_text(status)

    def results_key(self, _widget, event):
        if event.keyval == Gdk.KEY_Down and self.pages:
            path, _ = self.results.get_cursor()
            if path is None or path.get_indices()[0] == len(self.titles) - 1:
                self.load_more(move_focus=True)
                return True
        return False

    def activate_title(self, _view, path, _column):
        if self.transferring:
            self.message("A download is already in progress.")
            return
        title = self.titles[path.get_indices()[0]]
        dialog = Gtk.FileChooserDialog(
            title="Choose download folder", transient_for=self, modal=True,
            action=Gtk.FileChooserAction.SELECT_FOLDER,
        )
        dialog.add_button("_Cancel", Gtk.ResponseType.CANCEL)
        dialog.add_button("_Download here", Gtk.ResponseType.ACCEPT)
        dialog.set_default_response(Gtk.ResponseType.ACCEPT)
        folder = self.download_folder
        dialog.set_current_folder(str(folder if folder.is_dir() else Path.home()))
        response = dialog.run()
        selected = dialog.get_filename() if response == Gtk.ResponseType.ACCEPT else None
        dialog.destroy()
        if selected is None:
            self.download_status.set_text("Download canceled.")
            return
        self.download_folder = Path(selected)
        self.begin_transfer(title, self.download_folder)

    def begin_transfer(self, title, folder, credentials=None):
        self.transferring = True
        self.download_status.set_text(f"Downloading {title.name}…")

        def transfer():
            try:
                destination = self.account.download_with_sign_in(title, folder, credentials)
            except SignInRequired:
                GLib.idle_add(self.sign_in, title, folder, bool(credentials))
            except (OSError, ValueError, HTTPException) as error:
                GLib.idle_add(self.transfer_failed, str(error))
            else:
                GLib.idle_add(self.transfer_done, destination)

        self.transfer_worker.submit(transfer)

    def sign_in(self, title, folder, attempted):
        self.transferring = False
        self.download_status.set_text("Sign in to AudioVault to download this title.")
        dialog = Gtk.Dialog(title="Sign in to AudioVault", transient_for=self, modal=True)
        dialog.add_button("_Cancel", Gtk.ResponseType.CANCEL)
        dialog.add_button("_Sign in", Gtk.ResponseType.OK)
        dialog.set_default_response(Gtk.ResponseType.OK)
        fields = dialog.get_content_area()
        fields.set_spacing(8)
        fields.set_border_width(12)
        if attempted:
            fields.add(Gtk.Label(label="The session could not be started. Try signing in again."))
        email = Gtk.Entry(activates_default=True)
        password = Gtk.Entry(visibility=False, activates_default=True)
        self.add_field(fields, "_Email", email, "Email")
        self.add_field(fields, "_Password", password, "Password")
        dialog.show_all()
        email.grab_focus()
        response = dialog.run()
        values = (email.get_text().strip(), password.get_text())
        password.set_text("")
        dialog.destroy()
        if response == Gtk.ResponseType.OK and all(values):
            self.begin_transfer(title, folder, values)
        else:
            self.download_status.set_text("Download canceled.")
            if response == Gtk.ResponseType.OK:
                self.message("Enter your AudioVault email and password to sign in.")

    def transfer_failed(self, error):
        self.transferring = False
        self.download_status.set_text("Download failed. " + error)
        self.message("Download failed. " + error)

    def transfer_done(self, destination):
        self.transferring = False
        self.download_status.set_text(f"Saved to {destination}")
        self.message(f"Download complete. Saved {destination.name}.")

    def message(self, text):
        dialog = Gtk.MessageDialog(transient_for=self, modal=True,
                                   buttons=Gtk.ButtonsType.OK, text=text)
        dialog.run()
        dialog.destroy()

    def on_close(self, *_):
        if self.transferring:
            self.message("Wait for the current download to finish before closing AudioVault.")
            return True
        self.closed = True
        GLib.source_remove(self.refresh_timer)
        if self.timer:
            GLib.source_remove(self.timer)
        self.catalog_workers.shutdown(wait=False, cancel_futures=True)
        self.transfer_worker.shutdown(wait=False, cancel_futures=True)
        return False


class Application(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="net.audiovault.Desktop",
                         flags=Gio.ApplicationFlags.FLAGS_NONE)

    def do_activate(self):
        window = self.get_active_window() or Window(self)
        window.present()


if __name__ == "__main__":
    raise SystemExit(Application().run())
