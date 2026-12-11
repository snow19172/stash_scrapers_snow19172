import json
import sys
import datetime
from pathlib import Path

from py_common import graphql
from py_common import log

## This scraper assumes that the JSON files are stored in the same directory as the media files,
## with the same name, but with .info.json or .json extensions. You can add a second directory to check
## for JSON files here. JSON file names here must match the original media file name, but with a
## .info.json or .json extension. JSON files will be taken from the media's folder first, and if not
## present there a suitably named JSON file in the below directory will be used.
alternate_json_dir = "/data/desktop_external/metadata_parent/all"


def metadata_from_json(media_id, media_type):
    query_field = {"scene": "findScene", "image": "findImage"}.get(media_type)
    if query_field is None:
        raise ValueError(f"Unsupported media type: {media_type}")

    response = graphql.callGraphQL(
        f"""
    query FilenameByMediaId($id: ID){{
      {query_field}(id: $id){{
        files {{
          path
        }}
        tags {{
          name
        }}
      }}
    }}""",
        {"id": media_id},
    )
    assert response is not None
    media = response[query_field]
    file = next(iter(media["files"]), None)
    if not file:
        log.debug(f"No files found for {media_type} {media_id}")
        return None

    file_path = Path(file["path"])
    json_files = [file_path.with_suffix(suffix) for suffix in (".info.json", ".json")]

    if alternate_json_dir:
        json_files += [Path(alternate_json_dir) / p.name for p in json_files]

    json_file = next((f for f in json_files if f.exists()), None)

    if not json_file:
        paths = "', '".join(str(p) for p in json_files)
        log.debug(f"No JSON file found for '{file_path}': tried '{paths}'")
        return None

    log.debug(f"Found JSON file: '{json_file}'")
    yt_json = json.loads(json_file.read_text(encoding="utf-8"))
    metadata = {}
    media_data = yt_json.get("media") or {}

    post_id = media_data.get("id")
    media_index = media_data.get("index")
    if post_id is not None and media_index is not None:
        metadata["title"] = f"{post_id}_{int(media_index):02d}"
    elif filename := yt_json.get("filename"):
        metadata["title"] = Path(filename).stem
    if shortcode := media_data.get("shortcode"):
        metadata["code"] = shortcode

    if url := yt_json.get("permalink"):
        metadata["urls"] = [url]
    if media_type == "scene" and (thumbnail := yt_json.get("thumbnail")):
        metadata["image"] = thumbnail
    author = yt_json.get("author") or {}
    if casts := author.get("username"):
        metadata["performers"] = [{"name": casts}]
    if studio := author.get("username"):
        metadata["studio"] = {"name": studio}

    existing_tags = [
        tag["name"]
        for tag in (media.get("tags") or [])
        if tag.get("name")
    ]
    sidecar_tags = (
        (yt_json.get("tags") or [])
        + (yt_json.get("categories") or [])
        + (yt_json.get("hashtags") or [])
        + ["Instagram"]
    )
    metadata["tags"] = [
        {"name": tag} for tag in dict.fromkeys(existing_tags + sidecar_tags)
    ]

    timestamp = yt_json.get("timestamp")
    if isinstance(timestamp, dict):
        timestamp = timestamp.get("raw")
    if isinstance(timestamp, (int, float)):
        date = datetime.datetime.fromtimestamp(
            timestamp, tz=datetime.timezone.utc
        )
        metadata["date"] = date.strftime("%Y-%m-%d")
    elif date_text := yt_json.get("date"):
        date = datetime.datetime.strptime(date_text, "%Y-%m-%d %H:%M:%S")
        metadata["date"] = date.strftime("%Y-%m-%d")

    metadata["details"] = yt_json.get("caption")

    return metadata


if __name__ == "__main__":
    input = sys.stdin.read()
    js = json.loads(input)
    scrape_mode = sys.argv[1]
    media_type = {
        "scene-by-fragment": "scene",
        "image-by-fragment": "image",
    }[scrape_mode]
    ret = metadata_from_json(js["id"], media_type)
    log.debug(json.dumps(ret))
    print(json.dumps(ret))
