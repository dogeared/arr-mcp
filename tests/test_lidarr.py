import pytest

from tools.lidarr import lidarr_albums, lidarr_artists

BASE = "http://lidarr.test/api/v1"


async def test_artists_and_albums(mock_http):
    mock_http.get(BASE + "/artist").respond(json=[
        {"artistName": "Zoo", "id": 1}, {"artistName": "Foo", "id": 2, "path": "private"},
    ])
    artists = await lidarr_artists("O", 1)
    assert artists[0]["id"] == 2 and "private" not in str(artists)
    route = mock_http.get(BASE + "/album").respond(json=[
        {"artistId": 1, "id": 12}, {"artistId": 2, "id": 13, "statistics": {"trackCount": 7}},
    ])
    albums = await lidarr_albums(2)
    assert route.calls.last.request.url.params["artistId"] == "2"
    assert len(albums) == 1 and albums[0]["tracks"] == 7


async def test_invalid_inputs(mock_http):
    with pytest.raises(ValueError):
        await lidarr_artists(offset=-1)
    with pytest.raises(ValueError):
        await lidarr_albums(0)
    assert not mock_http.calls
