# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html):

- **MAJOR**: a tool is removed or renamed, a tool's parameters or result shape
  change incompatibly, or a configuration variable changes meaning.
- **MINOR**: new tools, new optional parameters, new services.
- **PATCH**: bug fixes and documentation.

## [Unreleased]

## [1.0.0] - 2026-12-10

First versioned release. Everything before this was unversioned development.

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

[Unreleased]: https://github.com/dogeared/arr-mcp/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/dogeared/arr-mcp/releases/tag/v1.0.0
