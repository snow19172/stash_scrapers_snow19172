#!/usr/bin/env python3
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime


DC_NAMESPACE = "http://purl.org/dc/elements/1.1/"
DC_DESCRIPTION = f"{{{DC_NAMESPACE}}}description"
DC_SUBJECT = f"{{{DC_NAMESPACE}}}subject"


def local_name(tag):
    return tag.rsplit("}", 1)[-1].split(":")[-1].lower()


def element_text(element):
    return " ".join("".join(element.itertext()).split())


def find_local_file(value):
    paths = []

    def walk(obj):
        if isinstance(obj, dict):
            for key, item in obj.items():
                key = key.lower()

                if key in {"path", "filepath", "file_path", "filename", "file"}:
                    if isinstance(item, str):
                        paths.append(item)
                    else:
                        walk(item)
                elif key in {"files", "paths", "primaryfile"}:
                    walk(item)
                elif isinstance(item, (dict, list)):
                    walk(item)

        elif isinstance(obj, list):
            for item in obj:
                walk(item)

    walk(value)

    for path in paths:
        path = os.path.expanduser(path)
        if os.path.isfile(path):
            return os.path.abspath(path)

    return None


def sidecar_for(media_path):
    stem, _ = os.path.splitext(media_path)

    for candidate in (media_path + ".xmp", stem + ".xmp"):
        if os.path.isfile(candidate):
            return candidate

    return None


def list_values(element):
    """Extract leaf values from an XMP list, or use the element's own text."""
    if not list(element):
        text = element_text(element)
        return [text] if text else []

    values = []
    for child in element.iter():
        if child is element:
            continue

        if not list(child):
            text = element_text(child)
            if text:
                values.append(text)

    return values


def unique(values):
    result = []
    seen = set()

    for value in values:
        value = value.strip()
        key = value.casefold()

        if value and key not in seen:
            seen.add(key)
            result.append(value)

    return result


def performer_from_people_path(value):
    """Return a performer name for people/{name}; otherwise return None."""
    value = value.strip().replace("\\", "/").strip("/")
    match = re.match(r"^people(?:/|$)", value, flags=re.IGNORECASE)

    if not match:
        return None

    name = value[match.end():].strip("/")
    return name or None


def read_xmp(xmp_path):
    root = ET.parse(xmp_path).getroot()

    metadata = {
        "details": "",
        "tags": [],
        "performers": [],
    }

    description_found = False
    subject_values = []
    tag_values = []

    for element in root.iter():
        name = local_name(element.tag)
        text = element_text(element)

        # Only use the exact Dublin Core dc:description field.
        # Preserve an empty value if this matching field is present but blank.
        if element.tag == DC_DESCRIPTION and not description_found:
            metadata["details"] = text
            description_found = True

        elif name == "title" and text and not metadata.get("title"):
            metadata["title"] = text

        elif name in {"createdate", "datecreated", "datetimeoriginal"}:
            if text and not metadata.get("date"):
                metadata["date"] = text

        # Read dc:subject values separately so people-tag paths can be
        # associated with subjects that contain only the person's name.
        if element.tag == DC_SUBJECT:
            subject_values.extend(list_values(element))

        # digiKam TagsList contains hierarchical tag paths such as people/Alex.
        elif name in {"tagslist", "keyword"}:
            tag_values.extend(list_values(element))

    performers = []
    ordinary_tags = []

    # People paths found in either dc:subject or digiKam's tag list become
    # performers, with the "people/" prefix removed.
    for value in subject_values + tag_values:
        performer_name = performer_from_people_path(value)
        if performer_name:
            performers.append(performer_name)

    performer_keys = {name.casefold() for name in performers}
    performer_leaf_keys = {
        name.rstrip("/").split("/")[-1].casefold()
        for name in performers
        if name.strip("/")
    }

    # Keep non-people tag paths as tags.
    for value in tag_values:
        if not performer_from_people_path(value):
            ordinary_tags.append(value)

    # A dc:subject may contain just "Alex", while TagsList contains
    # "people/Alex". Treat that subject as the performer, not as a tag.
    for value in subject_values:
        value = value.strip()
        if not value or performer_from_people_path(value):
            continue

        if value.casefold() in performer_keys:
            continue

        if value.rstrip("/").split("/")[-1].casefold() in performer_leaf_keys:
            continue

        ordinary_tags.append(value)

    metadata["tags"] = unique(ordinary_tags)
    metadata["performers"] = unique(performers)

    return metadata


def stash_date(value):
    if not value:
        return None

    value = value.strip()

    try:
        return datetime.fromisoformat(
            value.replace("Z", "+00:00")
        ).date().isoformat()
    except ValueError:
        if len(value) >= 10 and value[4:5] == "-":
            return value[:10]
        return None


def main():
    # Always include blank details, including when input or XMP parsing fails.
    result = {"details": ""}

    try:
        fragment = json.load(sys.stdin)
        media_path = find_local_file(fragment)

        if not media_path:
            print(
                "No existing local media path found in Stash fragment.",
                file=sys.stderr,
            )
            print(json.dumps(result))
            return

        xmp_path = sidecar_for(media_path)

        if not xmp_path:
            print(f"No XMP sidecar found for: {media_path}", file=sys.stderr)
            print(json.dumps(result))
            return

        metadata = read_xmp(xmp_path)

        if metadata.get("title"):
            result["title"] = metadata["title"]

        result["details"] = metadata.get("details", "")

        date = stash_date(metadata.get("date"))
        if date:
            result["date"] = date

        if metadata["tags"]:
            result["tags"] = [{"name": tag} for tag in metadata["tags"]]

        if metadata["performers"]:
            result["performers"] = [
                {"name": name} for name in metadata["performers"]
            ]

    except Exception as exc:
        print(f"XMP scraper error: {exc}", file=sys.stderr)

    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
