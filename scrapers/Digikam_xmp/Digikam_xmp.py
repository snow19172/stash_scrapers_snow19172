#!/usr/bin/env python3
import json
import os
import sys
import xml.etree.ElementTree as ET
from datetime import datetime


def local_name(tag):
    """Return an XML tag name without its namespace."""
    return tag.rsplit("}", 1)[-1].split(":")[-1].lower()


def find_local_file(value):
    """Search Stash's fragment for a usable local media path."""
    found = []

    def walk(obj):
        if isinstance(obj, dict):
            for key, item in obj.items():
                key = key.lower()
                if key in {"path", "filepath", "file_path", "filename", "file"}:
                    if isinstance(item, str):
                        found.append(item)
                    elif isinstance(item, dict):
                        walk(item)
                    elif isinstance(item, list):
                        walk(item)
                elif key in {"files", "paths", "primaryfile"}:
                    walk(item)
                elif isinstance(item, (dict, list)):
                    walk(item)
        elif isinstance(obj, list):
            for item in obj:
                walk(item)

    walk(value)

    for path in found:
        path = os.path.expanduser(path)
        if os.path.isfile(path):
            return os.path.abspath(path)
    return None


def sidecar_for(media_path):
    stem, _ = os.path.splitext(media_path)
    # digiKam's default is filename.ext.xmp; compatible naming is filename.xmp.
    for candidate in (media_path + ".xmp", stem + ".xmp"):
        if os.path.isfile(candidate):
            return candidate
    return None


def element_text(element):
    return " ".join("".join(element.itertext()).split())


def read_xmp(xmp_path):
    root = ET.parse(xmp_path).getroot()
    result = {}

    for element in root.iter():
        name = local_name(element.tag)
        text = element_text(element)
        if not text:
            continue

        if name == "title" and "title" not in result:
            result["title"] = text
        elif name == "description" and "details" not in result:
            result["details"] = text
        elif name in {"createdate", "datecreated", "datetimeoriginal"}:
            result.setdefault("date", text)

    # Read keywords from common XMP structures, including digiKam TagsList.
    tags = []
    for element in root.iter():
        if local_name(element.tag) in {"subject", "tagslist", "keyword"}:
            for child in element.iter():
                if child is element:
                    continue
                text = element_text(child)
                if text:
                    tags.append(text)

            # Some XMP files store a tag directly as text.
            if not list(element) and element_text(element):
                tags.append(element_text(element))

    result["tags"] = list(dict.fromkeys(tag.strip() for tag in tags if tag.strip()))
    return result


def stash_date(value):
    if not value:
        return None
    value = value.strip()
    try:
        # XMP dates commonly use ISO 8601; Stash expects YYYY-MM-DD.
        return datetime.fromisoformat(value.replace("Z", "+00:00")).date().isoformat()
    except ValueError:
        return value[:10] if len(value) >= 10 and value[4:5] == "-" else None


def main():
    try:
        fragment = json.load(sys.stdin)
        media_path = find_local_file(fragment)
        if not media_path:
            print("No existing local media path found in Stash fragment.", file=sys.stderr)
            print("{}")
            return

        xmp_path = sidecar_for(media_path)
        if not xmp_path:
            print(f"No XMP sidecar found for: {media_path}", file=sys.stderr)
            print("{}")
            return

        metadata = read_xmp(xmp_path)
        result = {}

        if metadata.get("title"):
            result["title"] = metadata["title"]
        if metadata.get("details"):
            result["details"] = metadata["details"]

        date = stash_date(metadata.get("date"))
        if date:
            result["date"] = date

        if metadata.get("tags"):
            result["tags"] = [{"name": tag} for tag in metadata["tags"]]

        print(json.dumps(result, ensure_ascii=False))

    except Exception as exc:
        print(f"XMP scraper error: {exc}", file=sys.stderr)
        print("{}")


if __name__ == "__main__":
    main()
