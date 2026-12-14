_READ_TOOLS = {
    "bazarr_episode_subtitle_search",
    "bazarr_movie_subtitle_search",
    "bazarr_status",
    "bazarr_wanted_movies",
    "bazarr_wanted_series",
    "jellyfin_encoding_config",
    "jellyfin_missing_images",
    "jellyfin_pgs_scan",
    "jellyseerr_issues",
    "jellyseerr_media_search",
    "jellyseerr_request_detail",
    "jellyseerr_requests",
    "prowlarr_health",
    "prowlarr_indexer_detail",
    "prowlarr_indexers",
    "radarr_health",
    "radarr_history",
    "radarr_movie_detail",
    "radarr_movies",
    "radarr_quality_profiles",
    "radarr_queue",
    "radarr_root_folders",
    "radarr_tags",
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
    "stack_health",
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
