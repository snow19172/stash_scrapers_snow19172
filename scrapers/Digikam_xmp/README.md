# digiKam XMP Scraper for Stash

A local metadata scraper that reads digiKam XMP sidecar files and returns metadata for Stash scenes and images.

## Features

- Reads adjacent XMP sidecars using either `media.ext.xmp` or `media.xmp` naming.
- Imports the XMP title, description, date, and multiple tags.
- Converts subjects in the form `people/{name}` into Stash performers, removing the `people/` prefix.
- Returns blank `details` when the description is missing, the sidecar is unavailable, or parsing fails.
- Uses only Python’s standard library; no extra packages are required.

## Files

- `DigikamXMP.yml` — Stash scraper configuration.
- `digikam_xmp.py` — XMP reader and metadata mapper.

Keep both files together in the configured Stash Scrapers Path.

## Requirements

- Stash with script-scraper support.
- Python 3.
- digiKam XMP sidecar files stored beside their media files.

## Installation

1. Copy `DigikamXMP.yml` and `digikam_xmp.py` into your configured **Scrapers Path**. The default is usually `~/.stash/scrapers`.
2. In Stash, check **Settings → System → Application Paths** and set the Python executable path if Stash cannot find Python.
3. Reload scrapers from **Scrape with… → Reload scrapers**.
4. Open a scene or image and choose **Scrape with… → digiKam XMP**.

If you manually edited or copied the files, reload the scrapers before using them.

## Sidecar file names

For a media file such as `photo.jpg`, the scraper checks for:

1. `photo.jpg.xmp`
2. `photo.xmp`

The first matching file is used.

## Metadata mapping

| XMP metadata | Stash field | Behavior |
|---|---|---|
| `dc:title` | Title | Uses the first non-empty title found. |
| `dc:description` | Details | Uses the first non-empty description; defaults to an empty string. |
| `xmp:CreateDate`, `photoshop:DateCreated`, or `exif:DateTimeOriginal` | Date | Converts ISO-style dates to `YYYY-MM-DD` where possible. |
| `dc:subject`, `digiKam:TagsList`, or keyword values | Tags | Imports multiple values as Stash tags. |
| A subject beginning with `people/` | Performers | Removes `people/` and imports the remaining value as a performer name. |

For example, subjects `landscape`, `people/Alex`, and `people/Jamie` become the tag `landscape` and performers `Alex` and `Jamie`.

Duplicate tag and performer names are removed without regard to capitalization.

## Troubleshooting

- **No local media path found:** The scraper needs a local media path in the Stash fragment. Check the Stash logs and confirm the scraper is being run on an existing scene or image.
- **No XMP sidecar found:** Confirm the sidecar is in the same directory as the media file and uses one of the supported filenames.
- **Python not found:** Set the Python executable in **Settings → System → Application Paths**.
- **Unexpected or missing metadata:** Check that the metadata is present in the XMP file. Errors are written to stderr; the scraper returns blank `details` if it cannot read or parse the sidecar.

## Repository: 
[https://github.com/snow19172/stash_scrapers_snow19172](https://snow19172.github.io/stash_scrapers_snow19172/)

## Source index URL: 
[https://snow19172.github.io/stash_scrapers_snow19172/main/index.yml](https://snow19172.github.io/stash_scrapers_snow19172/main/index.yml)