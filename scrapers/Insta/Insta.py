#!/usr/bin/env python3

import json
import re
import subprocess
import sys
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen

try:
    import yt_dlp
except ImportError:
    yt_dlp = None

alternate_json_dir = ""


def first_value(value):
    """Return the first useful scalar, handling nulls and nested arrays."""
    if isinstance(value, (list, tuple)):
        for item in value:
            result = first_value(item)
            if result:
                return result
        return None

    if isinstance(value, dict):
        # yt-dlp sometimes represents a value as a structured object.
        for key in ("name", "url", "url_list", "value"):
            if key in value:
                result = first_value(value[key])
                if result:
                    return result
        return None

    if value is None or isinstance(value, bool):
        return None

    text = str(value).strip()
    return text or None


def thumbnail_url(info):
    """Handle thumbnail as a URL, object, array, or missing/null value."""
    for key in (
        "thumbnail",
        "thumbnails",
        "cover",
        "origin_cover",
        "display_url",
    ):
        result = first_value(info.get(key))
        if result and result.startswith(("http://", "https://")):
            return result

    return None


def normalize_date(info):
    """Convert yt-dlp's YYYYMMDD or timestamp to Stash's YYYY-MM-DD."""
    upload_date = first_value(info.get("upload_date")) or first_value(
        info.get("date")
    )
    if upload_date:
        for fmt in ("%Y%m%d", "%Y-%m-%d"):
            try:
                return datetime.strptime(upload_date, fmt).strftime("%Y-%m-%d")
            except ValueError:
                pass
        try:
            return datetime.fromisoformat(
                upload_date.replace("Z", "+00:00")
            ).strftime("%Y-%m-%d")
        except ValueError:
            pass

    timestamp = info.get("timestamp")
    if isinstance(timestamp, (int, float)):
        try:
            return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d")
        except (OverflowError, OSError, ValueError):
            pass

    return None


def title_date_and_remainder(title):
    title = first_value(title) or ""
    match = re.match(
        r"^\s*(\d{4}(?:[-_./]\d{2}[-_./]\d{2}|\d{4})"
        r"|\d{1,2}[-_./]\d{1,2}[-_./]\d{4})[_\s-]+",
        title,
    )
    if not match:
        return None, title

    date_text = match.group(1)
    remainder = title[match.end():].strip()
    for date_format in (
        "%Y-%m-%d",
        "%Y_%m_%d",
        "%Y.%m.%d",
        "%Y/%m/%d",
        "%Y%m%d",
        "%m-%d-%Y",
        "%m_%d_%Y",
        "%m.%d.%Y",
        "%m/%d/%Y",
        "%d-%m-%Y",
        "%d_%m_%Y",
        "%d.%m.%Y",
        "%d/%m/%Y",
    ):
        try:
            parsed_date = datetime.strptime(date_text, date_format)
            return parsed_date.strftime("%Y-%m-%d"), remainder
        except ValueError:
            pass

    return None, remainder


def instagram_username(value):
    if isinstance(value, dict):
        value = (
            value.get("username")
            or value.get("user_name")
            or value.get("screen_name")
        )
    username = first_value(value)
    if username and username.startswith("@"):
        username = username[1:]
    if username and re.fullmatch(r"[A-Za-z0-9._]{1,30}", username):
        return username
    return None


def username_from_profile_url(value):
    url = first_value(value)
    if not url:
        return None

    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if host != "instagram.com" and not host.endswith(".instagram.com"):
        return None

    segments = [segment for segment in parsed.path.split("/") if segment]
    if len(segments) != 1 or segments[0].lower() in {
        "accounts",
        "explore",
        "p",
        "reel",
        "reels",
        "stories",
        "tv",
    }:
        return None
    return instagram_username(segments[0])


def title_account_and_shortcode(title):
    _, remainder = title_date_and_remainder(title)
    if match := re.fullmatch(
        r"\s*(.+?)\s+-\s+([A-Za-z0-9_-]+)(?:\s+-\s+[0-9]+)?\s*",
        remainder,
    ):
        return instagram_username(match.group(1).strip()), match.group(2)
    return None, None


def title_account_name(title):
    username, _ = title_account_and_shortcode(title)
    return username


def validate_insta_url(url):
    if not isinstance(url, str) or not url.strip():
        raise ValueError("Missing Instagram URL")

    parsed = urlparse(url.strip())
    host = (parsed.hostname or "").lower()

    if parsed.scheme not in ("http", "https"):
        raise ValueError("URL must use http or https")

    if not (host == "instagram.com" or host.endswith(".instagram.com")):
        raise ValueError("Only Instagram URLs are supported")

    if parsed.username or parsed.password:
        raise ValueError("URLs with embedded credentials are not supported")

    return url.strip()


def scene_url_from_fragment(fragment):
    if not isinstance(fragment, dict):
        raise ValueError("Stash scene fragment must be a JSON object")

    if sidecar_url := first_value(fragment.get("url")):
        return validate_insta_url(sidecar_url)

    title = first_value(fragment.get("title"))
    _, shortcode = title_account_and_shortcode(title)
    if shortcode:
        return f"https://www.instagram.com/p/{shortcode}"

    studio = fragment.get("studio")
    studio_code = first_value(studio.get("code")) if isinstance(studio, dict) else None
    if studio_code:
        if studio_code.startswith(("http://", "https://")):
            return validate_insta_url(studio_code)
        if re.fullmatch(r"[A-Za-z0-9_-]+", studio_code):
            return f"https://www.instagram.com/p/{studio_code}"

    raise ValueError(
        "No Instagram URL parsed from the fragment, title, or studio code"
    )


def extract_with_yt_dlp(url):
    if yt_dlp is None:
        raise RuntimeError("yt-dlp is not installed")
    options = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "noplaylist": True,
        "socket_timeout": 20,
        "retries": 1,
    }

    with yt_dlp.YoutubeDL(options) as ydl:
        info = ydl.extract_info(url, download=False)

    # Defensively handle playlist-like results, nulls, and unexpected shapes.
    if not isinstance(info, dict):
        raise ValueError("Instagram returned no usable metadata")

    entries = info.get("entries")
    if isinstance(entries, (list, tuple)):
        info = next((entry for entry in entries if isinstance(entry, dict)), None)

    if not isinstance(info, dict) or not info:
        raise ValueError("Instagram returned no usable media metadata")

    return info


def gallery_dl_info(stdout):
    try:
        payload = json.loads(stdout)
    except json.JSONDecodeError:
        payload = [
            json.loads(line)
            for line in stdout.splitlines()
            if line.strip()
        ]

    events = payload if isinstance(payload, list) else [payload]
    records = []
    for event in events:
        if isinstance(event, dict):
            records.append(event)
        elif isinstance(event, list):
            records.extend(item for item in event if isinstance(item, dict))

    merged = {}
    for record in records:
        if (
            record.get("category") == "instagram"
            or "post_url" in record
            or "post_shortcode" in record
        ):
            merged.update(record)

    if not merged:
        raise ValueError("gallery-dl returned no Instagram metadata")

    return merged


def extract_with_gallery_dl(url):
    command = [
        sys.executable,
        "-m",
        "gallery_dl",
        "--quiet",
        "--simulate",
        "--dump-json",
        "--range",
        "1",
        "--no-input",
        "--retries",
        "1",
        "--http-timeout",
        "20",
        url,
    ]
    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    if result.returncode:
        detail = (result.stderr or result.stdout).strip()
        if detail:
            detail = detail[-400:]
        raise RuntimeError(
            f"gallery-dl exited with status {result.returncode}"
            + (f": {detail}" if detail else "")
        )

    return gallery_dl_info(result.stdout)


class InstagramPageParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.metadata = {}

    def handle_starttag(self, tag, attrs):
        if tag != "meta":
            return
        attributes = dict(attrs)
        key = (attributes.get("property") or attributes.get("name") or "").lower()
        if key and (content := attributes.get("content")):
            self.metadata[key] = content


def extract_from_instagram_page(url):
    request = Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urlopen(request, timeout=20) as response:
        page = response.read(8_000_000).decode("utf-8", errors="replace")

    owner_match = re.search(
        r'"owner"\s*:\s*\{.{0,2048}?"username"\s*:\s*"([A-Za-z0-9._]+)"',
        page,
        re.DOTALL,
    )
    if owner_match and (
        username := instagram_username(owner_match.group(1))
    ):
        return {"username": username}

    parser = InstagramPageParser()
    parser.feed(page)
    title = parser.metadata.get("og:title", "")

    for pattern in (
        r"^\s*[^()]*\(@([A-Za-z0-9._]+)\)",
        r"^\s*@([A-Za-z0-9._]+)\b",
    ):
        if match := re.search(pattern, title, re.IGNORECASE):
            if username := instagram_username(match.group(1)):
                return {"username": username}

    raise ValueError("Instagram page did not expose a public account username")


def merge_media_info(primary, fallback):
    merged = dict(fallback)
    for key, value in primary.items():
        if value is not None and value != "":
            merged[key] = value
    if not account_name(primary) and (
        username := account_name(fallback)
    ):
        merged["username"] = username
    return merged


def extract_media(url):
    info = {}
    failures = []

    try:
        info = extract_with_yt_dlp(url)
    except Exception as exc:
        failures.append(f"yt-dlp: {exc}")

    if account_name(info):
        return info

    try:
        info = merge_media_info(info, extract_with_gallery_dl(url))
    except Exception as exc:
        failures.append(f"gallery-dl: {exc}")

    if account_name(info):
        return info

    try:
        info = merge_media_info(info, extract_from_instagram_page(url))
    except Exception as exc:
        failures.append(f"Instagram page: {exc}")

    if info:
        if not account_name(info) and failures:
            print(
                "Insta scraper warning: no account name was found; "
                + "; ".join(failures),
                file=sys.stderr,
            )
        return info

    raise RuntimeError(
        "Metadata extraction failed: " + "; ".join(failures)
    )


def local_sidecar_paths(fragment):
    files = fragment.get("files")
    if isinstance(files, dict):
        files = [files]
    if not isinstance(files, (list, tuple)):
        return []

    local_paths = []
    for media_file in files:
        if not isinstance(media_file, dict):
            continue
        if not (media_path := first_value(media_file.get("path"))):
            continue

        path = Path(media_path)
        suffixes = [".info.json", ".json"]
        if path.suffix:
            suffixes.append(f"{path.suffix}.json")
        for suffix in suffixes:
            sidecar = path.with_suffix(suffix)
            if sidecar not in local_paths:
                local_paths.append(sidecar)

    if alternate_json_dir:
        alternate_dir = Path(alternate_json_dir)
        local_paths.extend(
            alternate_dir / path.name for path in tuple(local_paths)
        )

    return local_paths


def read_sidecar(path):
    contents = path.read_text(encoding="utf-8")
    try:
        payload = json.loads(contents)
    except json.JSONDecodeError:
        return gallery_dl_info(contents)

    if isinstance(payload, dict) and payload:
        return payload
    if isinstance(payload, list):
        return gallery_dl_info(contents)
    raise ValueError("Sidecar JSON did not contain usable metadata")


def local_sidecar_info(fragment):
    for path in local_sidecar_paths(fragment):
        try:
            if not path.is_file():
                continue
            return read_sidecar(path)
        except (OSError, UnicodeError, ValueError) as exc:
            print(
                f"Insta scraper warning: could not read sidecar {path}: {exc}",
                file=sys.stderr,
            )
    return None


def fragment_account_name(fragment):
    if username := title_account_name(fragment.get("title")):
        return username

    performers = fragment.get("performers")
    if isinstance(performers, (list, tuple)):
        for performer in performers:
            if isinstance(performer, dict):
                name = instagram_username(performer.get("username"))
                if not name:
                    name = username_from_profile_url(performer.get("url"))
            else:
                name = instagram_username(performer)
            if name:
                return name

    studio = fragment.get("studio")
    if isinstance(studio, dict):
        if username := instagram_username(studio.get("username")):
            return username
        if username := username_from_profile_url(studio.get("url")):
            return username

    return None


def extract_media_or_url(url, fragment=None):
    try:
        info = extract_media(url)
    except RuntimeError as exc:
        print(f"Insta scraper warning: {exc}", file=sys.stderr)
        info = {}

    if fragment is not None and not account_name(info):
        if sidecar_info := local_sidecar_info(fragment):
            info = merge_media_info(info, sidecar_info)

    if fragment is not None and not account_name(info):
        if username := fragment_account_name(fragment):
            info = dict(info)
            info["username"] = username

    if fragment is not None and not normalize_date(info):
        title_date, _ = title_date_and_remainder(fragment.get("title"))
        if title_date:
            info = dict(info)
            info["upload_date"] = title_date.replace("-", "")

    return info


def account_name(info):
    # Display-name fields are intentionally excluded from account attribution.
    profile_fields = ("username", "user_name", "screen_name")
    for key in profile_fields:
        if username := instagram_username(info.get(key)):
            return username

    profile_containers = ("user", "author", "uploader", "channel")
    for container in profile_containers:
        profile = info.get(container)
        if isinstance(profile, dict):
            for key in profile_fields:
                if username := instagram_username(profile.get(key)):
                    return username

    if username := title_account_name(info.get("title")):
        return username

    for key in ("profile_url", "uploader_url", "channel_url", "author_url"):
        if username := username_from_profile_url(info.get(key)):
            return username

    for key in ("uploader", "channel", "creator"):
        value = first_value(info.get(key))
        if value and value.startswith("@"):
            if username := instagram_username(value):
                return username

    for container in profile_containers:
        profile = info.get(container)
        if isinstance(profile, dict):
            for key in ("profile_url", "url"):
                if username := username_from_profile_url(profile.get(key)):
                    return username

    return None


def media_metadata(info, url):
    title = first_value(info.get("title"))
    description = first_value(info.get("description"))
    uploader = account_name(info)
    date = normalize_date(info)
    if not date:
        date, _ = title_date_and_remainder(title)
    media_id = (
        first_value(info.get("id"))
        or first_value(info.get("post_shortcode"))
        or first_value(info.get("post_id"))
    )
    if not media_id:
        match = re.search(r"/(?:video|reel|p)/([^/?#]+)", url)
        if match:
            media_id = match.group(1)
    webpage_url = first_value(info.get("webpage_url")) or first_value(
        info.get("post_url")
    ) or url

    metadata = {
        "title": title,
        "code": media_id,
        "date": date,
        "details": description,
        "url": webpage_url,
        "uploader": uploader,
        "tags": info.get("tags"),
    }

    return {key: value for key, value in metadata.items() if value is not None}


def fallback_scene_title(info, fragment, url):
    metadata = media_metadata(info, url)
    username = metadata.get("uploader")
    if not username:
        username = fragment_account_name(fragment)

    studio = fragment.get("studio")
    studio_code = first_value(studio.get("code")) if isinstance(studio, dict) else None
    short_code = metadata.get("code") or studio_code
    if short_code and short_code.startswith(("http://", "https://")):
        match = re.search(r"/(?:video|reel|p)/([^/?#]+)", short_code)
        short_code = match.group(1) if match else None
    elif short_code and not re.fullmatch(r"[A-Za-z0-9_-]+", short_code):
        short_code = None

    if username and short_code:
        return f"Video by {username}-[{short_code}]"
    return None


def scene_from_info(info, url, fallback_title=None):
    metadata = media_metadata(info, url)
    title = metadata.get("title")
    media_id = metadata.get("code")

    scene = {}
    if title and media_id:
        scene["title"] = title if title == media_id else f"{title}-[{media_id}]"
    elif title:
        scene["title"] = title

    if media_id:
        scene["code"] = media_id

    if not title and (fallback_title := first_value(fallback_title)):
        scene["title"] = fallback_title

    for key in ("date", "details", "url"):
        if key in metadata:
            scene[key] = metadata[key]

    if image := thumbnail_url(info):
        scene["image"] = image

    # Stash expects the scene's studio and performers as objects.
    if uploader := metadata.get("uploader"):
        scene["studio"] = {"name": uploader}
        scene["performers"] = [{"name": uploader}]

    # Omit fields with no value instead of returning nulls.
    return {key: value for key, value in scene.items() if value is not None}


def image_from_info(info, url):
    metadata = media_metadata(info, url)
    image = {
        key: metadata[key]
        for key in ("title", "code", "date", "details")
        if key in metadata
    }
    image["urls"] = [metadata["url"]]

    if uploader := metadata.get("uploader"):
        image["photographer"] = uploader
        image["studio"] = {"name": uploader}
        image["performers"] = [{"name": uploader}]

    tags = metadata.get("tags")
    if isinstance(tags, (list, tuple)):
        image["tags"] = [
            {"name": name}
            for tag in tags
            if (name := first_value(tag))
        ]

    return image


def image_url_from_fragment(fragment):
    if not isinstance(fragment, dict):
        raise ValueError("Stash image fragment must be a JSON object")

    candidates = []
    for key in ("url", "urls", "title"):
        value = fragment.get(key)
        if isinstance(value, str):
            candidates.append(value)
        elif isinstance(value, (list, tuple)):
            candidates.extend(item for item in value if isinstance(item, str))
            candidates.extend(
                item["url"]
                for item in value
                if isinstance(item, dict) and isinstance(item.get("url"), str)
            )
        elif isinstance(value, dict) and isinstance(value.get("url"), str):
            candidates.append(value["url"])

    for candidate in candidates:
        match = re.search(r"https?://[^\s\"'<>]+", candidate)
        if not match:
            continue
        try:
            return validate_insta_url(match.group(0).rstrip(".,);]"))
        except ValueError:
            continue

    raise ValueError("No Instagram URL found in the image fragment")


def main():
    try:
        request = json.loads(sys.stdin.read() or "{}")
        if not isinstance(request, dict):
            raise ValueError("Stash input must be a JSON object")

        operation = sys.argv[1] if len(sys.argv) > 1 else "scene-by-url"
        if operation == "image-by-fragment":
            url = image_url_from_fragment(request)
            result = image_from_info(extract_media_or_url(url, request), url)
        elif operation == "scene-by-fragment":
            url = scene_url_from_fragment(request)
            info = extract_media_or_url(url, request)
            result = scene_from_info(
                info,
                url,
                fallback_title=fallback_scene_title(info, request, url),
            )
        elif operation == "image-by-url":
            url = validate_insta_url(request.get("url"))
            result = image_from_info(extract_media_or_url(url), url)
        elif operation in ("scene-by-url", ""):
            url = validate_insta_url(request.get("url"))
            info = extract_media_or_url(url)
            result = scene_from_info(
                info,
                url,
                fallback_title=fallback_scene_title(info, {}, url),
            )
        else:
            raise ValueError(f"Unsupported scraper operation: {operation}")

        print(json.dumps(result, ensure_ascii=False))

    except Exception as exc:
        # Stash expects JSON on stdout; send diagnostic details to stderr.
        print(f"Insta scraper error: {exc}", file=sys.stderr)
        print("{}")


if __name__ == "__main__":
    main()
