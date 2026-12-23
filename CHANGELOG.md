# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html):

- **MAJOR**: a tool is removed or renamed, a tool's parameters or result shape
  change incompatibly, or a configuration variable changes meaning.
- **MINOR**: new tools, new optional parameters, new services.
- **PATCH**: bug fixes and documentation.

## [Unreleased]

## [6.11.0] - 2026-12-22

### Added
- Use instance on stack_diagnose_missing and stack_diagnose_import to look up IDs on a named Sonarr or Radarr server.
- stack_storage shows known TV and movie library sizes and free bytes for each root folder.
- stack_upgrade_candidates lists movies below Radarr quality or custom format targets and flags disabled upgrades and monitoring.
- stack_config_check reports incomplete core service settings, reachability and potential default manager root mismatches without exposing paths.
- stack_recent_activity combines recent Sonarr, Radarr and Cleanuparr events and marks unavailable sources and dry runs.
- stack_library_audit lists movies with files but no matching TMDB ID on a selected Plex or Jellyfin server and counts missing metadata separately.
- stack_diagnose_download checks qBittorrent, SABnzbd or NZBGet for a matching job and suggests a next check without changing downloads.

### Fixed
- Queue reads and removals stop when pages are missing, repeated or inconsistent.
- Missing episode advice flags a monitored episode in an unmonitored season without assuming the override blocks downloads.
- Search, history and Seerr list tools accept `limit` or `take` values from 1 to 1000.

## [6.10.0] - 2026-12-14

### Fixed
- Read-only mode and the viewer/operator tokens now include the read tools added since 6.4.3, such as the download-client, Lidarr and diagnosis tools. Tests now fail if a new read tool is missing from either list.

## [6.9.0] - 2026-12-14

### Added
- stack_diagnose_missing brings together monitoring, queue, file and health evidence from the manager and Prowlarr.

## [6.8.1] - 2026-12-14

### Added
- stack_diagnose_import shows import messages, matching download history and a suggested next check without modifying the queue.

## [6.8.0] - 2026-12-14

### Added
- Optional viewer and operator bearer tokens get separate tool catalogs and sessions.

## [6.7.3] - 2026-12-14

### Added
- Set MCP_LOG_CALLS=true for tool names, timings and completion status without arguments or results.

## [6.7.2] - 2026-12-14

### Changed
- Unhandled HTTP failures now include a category, status and retry hint without request URLs. Writes never suggest an automatic retry.

## [6.7.1] - 2026-12-14

### Security
- MCP results mask configured service keys, the bearer token and common credential fields, including nested responses.

## [6.7.0] - 2026-12-14

### Added
- recyclarr_config counts direct profile and custom format entries in an operator-selected YAML file.

## [6.6.9] - 2026-12-14

### Added
- emby_sessions summarizes active playback without exposing file paths or viewer identities.

## [6.6.8] - 2026-12-14

### Added
- plex_sessions shows playback state without exposing viewer, network or device identifiers.

## [6.6.7] - 2026-12-14

### Added
- cleanuparr_events surfaces strikes, deletion reasons and dry runs without exposing event logs.

## [6.6.6] - 2026-12-14

### Added
- nzbget_queue shows download status and remaining size without exposing paths or job parameters.

## [6.6.5] - 2026-12-14

### Added
- tautulli_activity reports streams, transcodes and bandwidth without returning individual viewer sessions.

## [6.6.4] - 2026-12-14

### Added
- Configure named Sonarr and Radarr instances. When enabled, select an instance explicitly for all writes.

## [6.6.3] - 2026-12-14

### Added
- Use lidarr_artists and lidarr_albums to browse music and check track counts.

## [6.6.2] - 2026-12-14

### Added
- sabnzbd_jobs shows queue progress and recent job outcomes.

## [6.6.1] - 2026-12-14

### Added
- qbittorrent_queue lists download state, progress and hashes without exposing tracker URLs.

## [6.6.0] - 2026-12-14

### Added
- stack_trace_request matches Seerr movies and shows to the configured library, download queue and Jellyfin by external ID.

## [6.5.6] - 2026-12-14

### Added
- radarr_analyze_quality_profile shows enabled qualities, upgrade rules and scoring problems without modifying profiles.

## [6.5.5] - 2026-12-14

### Added
- Contributors can run optional read-only Sonarr and Radarr API checks with separate test credentials.

## [6.5.4] - 2026-12-14

### Added
- Use sonarr_explain_rejections and radarr_explain_rejections to count rejection reasons without grabbing anything.

## [6.5.3] - 2026-12-14

### Added
- Request movies or specific TV seasons, retry failed Seerr requests and filter requests by user ID.

## [6.5.2] - 2026-12-14

### Added
- Set SEERR_URL and SEERR_API_KEY together to use Seerr with existing Jellyseerr tools.

## [6.5.1] - 2026-12-14

### Added
- Queue tools can include import messages and download identifiers with detailed=True. Stuck filtering now finds blocked imports and unavailable clients.

## [6.5.0] - 2026-12-14

### Added
- Added regression coverage for authenticated HTTP initialization, discovery, tool calls and validation.

## [6.4.5] - 2026-12-14

### Added
- Start with --stdio for local clients. HTTP remains the default and still requires a bearer token unless explicitly disabled.

## [6.4.4] - 2026-12-14

### Added
- Optionally hide unconfigured services, select services by name or exclude individual MCP tools at startup.

## [6.4.3] - 2026-12-14

### Added
- Set MCP_READ_ONLY=true to omit all write-capable tools, including previews, from discovery and execution.

## [6.4.2] - 2026-12-14

### Added
- Use offset and limit on sonarr_series and radarr_movies to keep large libraries out of the conversation.

## [6.4.1] - 2026-12-14

### Added
- MCP clients can distinguish read tools from tools that may change your stack. These hints do not enforce permissions.

## [6.4.0] - 2026-12-13

### Changed
- Repeated API calls reuse service connections. Pools close when the MCP server shuts down.

## [6.3.6] - 2026-12-13

### Changed
- stack_health checks services in parallel with a five-second deadline each. Set detailed=True for timing and failure reasons.

## [6.3.5] - 2026-12-13

### Fixed
- Movie and episode sync now explains missing subtitle paths before submitting a request Bazarr would reject.

## [6.3.4] - 2026-12-13

### Fixed
- Clearing a series blocklist now includes entries after the first page and stops on inconsistent results.

## [6.3.3] - 2026-12-13

### Added
- Pass expected_file_id from the Radarr preview to stop deletion if the movie file changed.

## [6.3.2] - 2026-12-13

### Fixed
- Jellyfin rejects unknown artwork filters so a typo cannot expand a refresh to other items.

## [6.3.1] - 2026-12-13

### Fixed
- Sonarr skips the whole deletion if any episode file cannot be verified, and reports which IDs need attention.

## [6.3.0] - 2026-12-13

### Fixed
- MCP clients can connect through configured NAS or proxy hostnames using
  MCP_ALLOWED_HOSTS and MCP_ALLOWED_ORIGINS.

## [6.2.6] - 2026-12-13

### Fixed
- Sonarr and Radarr now report missing queue IDs and skip the entire removal
  if any requested item cannot be verified.

## [6.2.5] - 2026-12-13

### Fixed
- Sonarr and Radarr now include later queue pages in listings and removal
  previews, and Radarr checks them for pending replacements.

## [6.2.4] - 2026-12-13

### Fixed
- A typo in a Jellyfin poster action no longer starts a metadata refresh.

## [6.2.3] - 2026-12-13

### Fixed
- Jellyfin rejects negative refresh limits before scanning or refreshing the
  library.

## [6.2.2] - 2026-12-13

### Fixed
- Radarr skips quality profiles that already have the requested Dolby Vision
  score.

## [6.2.1] - 2026-12-13

### Fixed
- Jellyseerr media search now accepts both a list and a results object.

## [6.2.0] - 2026-12-12

### Added
- Each release tag also publishes a multi-arch container image
  (`linux/amd64`, `linux/arm64`) to `ghcr.io/dogeared/arr-mcp`, tagged
  `X.Y.Z`, `X.Y`, `X` and `latest`.

### Fixed
- Docs: the README now says how to send the bearer token from a Claude.ai
  custom connector, either as "API key" authentication or as an
  `authorization` header with the value `Bearer <token>`, and that rotating the
  token means removing and re-adding the connector.

### Security
- `prowlarr_indexer_detail` returned every indexer field value as-is,
  including private-tracker passkeys, cookies, API keys and passwords.
  Prowlarr's per-field `privacy` tag can't be trusted to catch these, because
  most Cardigann definitions mark those fields `normal`. Values now appear only
  for fields tagged `normal` that are number, checkbox or select fields holding
  a number, true/false or option id, and a `baseUrl` (of any field type) shows
  only its `scheme://host[:port]` origin, and only for an http or https URL
  with no credentials. Everything else reads `"<redacted>"`; empty values show
  as empty.

## [6.1.0] - 2026-12-10

### Added
- Test coverage badge in the README. CI computes coverage (excluding `tests/`)
  on every push to `main` and publishes it as a shields.io endpoint JSON on the
  `badges` branch.
- Test suite expanded from 69 to 156 tests; coverage of the server code
  (excluding `tests/`) goes from 49% to 98%.

### Fixed
- Queue, history and Bazarr "wanted" tools crashed when the API returned a bare
  list instead of a paged `{"records"/"data": [...]}` envelope. They now accept
  both.

## [6.0.0] - 2026-12-10

First release with a version recorded in the code, a changelog and automated
releases. Earlier versions were git tags only (summarized below). Major bump
because empty `MCP_AUTH_TOKEN` now stops the server (see Changed).

### Added
- 73 MCP tools across Sonarr, Radarr, Prowlarr, Bazarr, Jellyseerr and Jellyfin,
  plus `stack_health` for a one-call reachability check.
- Guarded writes: every tool that deletes, grabs, edits, adds, downloads or
  refreshes defaults to `confirm=False` and returns a preview of what it would do.
- Jellyfin tools: encoding config, playback/transcode sessions, PGS subtitle
  scan, missing-artwork finder, item/season-poster refresh (single and bulk).
- Radarr Dolby Vision avoidance setup via `radarr_custom_formats`.
- Sonarr series folder move/rename via `sonarr_edit_series(new_path=...)`.
- `stack_health` and the startup log report the server version.
- Test suite (pytest + respx, no network), GitHub Actions CI and a tag-driven
  release workflow.
- MIT license.

### Changed
- **Breaking:** the server refuses to start when `MCP_AUTH_TOKEN` is empty, and
  rejects every request if started some other way. Set
  `MCP_ALLOW_UNAUTHENTICATED=true` to opt out for local development only.
- Bearer tokens are compared in constant time; 401 responses include
  `WWW-Authenticate: Bearer`.
- Example configuration and docs no longer contain host-specific addresses.

### Fixed
- `stack_health` no longer reports Jellyfin and Jellyseerr as DOWN when they are
  up (each service now pings its own status endpoint).

## [5.0.0] - 2026-11-15

### Added
- Jellyfin tools and more Bazarr updates.

## [4.0.2] - 2026-09-08

### Changed
- Bazarr tool updates.

## [4.0.1] - 2026-09-08

### Changed
- Bazarr tool updates.

## [4.0.0] - 2026-09-07

### Added
- Full *arr stack control: tools split into one module per service, with
  guarded (preview-first) write and delete tools.

## [3.0.0] - 2026-09-07

### Added
- Expanded Sonarr/Radarr/Prowlarr/Jellyseerr/Bazarr tool set.

[Unreleased]: https://github.com/dogeared/arr-mcp/compare/v6.11.0...HEAD
[6.11.0]: https://github.com/dogeared/arr-mcp/compare/v6.10.0...v6.11.0
[6.10.0]: https://github.com/dogeared/arr-mcp/compare/v6.9.0...v6.10.0
[6.9.0]: https://github.com/dogeared/arr-mcp/compare/v6.8.1...v6.9.0
[6.8.1]: https://github.com/dogeared/arr-mcp/compare/v6.8.0...v6.8.1
[6.8.0]: https://github.com/dogeared/arr-mcp/compare/v6.7.3...v6.8.0
[6.7.3]: https://github.com/dogeared/arr-mcp/compare/v6.7.2...v6.7.3
[6.7.2]: https://github.com/dogeared/arr-mcp/compare/v6.7.1...v6.7.2
[6.7.1]: https://github.com/dogeared/arr-mcp/compare/v6.7.0...v6.7.1
[6.7.0]: https://github.com/dogeared/arr-mcp/compare/v6.6.9...v6.7.0
[6.6.9]: https://github.com/dogeared/arr-mcp/compare/v6.6.8...v6.6.9
[6.6.8]: https://github.com/dogeared/arr-mcp/compare/v6.6.7...v6.6.8
[6.6.7]: https://github.com/dogeared/arr-mcp/compare/v6.6.6...v6.6.7
[6.6.6]: https://github.com/dogeared/arr-mcp/compare/v6.6.5...v6.6.6
[6.6.5]: https://github.com/dogeared/arr-mcp/compare/v6.6.4...v6.6.5
[6.6.4]: https://github.com/dogeared/arr-mcp/compare/v6.6.3...v6.6.4
[6.6.3]: https://github.com/dogeared/arr-mcp/compare/v6.6.2...v6.6.3
[6.6.2]: https://github.com/dogeared/arr-mcp/compare/v6.6.1...v6.6.2
[6.6.1]: https://github.com/dogeared/arr-mcp/compare/v6.6.0...v6.6.1
[6.6.0]: https://github.com/dogeared/arr-mcp/compare/v6.5.6...v6.6.0
[6.5.6]: https://github.com/dogeared/arr-mcp/compare/v6.5.5...v6.5.6
[6.5.5]: https://github.com/dogeared/arr-mcp/compare/v6.5.4...v6.5.5
[6.5.4]: https://github.com/dogeared/arr-mcp/compare/v6.5.3...v6.5.4
[6.5.3]: https://github.com/dogeared/arr-mcp/compare/v6.5.2...v6.5.3
[6.5.2]: https://github.com/dogeared/arr-mcp/compare/v6.5.1...v6.5.2
[6.5.1]: https://github.com/dogeared/arr-mcp/compare/v6.5.0...v6.5.1
[6.5.0]: https://github.com/dogeared/arr-mcp/compare/v6.4.5...v6.5.0
[6.4.5]: https://github.com/dogeared/arr-mcp/compare/v6.4.4...v6.4.5
[6.4.4]: https://github.com/dogeared/arr-mcp/compare/v6.4.3...v6.4.4
[6.4.3]: https://github.com/dogeared/arr-mcp/compare/v6.4.2...v6.4.3
[6.4.2]: https://github.com/dogeared/arr-mcp/compare/v6.4.1...v6.4.2
[6.4.1]: https://github.com/dogeared/arr-mcp/compare/v6.4.0...v6.4.1
[6.4.0]: https://github.com/dogeared/arr-mcp/compare/v6.3.6...v6.4.0
[6.3.6]: https://github.com/dogeared/arr-mcp/compare/v6.3.5...v6.3.6
[6.3.5]: https://github.com/dogeared/arr-mcp/compare/v6.3.4...v6.3.5
[6.3.4]: https://github.com/dogeared/arr-mcp/compare/v6.3.3...v6.3.4
[6.3.3]: https://github.com/dogeared/arr-mcp/compare/v6.3.2...v6.3.3
[6.3.2]: https://github.com/dogeared/arr-mcp/compare/v6.3.1...v6.3.2
[6.3.1]: https://github.com/dogeared/arr-mcp/compare/v6.3.0...v6.3.1
[6.3.0]: https://github.com/dogeared/arr-mcp/compare/v6.2.6...v6.3.0
[6.2.6]: https://github.com/dogeared/arr-mcp/compare/v6.2.5...v6.2.6
[6.2.5]: https://github.com/dogeared/arr-mcp/compare/v6.2.4...v6.2.5
[6.2.4]: https://github.com/dogeared/arr-mcp/compare/v6.2.3...v6.2.4
[6.2.3]: https://github.com/dogeared/arr-mcp/compare/v6.2.2...v6.2.3
[6.2.2]: https://github.com/dogeared/arr-mcp/compare/v6.2.1...v6.2.2
[6.2.1]: https://github.com/dogeared/arr-mcp/compare/v6.2.0...v6.2.1
[6.2.0]: https://github.com/dogeared/arr-mcp/compare/v6.1.0...v6.2.0
[6.1.0]: https://github.com/dogeared/arr-mcp/compare/v6.0.0...v6.1.0
[6.0.0]: https://github.com/dogeared/arr-mcp/compare/v5.0.0...v6.0.0
[5.0.0]: https://github.com/dogeared/arr-mcp/compare/v4.0.2...v5.0.0
[4.0.2]: https://github.com/dogeared/arr-mcp/compare/v4.0.1...v4.0.2
[4.0.1]: https://github.com/dogeared/arr-mcp/compare/v4.0.0...v4.0.1
[4.0.0]: https://github.com/dogeared/arr-mcp/compare/v3.0.0...v4.0.0
[3.0.0]: https://github.com/dogeared/arr-mcp/releases/tag/v3.0.0
