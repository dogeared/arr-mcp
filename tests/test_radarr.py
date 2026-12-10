import pytest

from tools import radarr
from conftest import methods

BASE = "http://radarr.test/api/v3"


async def test_movies_missing_only(mock_http):
    mock_http.get(f"{BASE}/movie").respond(json=[
        {"id": 1, "title": "Have", "monitored": True, "hasFile": True},
        {"id": 2, "title": "Want", "monitored": True, "hasFile": False},
        {"id": 3, "title": "Ignored", "monitored": False, "hasFile": False},
    ])
    out = await radarr.radarr_movies(missing_only=True)
    ids = [m["id"] for m in (out["movies"] if isinstance(out, dict) else out)]
    assert ids == [2]


@pytest.fixture
def movie_9(mock_http):
    mock_http.get(f"{BASE}/movie/9").respond(json={
        "id": 9, "title": "Film", "year": 2001, "path": "/movies/Film", "hasFile": True,
    })
    return mock_http


async def test_delete_movie_preview(movie_9):
    out = await radarr.radarr_delete_movie(9)
    assert out["action"] == "preview" and out["title"] == "Film (2001)"
    assert methods(movie_9) == ["GET"]


async def test_delete_movie_confirm(movie_9):
    route = movie_9.delete(f"{BASE}/movie/9").respond(status_code=200)
    out = await radarr.radarr_delete_movie(9, delete_files=True, confirm=True)
    assert out["action"] == "deleted"
    assert route.calls.last.request.url.params["deleteFiles"] == "true"


async def test_grab_release_preview_sends_nothing(mock_http):
    out = await radarr.radarr_grab_release("g", 1)
    assert out["action"] == "preview" and mock_http.calls.call_count == 0


async def test_queue_remove_preview(mock_http):
    mock_http.get(f"{BASE}/queue").respond(json={"records": [{"id": 5, "movie": {"title": "Film"}}]})
    out = await radarr.radarr_queue_remove([5, 6])
    assert out["matched"] == 1 and out["items"][0]["movie"] == "Film"
    assert methods(mock_http) == ["GET"]
