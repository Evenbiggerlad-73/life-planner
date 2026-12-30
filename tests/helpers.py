"""Shared by the tests."""

import tempfile
from pathlib import Path
from unittest.mock import patch

import app as tracker
from storage import Storage


def use_temporary_data(test):
    """Give a test its own empty data file, so your real data is never touched."""
    folder = tempfile.TemporaryDirectory()
    test.addCleanup(folder.cleanup)
    store = Storage(Path(folder.name) / "test.db")
    swap = patch.dict(tracker.app.config, {"STORAGE": store})
    swap.start()
    test.addCleanup(swap.stop)
    return store


def send(client, path, data, page):
    """Send a form, then open the page that shows the result.

    Adding something leads back to the Add page, so page is opened instead.
    """
    response = client.post(path, data=data)
    if response.status_code != 302:
        return response
    place = response.location.split("#")[0]
    return client.get(page if place.startswith("/add/") else place)
