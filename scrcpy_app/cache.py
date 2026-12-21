"""Persistent per-device cache of app labels and icon paths."""

import json
import os


class AppCache:
    """Read/write access to apps.json inside a device cache directory."""

    FILE_NAME = "apps.json"

    def __init__(self, cache_dir):
        self.dir = cache_dir
        self.path = os.path.join(cache_dir, self.FILE_NAME)

    def load(self):
        try:
            with open(self.path, "r") as f:
                return json.load(f)
        except Exception:
            return {}

    def save(self, data):
        try:
            os.makedirs(self.dir, exist_ok=True)
            with open(self.path, "w") as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            print(f"Error saving cache: {e}")

    def get(self, package):
        return self.load().get(package, {})

    def update(self, package, **fields):
        """Merge fields into one package entry and persist; returns the entry."""
        data = self.load()
        entry = data.get(package, {})
        entry.update(fields)
        data[package] = entry
        self.save(data)
        return entry

    def remove(self, package):
        data = self.load()
        if package in data:
            data.pop(package)
            self.save(data)
