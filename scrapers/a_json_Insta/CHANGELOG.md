# Changelog

## Unreleased

- Added support for both `sceneByFragment` and `imageByFragment`, using the
  matching Stash scene or image lookup.
- Mapped Instagram sidecar metadata to scene and image fields, including URLs,
  studio, tags, and dates; filenames now provide titles regardless of extension.
- Included thumbnail URLs for scenes and made author and timestamp handling safe
  when those properties are missing.
- Added the media shortcode as the Stash scene/image code and included sidecar
  hashtags plus a static `Instagram` tag.
- Included existing Stash tags in the scraper result so applying it preserves
  them alongside sidecar tags.
- Generate titles from the media ID and a two-digit minimum index, falling back
  to the filename when those fields are unavailable.
