# Insta scraper

The Insta scraper retrieves scene and image metadata from Instagram URLs and
Stash fragments. It uses public page data where available and can also use
yt-dlp, gallery-dl, and local JSON sidecars.

## Requirements

- Stash's scraper runner and Python 3.8+
- Optionally, `yt-dlp` and/or `gallery-dl` for richer extraction

No cookies, API keys, or sidecar directory are required for the built-in
public-page fallback. Instagram may restrict public page data, so installing
yt-dlp or gallery-dl is recommended. Private posts, login challenges, and rate
limits can prevent any unauthenticated source from returning account metadata.

## Metadata lookup order

For online extraction, the scraper:

1. Tries yt-dlp.
2. Tries gallery-dl if the first result has no account name or extraction fails.
3. Fetches the public Instagram page and checks its embedded owner data and
   Open Graph metadata if neither extractor supplies an account name.

For Stash scene and image fragments, if online sources still have no account
name, the scraper checks local sidecars when it can access the media file path:

1. Sidecars next to the media file.
2. Matching sidecar filenames in `alternate_json_dir`.
3. The username prefix in a title formatted as
   `[date_]username - shortcode [- index]`.
4. An explicit `username` or Instagram profile URL on an existing Stash
   performer or studio.

These sidecar and existing-fragment fallbacks require a Stash fragment; URL-only
scraper actions do not receive a media-file path or existing Stash performer and
studio fields.

Sidecars can use yt-dlp's `.info.json` naming or gallery-dl's `.json` and
appended-extension `.mp4.json` naming. Set `alternate_json_dir` near the top of
`Insta.py` to a directory containing sidecars that are stored elsewhere. It is
blank by default.

## Account-name priority

Within each metadata source, the first non-empty value wins; values are not
combined into multiple performers. The scraper checks, in order:

1. Top-level `username`, `user_name`, or `screen_name`.
2. Those same fields inside `user`, `author`, `uploader`, or `channel` objects.
3. A username parsed from a title formatted as
   `username - shortcode [- index]`, with an optional recognized date prefix.
   The trailing index is ignored when deriving the username and shortcode.
4. An Instagram profile URL in `profile_url`, `uploader_url`, `channel_url`,
   `author_url`, or a nested profile's `url`.
5. A value prefixed with `@` in `uploader`, `channel`, or `creator`.

The resolved account name is returned as both the performer name and the
studio name. It is also returned as the photographer for image scrapes.
Display names (`fullname`, `display_name`, `name`) and unqualified `uploader`
or `channel` values are intentionally not used as usernames. If no handle can
be identified, performer and studio are omitted rather than populated with a
display name. To change the precedence for a particular workflow, edit the
ordered fields in `account_name()` in `Insta.py`.

If a scene has no metadata title, the scraper uses
`Video by username-[shortcode]` when it can identify both values. The shortcode
comes from the extracted media ID or, for Stash fragments, the studio code or
Instagram URL.

## Date handling

A valid date returned by yt-dlp, gallery-dl, or Instagram page metadata takes
precedence. If those sources do not provide a valid date, the scraper parses a
date prefix from the metadata title or Stash fragment title and returns it as
`YYYY-MM-DD`.

Supported title date formats include `YYYY-MM-DD`, `YYYY_MM_DD`, `YYYY.MM.DD`,
`YYYY/MM/DD`, `YYYYMMDD`, and month/day/year or day/month/year dates separated
by `-`, `_`, `.`, or `/`. When a slash, dash, or dot date is ambiguous, it is
interpreted as month/day/year first.

## Filtering title formats in Stash

Use the **Title → Matches Regex** filter with this expression to find dated
titles in the `date_username - shortcode` format, with or without a trailing
numeric index:

```regex
^[0-9]{4}-[0-9]{2}-[0-9]{2}_[A-Za-z0-9._]+ - [A-Za-z0-9_-]+( - [0-9]+)?$
```

To find titles that do **not** use that format, choose **Title → Does Not Match
Regex** and use the same expression. To filter the indexed and unindexed
variants separately, use:

With a numeric index:

```regex
^[0-9]{4}-[0-9]{2}-[0-9]{2}_[A-Za-z0-9._]+ - [A-Za-z0-9_-]+ - [0-9]+$
```

Without an index:

```regex
^[0-9]{4}-[0-9]{2}-[0-9]{2}_[A-Za-z0-9._]+ - [A-Za-z0-9_-]+$
```

For the undated `username - shortcode [- index]` format, use:

```regex
^[A-Za-z0-9._]+ - [A-Za-z0-9_-]+( - [0-9]+)?$
```

The expressions are anchored to the whole title. The optional final index is
assumed to be numeric; adjust `[0-9]+` if your index format differs.

## Supported scraper actions

The scraper YAML registers:

- `sceneByURL` and `sceneByFragment`
- `imageByURL` and `imageByFragment`

Scene fragments can supply a URL, a title in the form
`[date_]username - shortcode [- index]`, or a studio code from which the
Instagram post URL can be constructed.
