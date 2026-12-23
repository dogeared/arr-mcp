# arr-mcp

[![Version](https://img.shields.io/badge/dynamic/toml?url=https%3A%2F%2Fraw.githubusercontent.com%2Fdogeared%2Farr-mcp%2Fmain%2Fpyproject.toml&query=%24.project.version&label=version&color=blue)](CHANGELOG.md)
[![Latest release](https://img.shields.io/github/v/release/dogeared/arr-mcp?sort=semver&label=release)](https://github.com/dogeared/arr-mcp/releases)
[![CI](https://github.com/dogeared/arr-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/dogeared/arr-mcp/actions/workflows/ci.yml)
[![Coverage](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Fdogeared%2Farr-mcp%2Fbadges%2Fcoverage.json)](https://github.com/dogeared/arr-mcp/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13-blue)](pyproject.toml)
[![License: MIT](https://img.shields.io/github/license/dogeared/arr-mcp)](LICENSE)

A [Model Context Protocol](https://modelcontextprotocol.io) (MCP) server that puts
a self-hosted media stack behind clean, typed tools:
**Sonarr**, **Radarr**, **Prowlarr**, **Bazarr**, **Jellyseerr** and **Jellyfin**.

An MCP client such as Claude calls those tools directly against each app's REST
API, so there's no browser automation, no screen-scraping and no VPN into your
LAN. The server holds every API key itself; the client only ever sees tool
results.

```
 MCP client (Claude, Claude Code, …)
        │  HTTPS  +  Authorization: Bearer <MCP_AUTH_TOKEN>
        ▼
 ┌──────────────┐   X-Api-Key / X-Emby-Token   ┌──────────────────────────┐
 │   arr-mcp    │ ───────────────────────────▶ │ Sonarr  Radarr  Prowlarr │
 │ (Docker, LAN)│                              │ Bazarr  Jellyseerr       │
 └──────────────┘                              │ Jellyfin                 │
                                               └──────────────────────────┘
```

## Contents

- [Features](#features)
- [Requirements](#requirements)
- [Quick start](#quick-start)
- [Configuration](#configuration)
- [Connecting an MCP client](#connecting-an-mcp-client)
- [Exposing it outside your LAN](#exposing-it-outside-your-lan)
- [Tool reference](#tool-reference)
- [Example prompts](#example-prompts)
- [Security model](#security-model)
- [Troubleshooting](#troubleshooting)
- [Development](#development)
- [Versioning and releases](#versioning-and-releases)
- [License](#license)

## Features

- **91 tools** covering day-to-day media management: health checks, library
  browsing, missing episodes, searches, interactive release picking, queue
  cleanup, adding/editing/removing series and movies, indexer management,
  subtitle search/download/sync, request approval, Jellyfin transcode
  inspection and artwork repair.
- **Guarded writes.** Anything that deletes, grabs, adds, edits, downloads or
  refreshes defaults to `confirm=False` and returns a *preview* of exactly what
  would happen. The client has to call again with `confirm=True` to act.
- **Every service is optional.** Configure only the apps you run; the others'
  tools return a clear "not configured" error.
- **Streamable HTTP transport** (what remote MCP connectors use) with a
  required bearer token, compared in constant time.
- **Small and dependency-light**: `mcp`, `httpx`, `PyYAML` and `uvicorn`. Runs as a
  non-root user in a slim Python container.

## Requirements

- Docker with Compose v2 (recommended), **or** Python 3.11+.
- Network access from the container to each service you configure.
- An API key for each service (see [Finding API keys](#finding-api-keys)).
- App APIs used: Sonarr and Radarr API v3, Prowlarr and Jellyseerr API v1,
  Bazarr's `/api`, and Jellyfin's root REST API. Current releases of each app
  expose these.

## Quick start

```bash
git clone https://github.com/dogeared/arr-mcp.git
cd arr-mcp
cp config.example.env .env

# Generate a bearer token and paste it into .env as MCP_AUTH_TOKEN
python3 -c "import secrets; print(secrets.token_urlsafe(48))"

# Fill in each service's URL and API key in .env, then:
docker compose up -d --build
docker logs arr-mcp          # "arr-mcp 6.1.0 listening on 0.0.0.0:8787"
```

Check it's up and your token works:

```bash
curl -s -o /dev/null -w "%{http_code}\n" \
  -H "Authorization: Bearer $YOUR_TOKEN" http://localhost:8787/mcp
```

`400` or `406` (a complaint about a missing MCP session) means the server is up
and the token was accepted. `401` means the token is wrong or missing.

### Running without Docker

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
set -a; source .env; set +a
python server.py
```

## Configuration

To shorten the catalog, set `MCP_CONFIGURED_ONLY=true` to omit services without credentials. To select specific services, use `MCP_ENABLED_SERVICES=sonarr,radarr`. Excluded services appear as unconfigured in stack_health. Bazarr episode downloads and sync also require Sonarr. Use `MCP_DISABLED_TOOLS=sonarr_delete_series,radarr_delete_movie` to omit individual tools. Names are exact and case-sensitive. Restart to apply. These catalog filters are not a substitute for service permissions.


All configuration is through environment variables, normally kept in `.env`
(git-ignored and docker-ignored). `config.example.env` is a commented template.

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `MCP_VIEWER_TOKEN` | no | – | Optional read access over HTTP |
| `MCP_OPERATOR_TOKEN` | no | – | Optional read, add and search access over HTTP |
| `MCP_AUTH_TOKEN` | **yes** | – | Bearer token clients must send. The server refuses to start without it. |
| `MCP_ALLOW_UNAUTHENTICATED` | no | `false` | Local development only: allow an empty `MCP_AUTH_TOKEN`. Never use this on a reachable host. |
| `MCP_ALLOWED_HOSTS` | no | loopback only | Additional comma-separated Host values, including the port when sent. |
| `MCP_ALLOWED_ORIGINS` | no | HTTP loopback only | Additional trusted Origin values, including scheme, separated by commas. |
| `HOST` | no | `0.0.0.0` | Interface to bind inside the container. |
| `PORT` | no | `8787` | Port to listen on. |
| `SONARR_URL` / `SONARR_API_KEY` | no | – | Sonarr base URL (e.g. `http://sonarr:8989`) and API key. |
| `RADARR_URL` / `RADARR_API_KEY` | no | – | Radarr base URL and API key. |
| `PROWLARR_URL` / `PROWLARR_API_KEY` | no | – | Prowlarr base URL and API key. |
| `BAZARR_URL` / `BAZARR_API_KEY` | no | – | Bazarr base URL and API key. |
| `JELLYSEERR_URL` / `JELLYSEERR_API_KEY` | no | – | Jellyseerr base URL and API key. |
| `SEERR_URL` / `SEERR_API_KEY` | no | – | Seerr overrides the Jellyseerr pair. Supplying only one stops startup. |
| `JELLYFIN_URL` / `JELLYFIN_API_KEY` | no | – | Jellyfin base URL and API key. |
| `PLEX_URL` / `PLEX_TOKEN` | no | – | Plex Media Server root URL and access token |
| `EMBY_URL` / `EMBY_API_KEY` | no | – | Emby server root and API key |
| `RECYCLARR_CONFIG` | no | – | A trusted local YAML configuration path |

A service is enabled only when **both** its URL and key are set. URLs are
whatever the *container* can reach: a LAN IP or hostname, a Docker service name
on a shared network, or `host.docker.internal` for something running on the
Docker host itself (the compose file maps that name for you). Don't include an
`/api` suffix; the server adds the right prefix per app.

### Multiple Sonarr or Radarr servers

Set `RADARR_INSTANCES=4k,hd` with `RADARR_4K_URL`, `RADARR_4K_API_KEY` and the corresponding HD pair. Use the same pattern for Sonarr. Names use lowercase letters, digits and underscores. The existing URL and key are the reserved `default` instance.

All Sonarr and Radarr tools in the table below also accept `instance`. Reads default to the original server. With named servers enabled, write-capable tools require an explicit instance even for previews. Use the same instance for lookup, preview and confirmation. Supply the returned `preview_instance` along with `instance` on confirmation to catch accidental changes. This is a consistency check, not proof of approval. IDs are local to each server. Bazarr and stack health still use the original servers.

### Finding API keys

| App | Where |
|---|---|
| Sonarr, Radarr, Prowlarr | Settings → General → Security → API Key |
| Bazarr | Settings → General → Security → API Key |
| Jellyseerr | Settings → General → API Key |
| Jellyfin | Dashboard → API Keys → **+** (create one named e.g. `arr-mcp`) |

## Connecting an MCP client

### Local stdio clients

Set the command to the absolute path of your virtualenv Python and the arguments to `["/absolute/path/to/arr-mcp/server.py", "--stdio"]`. Supply service URLs and keys in the client environment. This mode opens no HTTP port and uses no bearer token. Only use it with a trusted local client that can access those credentials. The default HTTP mode is unchanged.

### Remote HTTP clients

The MCP endpoint is `http(s)://<host>:<port>/mcp` and every request must carry
`Authorization: Bearer <MCP_AUTH_TOKEN>`.

For LAN, Docker, or reverse proxy access, set `MCP_ALLOWED_HOSTS` in `.env`
to the Host header the server receives. For example, use
`MCP_ALLOWED_HOSTS=nas.local:8787,arr-mcp.example.com` for direct NAS access
and a proxy that forwards the public hostname. An unlisted host returns HTTP
421 even with a valid token. If your client sends an Origin header, also
set `MCP_ALLOWED_ORIGINS` to its trusted origin, such as
`https://arr-mcp.example.com`. Recreate the container after editing `.env`.

**Claude Code**

```bash
claude mcp add --transport http arr-mcp https://arr-mcp.example.com/mcp \
  --header "Authorization: Bearer $YOUR_TOKEN"
```

**Claude (web, desktop and mobile)**: Settings → Connectors → *Add custom
connector*, with the `/mcp` URL. The endpoint must be reachable from the
internet over HTTPS, so see [the next section](#exposing-it-outside-your-lan).
Send the token in one of two ways:

- Choose **API key**, set **Send as** to **Authorization: Bearer**, and enter
  the bare token.
- Or add a request header named `authorization` with the value
  `Bearer <MCP_AUTH_TOKEN>`. Header values are sent verbatim, so a bare token in
  a header gets a 401.

To rotate the token, remove the connector and add it again.

**Other clients**: anything that speaks MCP's streamable HTTP transport and can
send a custom header works the same way.

## Exposing it outside your LAN

Cloud-hosted clients need an HTTPS URL. A Cloudflare Tunnel is the simplest
option and needs no open ports on your router:

1. In the Cloudflare Zero Trust dashboard, create a tunnel and copy its token.
2. Either uncomment the `cloudflared` service in `docker-compose.yml` and put the
   token in `.env` as `CLOUDFLARE_TUNNEL_TOKEN`, or add a public hostname to a
   tunnel you already run.
3. Map the hostname (e.g. `arr-mcp.example.com`) to `http://arr-mcp:8787`
   (same compose network) or `http://localhost:8787` (tunnel on the host).
4. Optionally put **Cloudflare Access** in front of the hostname as a second
   layer on top of the bearer token.

The compose file publishes port 8787 on all host interfaces so other
containers can reach it. If a tunnel on the same host is the only way in, change
the mapping to `"127.0.0.1:8787:8787"`.

## Tool reference

**Kind** is one of:

- **read**: never changes anything.
- **write**: changes state immediately (triggers a search, toggles monitoring,
  creates a tag, enables/disables an indexer, clears one series' blocklist).
  None of these delete data.
- **guarded write**: with the default `confirm=False` it changes **nothing** and
  returns a preview. Call it again with `confirm=True` to act.

`?` marks an optional parameter. Full parameter docs are in each tool's
description, which your MCP client shows to the model.

#### Overview

| Tool | Parameters | Kind | What it does |
|---|---|---|---|
| `stack_health` | `detailed`? | read | Set `detailed=True` for latency and failure reasons. Each service has five seconds to respond. Ping every configured service and report which are up. Cheap and safe; use this first to confirm the stack is reachable before other calls. Also reports this server's own version under `arr_mcp_version`. |
| `stack_config_check` | none | read | Read full libraries to check default manager roots, library paths and core service reachability. Reports counts without paths or credentials. |
| `stack_trace_request` | `request_id` | read | Match a Seerr request to the configured library, up to 20 queue rows and Jellyfin by TMDB or TVDB ID. A TV match is series-wide. Jellyfin stops at the first match or reports an incomplete scan after 40 pages. Check instance and edition separately. |
| `stack_diagnose_import` | `service`, `queue_id`, `instance`? | read | Explain a queue entry using manager state, messages and recent history for that download. Messages can include paths. |
| `stack_diagnose_missing` | `media_type`, `media_id`, `instance`? | read | Check an episode or movie by local ID, including monitoring, file presence, queue and health warnings. |
| `stack_diagnose_download` | `service`, `queue_id`, `client`, `instance`? | read | Match one queue entry by download ID against qBittorrent, SABnzbd or NZBGet. Select the corresponding client explicitly. |
| `stack_library_audit` | `server`, `limit`?, `offset`?, `instance`? | read | Compare Radarr movies with files against visible Plex or Jellyfin movies by TMDB ID. Unmatched titles need verification. |
| `stack_recent_activity` | `limit`? | read | Merge the latest default Sonarr, Radarr and Cleanuparr events by UTC time. Check source status for partial results. |
| `stack_storage` | none | read | Show free bytes per root and library usage per default manager. Roots may share a disk. |

#### Sonarr (TV)

| Tool | Parameters | Kind | What it does |
|---|---|---|---|
| `sonarr_health` | none | read | Sonarr's own health-check warnings/errors (indexers, download clients, disk space, etc.). Empty list means Sonarr reports itself healthy. |
| `sonarr_series` | `query`?, `offset`?, `limit`? | read | List tracked TV series (brief: id, title, monitored, have/total counts). Optional `query` filters by case-insensitive substring of the title. |
| `sonarr_series_detail` | `series_id` | read | Full detail for one series, plus a per-season have/total breakdown. |
| `sonarr_missing_episodes` | `series_id` | read | Monitored, already-aired episodes for a series that have no file yet — i.e. the gaps. Returns season/episode/title/airDate. |
| `sonarr_search_episodes` | `episode_ids` | write | Trigger an indexer search for specific episodes by episodeId (get IDs from sonarr_missing_episodes). WRITE ACTION: queues downloads if releases match. |
| `sonarr_search_season` | `series_id`, `season_number` | write | Trigger a full-season search (prefers season packs) for one season. WRITE ACTION: may grab a season pack and queue downloads. |
| `sonarr_queue` | `only_stuck`?, `detailed`? | read | Show the current queue. Use `only_stuck` for warnings, failures, blocked imports and unavailable clients. Set `detailed=True` for media IDs and import messages, which can include local paths. |
| `sonarr_blocklist_clear` | `series_id` | write | Clear ALL blocklist entries for one series so previously-failed releases can be re-grabbed.  Scoped to the given series only. |
| `sonarr_lookup` | `term` | read | Search for a series to add (TVDB lookup by name). Read-only; does not add. |
| `sonarr_episode_files` | `series_id`, `season`? | read | Per-episode file inventory for a series . Optionally one `season`. |
| `sonarr_delete_episode_files` | `episode_file_ids`, `confirm`? | guarded write | Delete specific episode FILES by episodeFileId (from sonarr_episode_files). |
| `sonarr_monitor_episodes` | `episode_ids`, `monitored` | write | (Un)monitor specific episodes by episode id (`epId` from sonarr_episode_files). |
| `sonarr_quality_profiles` | none | read | List Sonarr quality profiles  as [{id, name}]. Use the id when adding or editing a series. |
| `sonarr_root_folders` | none | read | List Sonarr root folders  as [{id, path, freeSpace}]. Use a path when adding a series. |
| `sonarr_tags` | none | read | List Sonarr tags  as [{id, label}]. |
| `sonarr_add_tag` | `label` | write | Create a new Sonarr tag.  Returns the created {id, label}. |
| `sonarr_edit_series` | `series_id`, `monitored`?, `quality_profile_id`?, `series_type`?, `new_path`?, `confirm`? | guarded write | Edit series-level settings (monitored on/off, quality profile, series type, or move/rename the series folder). |
| `sonarr_add_series` | `tvdb_id`, `quality_profile_id`, `root_folder_path`, `monitored`?, `season_folder`?, `search_for_missing`?, `confirm`? | guarded write | Add a new series to Sonarr by TVDB id. |
| `sonarr_delete_series` | `series_id`, `delete_files`?, `confirm`? | guarded write | Remove a series from Sonarr, optionally deleting its files. |
| `sonarr_monitor_season` | `series_id`, `season_number`, `monitored` | write | (Un)monitor a whole SEASON of a series. |
| `sonarr_interactive_search` | `episode_id`, `limit`? (1–1000) | read | Interactive/manual release search for one episode . |
| `sonarr_explain_rejections` | `episode_id` | read | Run a live search and count the top 20 rejection reasons across all releases. Includes total releases, temporary rejections and omitted reason count. No grab. |
| `sonarr_grab_release` | `guid`, `indexer_id`, `confirm`?, `title`? | guarded write | Grab (send to the download client) a SPECIFIC release from sonarr_interactive_search. |
| `sonarr_queue_remove` | `queue_ids`, `remove_from_client`?, `blocklist`?, `confirm`? | guarded write | Remove items from the Sonarr download queue by queue id. |
| `sonarr_history` | `series_id`?, `limit`? (1–1000) | read | Recent Sonarr history (grabs, imports, deletions). |
| `sonarr_release_profiles` | none | read | List Sonarr release profiles . Release profiles hold must-contain (`required`) and must-not-contain (`ignored`) term lists. |
| `sonarr_add_release_profile` | `must_not_contain`?, `must_contain`?, `name`?, `tag_ids`?, `confirm`? | guarded write | Create a Sonarr release profile (must-contain / must-not-contain terms). |

#### Radarr (movies)

| Tool | Parameters | Kind | What it does |
|---|---|---|---|
| `radarr_health` | none | read | Radarr health-check warnings/errors. Empty list means healthy. |
| `radarr_movies` | `query`?, `missing_only`?, `offset`?, `limit`? | read | List tracked movies (brief). `query` filters by title substring; `missing_only=True` returns only monitored movies without a file. |
| `radarr_search_movies` | `movie_ids` | write | Trigger an indexer search for specific movies by id. |
| `radarr_queue` | `only_stuck`?, `detailed`? | read | Show the current queue. Use `only_stuck` for warnings, failures, blocked imports and unavailable clients. Set `detailed=True` for media IDs and import messages, which can include local paths. |
| `radarr_delete_moviefile` | `movie_id`, `confirm`?, `trigger_import`?, `expected_file_id`? | guarded write | Delete a movie's current file so a blocked/pending replacement can import. Pass the preview’s `fileId` as `expected_file_id` to prevent deleting a replacement. |
| `radarr_interactive_search` | `movie_id`, `quality`?, `limit`? (1–1000) | read | Interactive/manual release search for a movie . |
| `radarr_explain_rejections` | `movie_id` | read | Run a live search and count the top 20 rejection reasons across all releases. Includes total releases, temporary rejections and omitted reason count. No grab. |
| `radarr_grab_release` | `guid`, `indexer_id`, `confirm`?, `title`? | guarded write | Grab (send to the download client) a SPECIFIC release from radarr_interactive_search. |
| `radarr_quality_profiles` | none | read | List Radarr quality profiles  as [{id, name}]. |
| `radarr_analyze_quality_profile` | `profile_id` | read | Explain allowed qualities, upgrade settings, nonzero scores and unreachable minimums. |
| `radarr_root_folders` | none | read | List Radarr root folders  as [{id, path, freeSpace}]. |
| `radarr_tags` | none | read | List Radarr tags  as [{id, label}]. |
| `stack_upgrade_candidates` | `limit`?, `offset`?, `instance`? | read | Check a page of Radarr movies with files. Follow nextOffset even on an empty result. Flags unmonitored movies and disabled upgrades. |
| `radarr_add_tag` | `label` | write | Create a new Radarr tag.  Returns the created {id, label}. |
| `radarr_movie_detail` | `movie_id` | read | Full detail for one movie : title, year, monitored, hasFile, path, current quality and on-disk size. |
| `radarr_edit_movie` | `movie_id`, `monitored`?, `quality_profile_id`?, `confirm`? | guarded write | Edit movie-level settings (monitored on/off, quality profile). |
| `radarr_add_movie` | `tmdb_id`, `quality_profile_id`, `root_folder_path`, `monitored`?, `search_for_movie`?, `confirm`? | guarded write | Add a new movie to Radarr by TMDB id. |
| `radarr_delete_movie` | `movie_id`, `delete_files`?, `confirm`? | guarded write | Remove a movie from Radarr, optionally deleting its file. |
| `radarr_queue_remove` | `queue_ids`, `remove_from_client`?, `blocklist`?, `confirm`? | guarded write | Remove items from the Radarr download queue by queue id. |
| `radarr_history` | `movie_id`?, `limit`? (1–1000) | read | Recent Radarr history (grabs, imports, deletions). |
| `radarr_custom_formats` | `apply_dv_avoidance`?, `dv_score`?, `confirm`? | guarded write | List Radarr custom formats, or set up Dolby Vision avoidance. |

#### Prowlarr (indexers)

| Tool | Parameters | Kind | What it does |
|---|---|---|---|
| `prowlarr_health` | none | read | Prowlarr health-check warnings/errors. Empty list means healthy. |
| `prowlarr_indexers` | none | read | List configured indexers with their enabled state. |
| `prowlarr_test_indexers` | none | write | Test every configured indexer and report which pass vs fail. |
| `prowlarr_set_indexer` | `indexer_id`, `enable` | write | Enable or disable ONE indexer by id (ids from prowlarr_indexers). |
| `prowlarr_indexer_detail` | `indexer_id` | read | Full detail for one indexer : id, name, enable, protocol, priority, and a brief view of its configured fields (name -> value). |
| `prowlarr_search` | `query`, `limit`? (1–1000) | read | Search across all enabled indexers via Prowlarr . |
| `prowlarr_delete_indexer` | `indexer_id`, `confirm`? | guarded write | Delete an indexer from Prowlarr by id. |

#### Bazarr (subtitles)

| Tool | Parameters | Kind | What it does |
|---|---|---|---|
| `bazarr_status` | none | read | Bazarr system status (reachability + version). |
| `bazarr_wanted_series` | `limit`? | read | List episodes with wanted (missing) subtitles . |
| `bazarr_wanted_movies` | `limit`? | read | List movies with wanted (missing) subtitles . |
| `bazarr_movie_subtitle_search` | `radarr_id` | read | Search providers for available subtitles for a movie . |
| `bazarr_episode_subtitle_search` | `sonarr_episode_id` | read | Search providers for available subtitles for an episode . |
| `bazarr_download_movie_subtitle` | `radarr_id`, `language`, `hi`, `forced`, `provider`, `subtitle`, `original_format`, `confirm`? | guarded write | Download a SPECIFIC movie subtitle chosen from bazarr_movie_subtitle_search. |
| `bazarr_download_episode_subtitle` | `sonarr_episode_id`, `language`, `hi`, `forced`, `provider`, `subtitle`, `original_format`, `confirm`? | guarded write | Download a SPECIFIC episode subtitle chosen from bazarr_episode_subtitle_search. |
| `bazarr_sync_episode_subtitle` | `sonarr_episode_id`, `language`?, `hi`?, `forced`?, `reference`?, `max_offset_seconds`?, `confirm`? | guarded write | Re-sync an EXISTING episode subtitle to the audio via Bazarr's ffsubsync. |
| `bazarr_sync_movie_subtitle` | `radarr_id`, `language`?, `hi`?, `forced`?, `reference`?, `max_offset_seconds`?, `confirm`? | guarded write | Re-sync an EXISTING movie subtitle to the audio via Bazarr's ffsubsync. |

#### Jellyseerr (requests)

For [Seerr](https://docs.seerr.dev/migration-guide/), set both `SEERR_URL` and `SEERR_API_KEY`. This pair takes precedence over the Jellyseerr variables. Leave both blank to use the existing settings. The `jellyseerr_*` names and health key stay the same.


| Tool | Parameters | Kind | What it does |
|---|---|---|---|
| `jellyseerr_requests` | `filter`?, `take`? (1–1000), `requested_by`? | read | Recent media requests. Use `requested_by` for a Seerr user ID. `filter` is one of Jellyseerr's filters (all, pending, approved, available, processing, unavailable, failed). |
| `jellyseerr_create_request` | `media_type`, `tmdb_id`, `seasons`?, `is_4k`?, `confirm`? | guarded write | Request a movie or explicit TV seasons as the API user. May start downloads. |
| `jellyseerr_retry_request` | `request_id`, `confirm`? | guarded write | Retry a failed request on Seerr. Other states return HTTP 409. |
| `jellyseerr_request_detail` | `request_id` | read | Full detail for one media request . |
| `jellyseerr_update_request` | `request_id`, `action`, `confirm`? | guarded write | Approve or decline a media request. |
| `jellyseerr_media_search` | `query`, `limit`? (1–1000) | read | Search Jellyseerr for media . |
| `jellyseerr_issues` | `limit`? (1–1000) | read | List reported issues in Jellyseerr . |
| `jellyseerr_delete_request` | `request_id`, `confirm`? | guarded write | Delete a media request from Jellyseerr. |

#### Jellyfin (media server)

| Tool | Parameters | Kind | What it does |
|---|---|---|---|
| `jellyfin_encoding_config` | none | read | Jellyfin transcoding/encoding configuration . |
| `jellyfin_sessions` | none | read | Active Jellyfin playback sessions . |
| `jellyfin_pgs_scan` | `item_type`?, `only_missing_text`?, `limit`? | read | Inventory library items that carry image-based PGS subtitles . |
| `jellyfin_missing_images` | `item_type`?, `image_type`?, `limit`? | read | Find library items missing artwork — the usual cause of a blank tile . |
| `jellyfin_refresh_item` | `item_id`?, `series_name`?, `replace_images`?, `replace_metadata`?, `action`?, `season`?, `image_url`?, `provider`?, `limit`?, `confirm`? | guarded write | Refresh a Jellyfin item's metadata/images, OR inspect & set per-SEASON posters. |
| `jellyfin_refresh_missing` | `item_type`?, `image_type`?, `replace_images`?, `max_items`?, `confirm`? | guarded write | Find every item missing the requested artwork and refresh them in bulk. |

#### qBittorrent

Set `QBITTORRENT_URL`, `QBITTORRENT_USERNAME` and `QBITTORRENT_PASSWORD` for the Web UI. Use a trusted connection with Web UI authentication enabled and a matching Web UI port. The server logs in for each call and attempts to log out afterward.

| Tool | Arguments | Access | Description |
|---|---|---|---|
| `qbittorrent_queue` | `state`?, `limit`?, `offset`? | read | Inspect progress, stalled downloads or errors. Match the hash to the manager download ID. |
#### SABnzbd
Set `SABNZBD_URL` to the web root and `SABNZBD_API_KEY` to the full API key. The tool only requests queue or history data.
| `sabnzbd_jobs` | `view`?, `limit`?, `offset`? | read | Inspect the queue or history. Match nzo_id to the manager download ID. |
#### Lidarr
Set `LIDARR_URL` and `LIDARR_API_KEY` to enable read-only music library browsing and a stack_health reachability check.
| `lidarr_artists` | `query`?, `limit`?, `offset`? | read | Filter tracked artists by name. |
| `lidarr_albums` | `artist_id`, `limit`?, `offset`? | read | Show albums and track counts. |
#### Tautulli 2.18+
Set `TAUTULLI_URL` and `TAUTULLI_API_KEY` to enable this read tool.
| `tautulli_activity` | none | read | Show stream counts, bandwidth and transcode totals without viewer identities. |
#### NZBGet
Set `NZBGET_URL`, `NZBGET_USERNAME` and `NZBGET_PASSWORD` to enable this read tool.
| `nzbget_queue` | `limit`?, `offset`? | read | Inspect download groups, sizes and remaining work. |
#### Cleanuparr
Set `CLEANUPARR_URL` and `CLEANUPARR_API_KEY` to enable this read tool.
| `cleanuparr_events` | `page`?, `limit`? | read | Review recent cleanup events, strike counts, reasons and dry runs. |
#### Plex Media Server
Set `PLEX_URL` and `PLEX_TOKEN` to enable this read tool.
| `plex_sessions` | `limit`? | read | Summarize current playback, transcodes and buffering without viewer or network identifiers. |
#### Emby
Set `EMBY_URL` and `EMBY_API_KEY` to enable this read tool.
| `emby_sessions` | `limit`? | read | Summarize active playback and transcoding. Use the server root without the /emby suffix. |
#### Recyclarr
Set `RECYCLARR_CONFIG` to one trusted local YAML file up to 1 MiB. For Docker, mount only that file read-only. Instance names are visible. Includes, YAML merge keys and secrets are never resolved. Mount with `- ./recyclarr.yml:/config/recyclarr.yml:ro` under volumes and allow the container user to read it.
| `recyclarr_config` | none | read | Count directly configured profiles, format entries and includes. This cannot confirm sync status. |

### Guarded-write flow

```text
> radarr_delete_movie(movie_id=42, delete_files=true)
{ "action": "preview", "title": "Some Film (2001)", "path": "/movies/Some Film (2001)",
  "hasFile": true, "deleteFiles": true,
  "note": "Nothing deleted. Re-call with confirm=True to remove this movie." }

> radarr_delete_movie(movie_id=42, delete_files=true, confirm=true)
{ "action": "deleted", ... }
```

Good MCP clients show you the preview and ask before making the second call.

## Example prompts

- "Is everything in the stack healthy?"
- "What episodes of *Show Name* are missing? Search for them."
- "Anything stuck in the Sonarr or Radarr queue? Why?"
- "Find a 1080p WEB-DL release for *Movie* under 8 GB and grab it."
- "Which Prowlarr indexers are failing, and why?"
- "Approve all pending Jellyseerr requests from this week."
- "Is anyone transcoding on Jellyfin right now? Why isn't it direct playing?"
- "Season 3 of *Show* has the wrong poster. Show me the options."
- "Set up Radarr to avoid Dolby Vision releases."

## Security model

Set `MCP_READ_ONLY=true` and restart for a server that only registers reviewed read tools. Direct calls to writes also fail. Mixed tools such as `radarr_custom_formats` and live Prowlarr indexer tests are omitted entirely. Reads can still expose private library data and run live indexer searches. Keep authentication enabled.

Tool output masking covers common credential fields and configured literal keys, including every `*_API_KEY`, `*_PASSWORD` and `*_TOKEN` setting. Values shorter than eight characters are masked only on exact matches to avoid corrupting ordinary text. Use long random keys. This is not a guarantee against arbitrary secrets in free text or logs.

Optional HTTP roles use separate bearer tokens and MCP sessions at the same endpoint. Keep `MCP_AUTH_TOKEN` as the administrator. Set `MCP_VIEWER_TOKEN` for reviewed reads (including live searches and private library details) or `MCP_OPERATOR_TOKEN` for those reads plus adding movies and series and triggering automatic searches. Operators can initiate downloads. Neither role can delete media, change settings or approve requests. Use distinct, long random tokens and start a new session when changing roles. Viewer and operator access exclude Jellyfin, Plex and Emby sessions and live release searches, including the rejection summaries.

- **Authentication.** Each role has its own HTTP bearer token. Use a long
  random value (48+ bytes) and rotate it if it leaks. The admin token grants all tools.
  Role tokens require the admin token even in local development.
- **Fail closed.** With `MCP_AUTH_TOKEN` empty the server exits at startup, and
  the middleware rejects every request even if launched another way.
  `MCP_ALLOW_UNAUTHENTICATED=true` is the explicit escape hatch for local
  development.
- **Secrets stay server-side.** API keys live only in `.env`. They are never
  returned by a tool. Credentials stored in the services themselves (indexer
  passkeys, cookies, passwords) are not returned by `prowlarr_indexer_detail`,
  which shows values only for non-free-text fields.
- **Blast radius.** Destructive and state-changing tools are guarded by
  `confirm`. The admin token still grants the ability to delete media files (with
  `delete_files=true`), so treat it like an admin credential.
- **Transport.** The server speaks plain HTTP. Put TLS in front of it (a tunnel
  or reverse proxy) for anything beyond your LAN.
- **Least privilege.** Each *arr API key is all-or-nothing in those apps. If
  that's too much, don't configure the service.

Found a vulnerability? Please open a
[GitHub security advisory](https://github.com/dogeared/arr-mcp/security/advisories/new)
rather than a public issue.

## Troubleshooting

Unhandled service HTTP errors use MCP tool errors with JSON fields `category`, `status` and `retryable`. Only transient GET failures are marked retryable. Check state before repeating a write after a timeout. Tools that already return their own error dictionaries keep those responses.

Set `MCP_LOG_CALLS=true` to log one JSON message per call with its registered tool name, elapsed milliseconds and whether it returned or raised an exception. Returned results can include previews or application errors. These messages omit arguments and results. HTTP access logs are separate.


| Symptom | Likely cause |
|---|---|
| Container exits with `MCP_AUTH_TOKEN is empty` | Set the token in `.env` (see Quick start). |
| Client gets `401 Unauthorized` | Token mismatch, or the header isn't `Authorization: Bearer <token>`. |
| `stack_health` shows a service `DOWN` | The container can't reach that URL, or the key is wrong. Test with `docker exec arr-mcp python -c "import httpx;print(httpx.get('<URL>').status_code)"`. |
| `stack_health` shows `not_configured` | Its URL or API key is empty in `.env`; restart after editing. |
| Jellyfin calls 404 | `JELLYFIN_URL` must be the server root (no `/web`), e.g. `http://jellyfin:8096`. |
| Service on the Docker host unreachable | Use `http://host.docker.internal:<port>` as its URL. |
| Changes to `.env` ignored | Run `docker compose up -d` again; env is read at startup. |

## Development

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
pytest                       # whole suite, no network needed
pytest --cov                 # with coverage (tests/ excluded)
```

Tests use [respx](https://lundberg.github.io/respx/) to fake every HTTP call,
so they never touch a real server. CI runs them on Python 3.11, 3.12 and 3.13,
checks the changelog has an entry for the current version, and builds the
Docker image.

### Optional live contract tests

Point `ARR_TEST_SONARR_URL` and `ARR_TEST_SONARR_API_KEY` at a disposable Sonarr instance. Use `ARR_TEST_RADARR_URL` and `ARR_TEST_RADARR_API_KEY` for Radarr. Run `pytest tests/test_live_contracts.py`. Only configured test services receive requests. These tests use GET only and can read the full library. Avoid production data because assertion failures may include response details.

### Project layout

```
server.py          MCP app: imports tool modules, wraps the app in bearer auth
mcp_instance.py    the shared FastMCP instance tools register on
config.py          builds one client per service from env vars (missing = disabled)
arr_client.py      thin async REST client shared by every service
version.py         reads the version from pyproject.toml
tools/common.py    shared helpers + stack_health
tools/<service>.py one module per service
tests/             pytest suite (respx-mocked HTTP)
```

### Adding a tool

1. Add an `async def` decorated with `@mcp.tool()` to the right `tools/*.py`
   module. Its docstring becomes the tool description the model reads, so say
   what it does, what it returns and whether it writes.
2. If it changes or deletes anything non-trivial, give it `confirm: bool = False`
   and return a preview unless `confirm` is true. `tests/test_registry.py`
   enforces this for tool names containing delete/remove/grab/edit/add/download/
   sync/refresh.
3. Add tests under `tests/` and a line under `## [Unreleased]` in
   `CHANGELOG.md`.

## Versioning and releases

The project follows [Semantic Versioning](https://semver.org). The version lives
in one place, `[project].version` in `pyproject.toml`; the server reports it in
its startup log and in `stack_health` (`arr_mcp_version`). See
[CHANGELOG.md](CHANGELOG.md) for what counts as major, minor and patch.

To cut a release:

1. Bump `version` in `pyproject.toml` and move the `[Unreleased]` notes in
   `CHANGELOG.md` under a new `## [x.y.z] - YYYY-MM-DD` heading. Merge that.
2. Tag the merge commit and push the tag:
   ```bash
   git tag -a vX.Y.Z -m "vX.Y.Z" && git push origin vX.Y.Z
   ```
3. The **Release** workflow checks the tag matches `pyproject.toml`, runs the
   tests and publishes a GitHub Release using that version's changelog section.
4. After the release, the same workflow builds the Docker image for
   `linux/amd64` and `linux/arm64`. It pushes the image to
   `ghcr.io/dogeared/arr-mcp` with the tags `X.Y.Z`, `X.Y`, `X` and `latest`.

## License

[MIT](LICENSE)
