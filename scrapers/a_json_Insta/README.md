# a_json_Insta

A Stash scraper for scenes and images that reads Instagram metadata from a JSON
sidecar file generated with [Gramoire] (<https://greasyfork.org/en/scripts/566467-gramoire-an-actual-good-instagram-downloader>) downloader script.

## Requirements

- Stash's scraper runner
- Python
- The `py_common` library available to the scraper

The plugin is registered as both `sceneByFragment` and `imageByFragment` in
`a_json_Insta.yml`. Each entry passes its media type to the script so it looks
up the corresponding Stash scene or image.

## Sidecar lookup

For a media file such as `photo.jpg` or `video.mp4`, the scraper checks for
`photo.info.json`/`photo.json` or `video.info.json`/`video.json` in the file's
directory. If neither exists, it checks for matching filenames in
`/data/desktop_external/metadata_parent/all`. Change `alternate_json_dir` in
`a_json_Insta.py` to use a different fallback directory, or set it to an empty
string to disable that lookup.

## Metadata mapping

The scraper reads these JSON properties:

| JSON property | Stash scene and image fields |
| --- | --- |
| `media.id` and `media.index` | `title` as `id_index` (index padded to at least two digits, e.g. `3721666757178542612_01`); falls back to `filename` without its extension |
| `media.shortcode` | `code` |
| `permalink` | `urls` |
| `author.username` | `performers` and `studio` |
| Existing Stash tags, `tags`, `categories`, and `hashtags`, plus the static `Instagram` tag | `tags` |
| `timestamp` or `timestamp.raw` (Unix timestamp), or `date` (`YYYY-MM-DD HH:MM:SS`) | `date` |
| `caption` | `details` |

Scenes also receive `thumbnail` as their `image` URL. Image scrapes omit that
field because the image already exists in Stash. Existing Stash tags are
preserved alongside the sidecar tags, with duplicate names removed.
