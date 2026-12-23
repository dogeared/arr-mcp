_READ_TOOLS = {
    "bazarr_episode_subtitle_search",
    "bazarr_movie_subtitle_search",
    "bazarr_status",
    "bazarr_wanted_movies",
    "bazarr_wanted_series",
    "cleanuparr_events",
    "stack_recent_activity",
    "jellyfin_encoding_config",
    "jellyfin_missing_images",
    "jellyfin_pgs_scan",
    "jellyseerr_issues",
    "jellyseerr_media_search",
    "jellyseerr_request_detail",
    "jellyseerr_requests",
    "lidarr_albums",
    "lidarr_artists",
    "nzbget_queue",
    "prowlarr_health",
    "prowlarr_indexer_detail",
    "prowlarr_indexers",
    "qbittorrent_queue",
    "radarr_analyze_quality_profile",
    "radarr_health",
    "radarr_history",
    "radarr_movie_detail",
    "radarr_movies",
    "radarr_quality_profiles",
    "radarr_queue",
    "radarr_root_folders",
    "radarr_tags",
    "stack_upgrade_candidates",
    "recyclarr_config",
    "sabnzbd_jobs",
    "sonarr_episode_files",
    "sonarr_health",
    "sonarr_history",
    "sonarr_lookup",
    "sonarr_missing_episodes",
    "sonarr_quality_profiles",
    "sonarr_queue",
    "sonarr_release_profiles",
    "sonarr_root_folders",
    "sonarr_series",
    "sonarr_series_detail",
    "sonarr_tags",
    "stack_storage",
    "stack_diagnose_import",
    "stack_library_audit",
    "stack_diagnose_missing",
    "stack_diagnose_download",
    "stack_health",
    "stack_config_check",
    "stack_trace_request",
    "tautulli_activity",
}

# Reads deliberately withheld from viewers and operators: live release searches
# (they query every indexer) and playback sessions. Every other read-only tool
# must be in _READ_TOOLS; tests/test_roles.py enforces this.
_ADMIN_ONLY_READS = {
    "emby_sessions",
    "jellyfin_sessions",
    "plex_sessions",
    "prowlarr_search",
    "radarr_explain_rejections",
    "radarr_interactive_search",
    "sonarr_explain_rejections",
    "sonarr_interactive_search",
}

# Operators can initiate downloads, but cannot delete, edit profiles or approve requests.
_OPERATOR = _READ_TOOLS | {
    "sonarr_add_series", "radarr_add_movie", "sonarr_search_season",
    "sonarr_search_episodes", "radarr_search_movies",
}


def role_tools(role):
    if role == "viewer":
        return _READ_TOOLS
    if role == "operator":
        return _OPERATOR
    raise ValueError("Unknown role")
