"""Prowlarr: health, test-all, enable/disable, detail, search."""
import json
import random
import re

import pytest

import server
from tools import prowlarr

BASE = "http://prowlarr.test/api/v1"


async def test_health(mock_http):
    mock_http.get(f"{BASE}/health").respond(json=[{"source": "IndexerStatusCheck"}])
    assert await prowlarr.prowlarr_health() == [{"source": "IndexerStatusCheck"}]


async def test_test_indexers_reports_failures(mock_http):
    mock_http.get(f"{BASE}/indexer").respond(json=[{"id": 1, "name": "Good"}, {"id": 2, "name": "Dead"}])
    route = mock_http.post(f"{BASE}/indexer/testall").respond(json=[
        {"id": 1, "isValid": True, "validationFailures": []},
        {"id": 2, "isValid": False, "validationFailures": [{"errorMessage": " Cloudflare "}, {"propertyName": ""}]},
        {"id": 3, "isValid": False},
    ])
    out = await prowlarr.prowlarr_test_indexers()
    assert out["tested"] == 3 and out["failing"] == 2
    assert out["results"][1] == {"id": 2, "name": "Dead", "ok": False, "errors": ["Cloudflare"]}
    assert out["results"][2]["name"] == 3
    assert route.calls.last.request.content == b""


async def test_set_indexer_flips_enable(mock_http):
    mock_http.get(f"{BASE}/indexer/2").respond(json={"id": 2, "name": "Dead", "enable": True, "fields": []})
    route = mock_http.put(f"{BASE}/indexer/2").respond(json={"id": 2, "name": "Dead", "enable": False})
    out = await prowlarr.prowlarr_set_indexer(2, False)
    assert out == {"id": 2, "name": "Dead", "enable": False, "action": "disabled"}
    assert json.loads(route.calls.last.request.content)["enable"] is False


async def test_set_indexer_empty_put_response(mock_http):
    mock_http.get(f"{BASE}/indexer/2").respond(json={"id": 2, "name": "X", "enable": False})
    mock_http.put(f"{BASE}/indexer/2").respond(content=b"")
    out = await prowlarr.prowlarr_set_indexer(2, True)
    assert out["action"] == "enabled" and out["enable"] is True


async def test_indexer_detail_flattens_fields(mock_http):
    mock_http.get(f"{BASE}/indexer/4").respond(json={
        "id": 4, "name": "I", "enable": True, "protocol": "torrent", "priority": 25,
        "fields": [{"name": "baseUrl", "type": "textbox", "value": "https://x", "privacy": "normal"},
                   {"type": "textbox", "value": "orphan"}],
    })
    out = await prowlarr.prowlarr_indexer_detail(4)
    assert out["fields"] == {"baseUrl": "https://x"} and out["priority"] == 25


# Field shapes from a live Prowlarr indexer schema. Cardigann definitions tag
# their secrets `privacy: normal`, so the type allow-list must do the work.
R = "<redacted>"


@pytest.mark.parametrize("field,shown", [
    ({"name": "passkey", "type": "textbox", "privacy": "normal", "value": "PROBE-PASSKEY-123"}, R),
    ({"name": "password", "type": "password", "privacy": "normal", "value": "hunter2"}, R),
    ({"name": "cookie", "type": "textbox", "privacy": "normal", "value": "uid=1; pass=abc"}, R),
    ({"name": "apikey", "type": "textbox", "privacy": "normal", "value": "k-123"}, R),
    ({"name": "pin", "type": "textbox", "privacy": "normal", "value": "4321"}, R),
    ({"name": "userId", "type": "number", "privacy": "apiKey", "value": 98765}, R),
    ({"name": "baseSettings.queryLimit", "type": "number", "privacy": "normal", "value": 100}, 100),
    ({"name": "sort", "type": "select", "privacy": "normal", "value": 2}, 2),
    ({"name": "freeleech", "type": "checkbox", "privacy": "normal", "value": True}, True),
    ({"name": "notype", "privacy": "normal", "value": "x"}, R),
    ({"name": "secret", "type": "hidden", "privacy": "normal", "value": "x"}, R),
    ({"name": "info_passkey", "type": "info", "privacy": "normal", "value": "Find it in your profile"}, R),
    ({"name": "passkey", "type": "textbox", "privacy": "normal", "value": ""}, ""),
    ({"name": "passkey", "type": "textbox", "privacy": "normal", "value": None}, None),
    ({"name": "baseUrl", "type": "textbox", "privacy": "normal", "value": "https://tracker.example/"},
     "https://tracker.example"),
    ({"name": "baseUrl", "type": "textbox", "privacy": "normal", "value": "https://t.example/?apikey=x"},
     "https://t.example"),
    ({"name": "baseUrl", "type": "textbox", "privacy": "normal", "value": "https://user:pass@t.example/"}, R),
    ({"name": "baseUrl", "type": "textbox", "privacy": "apiKey", "value": "https://t.example/"}, R),
    ({"name": "baseUrl", "type": "textbox", "privacy": "normal", "value": "http://[::1/"}, R),
    ({"name": "baseUrl", "type": "textbox", "privacy": "normal", "value": ["https://t.example/"]}, R),
    # A baseUrl shows only its http(s) origin; the path can carry a feed key.
    ({"name": "baseUrl", "type": "textbox", "privacy": "normal", "value": "https://t.example:8443/path"},
     "https://t.example:8443"),
    ({"name": "baseUrl", "type": "textbox", "privacy": "normal", "value": "HTTPS://T.example/x"},
     "https://T.example"),
    ({"name": "baseUrl", "type": "textbox", "privacy": "normal", "value": "ftp://t.example/"}, R),
    ({"name": "baseUrl", "type": "textbox", "privacy": "normal", "value": "alice:PK-0a1b2c@tracker.example/"}, R),
    ({"name": "baseUrl", "type": "textbox", "privacy": "normal", "value": "https://:@t.example/"}, R),
    ({"name": "baseUrl", "type": "textbox", "privacy": "normal", "value": "https://t.example:notaport/"}, R),
    ({"name": "baseUrl", "type": "textbox", "privacy": "normal", "value": "PK-0a1b2c"}, R),
    ({"name": "baseUrl", "type": "textbox", "privacy": "normal", "value": "https://[fe80::1%25eth0]/"}, R),
    ({"name": "seeds", "type": "textbox", "privacy": "normal", "value": 0}, R),
    ({"name": "flag", "type": "textbox", "privacy": "normal", "value": False}, R),
    # The declared type alone can't be trusted: the value's Python type must match it.
    ({"name": "passkey", "type": "select", "privacy": "normal", "value": "PK-0a1b2c"}, R),
    ({"name": "uid", "type": "number", "privacy": "normal", "value": "123abc"}, R),
    ({"name": "uid", "type": "number", "privacy": "normal", "value": True}, R),
    ({"name": "freeleech", "type": "checkbox", "privacy": "normal", "value": "true"}, R),
    ({"name": "freeleech", "type": "checkbox", "privacy": "normal", "value": 1}, R),
    ({"name": "categories", "type": "select", "privacy": "normal", "value": [1, "x"]}, R),
    ({"name": "baseUrl", "type": "select", "privacy": "normal", "value": "https://t.example/#frag"},
     "https://t.example"),
    ({"name": "categories", "type": "select", "privacy": "normal", "value": [1, 2]}, [1, 2]),
    ({"name": "seedRatio", "type": "number", "privacy": "normal", "value": 2.5}, 2.5),
])
async def test_indexer_detail_shows_only_allow_listed_fields(mock_http, field, shown):
    mock_http.get(f"{BASE}/indexer/5").respond(json={"id": 5, "fields": [field]})
    out = await prowlarr.prowlarr_indexer_detail(5)
    assert out["fields"] == {field["name"]: shown}


@pytest.mark.parametrize("privacy", ["password", "apiKey", "userName", "", None])
@pytest.mark.parametrize("ftype,value", [("number", 7), ("checkbox", True), ("select", 1)])
async def test_indexer_detail_redacts_allow_listed_types_unless_privacy_normal(
        mock_http, privacy, ftype, value):
    field = {"name": "f", "type": ftype, "value": value}
    if privacy is not None:
        field["privacy"] = privacy
    mock_http.get(f"{BASE}/indexer/5").respond(json={"id": 5, "fields": [field]})
    out = await prowlarr.prowlarr_indexer_detail(5)
    assert out["fields"] == {"f": R}


@pytest.mark.parametrize("field,shown", [
    # Set-but-falsy values are real settings, not "unset".
    ({"name": "seedTime", "type": "number", "privacy": "normal", "value": 0}, 0),
    ({"name": "freeleech", "type": "checkbox", "privacy": "normal", "value": False}, False),
    # Prowlarr serialises enums camelCase; matching must not depend on case.
    ({"name": "sort", "type": "Select", "privacy": "Normal", "value": 3}, 3),
    # The common real shape: 634 of 660 schema definitions make baseUrl a select.
    ({"name": "baseUrl", "type": "select", "privacy": "normal", "value": "https://tracker.example/"},
     "https://tracker.example"),
    ({"name": "baseUrl", "type": "textbox", "privacy": "normal", "value": "https://трекер.example/"},
     "https://трекер.example"),
    ({"name": "baseUrl", "type": "textbox", "privacy": "normal", "value": "https://t.example/#passkey"},
     "https://t.example"),
    ({"name": "passkey", "type": "textbox", "privacy": "normal", "value": "   "}, R),
    ({"name": "baseurl", "type": "textbox", "privacy": "normal", "value": "https://t.example/"}, R),
])
async def test_indexer_detail_edge_values(mock_http, field, shown):
    mock_http.get(f"{BASE}/indexer/5").respond(json={"id": 5, "fields": [field]})
    out = await prowlarr.prowlarr_indexer_detail(5)
    assert out["fields"] == {field["name"]: shown}


# Most definitions make baseUrl a select, so the URL check must not depend on type.
@pytest.mark.parametrize("value,shown", [
    ("https://user:pass@t.example/", "<redacted>"),
    ("https://t.example/?apikey=SECRET", "https://t.example"),
])
async def test_indexer_detail_select_base_url_never_returns_credentials(mock_http, value, shown):
    field = {"name": "baseUrl", "type": "select", "privacy": "normal", "value": value}
    mock_http.get(f"{BASE}/indexer/5").respond(json={"id": 5, "fields": [field]})
    out = await prowlarr.prowlarr_indexer_detail(5)
    assert out["fields"]["baseUrl"] == shown


async def test_indexer_detail_full_record_leaks_no_secret(mock_http):
    """A whole indexer as Prowlarr returns it: no secret substring may appear
    anywhere in the tool output, and the safe settings must still come through."""
    secrets = ["PK-0a1b2c", "uid=1; pass=abc", "hunter2", "alice", "API-9z8y"]
    mock_http.get(f"{BASE}/indexer/9").respond(json={
        "id": 9, "name": "Tracker", "enable": True, "protocol": "torrent", "priority": 10,
        "fields": [
            {"name": "baseUrl", "type": "select", "privacy": "normal", "value": "https://tracker.example/"},
            {"name": "passkey", "type": "textbox", "privacy": "normal", "value": secrets[0]},
            {"name": "cookie", "type": "textbox", "privacy": "normal", "value": secrets[1]},
            {"name": "password", "type": "password", "privacy": "password", "value": secrets[2]},
            {"name": "username", "type": "textbox", "privacy": "userName", "value": secrets[3]},
            {"name": "apiKey", "type": "textbox", "privacy": "apiKey", "value": secrets[4]},
            {"name": "info_passkey", "type": "info", "privacy": "normal", "value": None},
            {"name": "freeleech", "type": "checkbox", "privacy": "normal", "value": True},
            {"name": "baseSettings.queryLimit", "type": "number", "privacy": "normal", "value": 100},
        ],
    })
    out = await prowlarr.prowlarr_indexer_detail(9)
    dumped = json.dumps(out)
    assert not [s for s in secrets if s in dumped]
    assert out == {
        "id": 9, "name": "Tracker", "enable": True, "protocol": "torrent", "priority": 10,
        "fields": {"baseUrl": "https://tracker.example", "passkey": R, "cookie": R, "password": R,
                   "username": R, "apiKey": R, "info_passkey": None, "freeleech": True,
                   "baseSettings.queryLimit": 100},
    }


@pytest.mark.parametrize("field", [
    {"name": "s", "type": "select", "privacy": "normal", "value": {"id": "PK-0a1b2c"}},
    {"name": "s", "type": "select", "privacy": "normal", "value": [["PK-0a1b2c"]]},
    {"name": "n", "type": "number", "privacy": "normal", "value": ["PK-0a1b2c"]},
    {"name": "c", "type": "checkbox", "privacy": "normal", "value": {"on": "PK-0a1b2c"}},
    {"name": "baseUrl", "type": "textbox", "value": "https://t.example/"},
    {"name": "baseUrl", "type": "textbox", "privacy": "normal", "value": {"url": "https://t.example/"}},
])
async def test_indexer_detail_redacts_container_and_untagged_values(mock_http, field):
    mock_http.get(f"{BASE}/indexer/5").respond(json={"id": 5, "fields": [field]})
    out = await prowlarr.prowlarr_indexer_detail(5)
    assert out["fields"] == {field["name"]: R}


# Prowlarr's "Torrent RSS Feed" indexer stores the whole feed URL in a
# `textbox`/`normal` baseUrl, and private-tracker feeds carry the RSS key in the
# path (e.g. a TorrentLeech-style https://rss.<host>/<rsskey>). Whatever the fix
# shows of a baseUrl, the key itself must never reach the tool output.
@pytest.mark.parametrize("ftype,value", [
    ("textbox", "https://rss.tracker.example/PK-0a1b2c3d4e5f"),
    ("textbox", "https://tracker.example/rss/download/PK-0a1b2c3d4e5f/feed.xml"),
    ("textbox", "https://tracker.example/rss;passkey=PK-0a1b2c3d4e5f"),
    ("textbox", "alice:PK-0a1b2c3d4e5f@tracker.example/"),
    ("textbox", "PK-0a1b2c3d4e5f"),
    ("select", "https://tracker.example/PK-0a1b2c3d4e5f/"),
])
async def test_indexer_detail_base_url_never_returns_path_secret(mock_http, ftype, value):
    mock_http.get(f"{BASE}/indexer/7").respond(json={
        "id": 7, "name": "Torrent RSS Feed", "fields": [
            {"name": "baseUrl", "type": ftype, "privacy": "normal", "value": value},
            {"name": "cookie", "type": "textbox", "privacy": "normal", "value": "uid=1; pass=abc"},
        ],
    })
    out = await prowlarr.prowlarr_indexer_detail(7)
    dumped = json.dumps(out)
    assert "PK-0a1b2c3d4e5f" not in dumped and "uid=1" not in dumped


async def test_search_brief_and_limited(mock_http):
    route = mock_http.get(f"{BASE}/search").respond(json=[
        {"title": "a", "indexer": "I", "size": 1024 ** 3, "seeders": 5, "protocol": "torrent", "guid": "g1"},
        {"title": "b"},
    ])
    out = await prowlarr.prowlarr_search("thing", limit=1)
    assert out == {"count": 1, "results": [{"title": "a", "indexer": "I", "sizeGB": 1.0, "seeders": 5,
                                            "protocol": "torrent", "guid": "g1"}]}
    assert route.calls.last.request.url.params["query"] == "thing"


# urlsplit ends the netloc only at "/", "?" or "#", so any other character
# glued onto the host stays in the "origin". Whatever follows the host, the
# secret after it must not reach the tool output.
_SEP_SECRET = "PK0a1b2c3d4e5f"


# (Tab and newline are stripped by urlsplit, so they splice the secret into
# what then looks like a plain hostname.)
@pytest.mark.parametrize("sep", [";passkey=", "\\", "%40", "\t", "\n", "\x00", "\u2044"])
async def test_indexer_detail_base_url_never_returns_secret_glued_to_host(mock_http, sep):
    value = f"https://tracker.example{sep}{_SEP_SECRET}/"
    mock_http.get(f"{BASE}/indexer/7").respond(json={"id": 7, "fields": [
        {"name": "baseUrl", "type": "textbox", "privacy": "normal", "value": value},
    ]})
    out = await prowlarr.prowlarr_indexer_detail(7)
    assert _SEP_SECRET.lower() not in json.dumps(out).lower()


async def test_indexer_detail_base_url_never_returns_secret_in_ipvfuture_host(mock_http):
    mock_http.get(f"{BASE}/indexer/7").respond(json={"id": 7, "fields": [
        {"name": "baseUrl", "type": "select", "privacy": "normal", "value": f"https://[v1.{_SEP_SECRET}]/"},
    ]})
    out = await prowlarr.prowlarr_indexer_detail(7)
    assert _SEP_SECRET.lower() not in json.dumps(out).lower()


# Sweep the printable ASCII characters that can't appear in a hostname ("_" and
# "%" left out: some validators allow them). Placed between the host and a
# secret, none may let the secret through.
@pytest.mark.parametrize("ch", sorted(
    {chr(c) for c in range(0x20, 0x7f)}
    - set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-_%")
))
async def test_indexer_detail_base_url_origin_sweep(mock_http, ch):
    value = f"https://tracker.example{ch}{_SEP_SECRET}"
    mock_http.get(f"{BASE}/indexer/7").respond(json={"id": 7, "fields": [
        {"name": "baseUrl", "type": "textbox", "privacy": "normal", "value": value},
    ]})
    out = await prowlarr.prowlarr_indexer_detail(7)
    assert _SEP_SECRET.lower() not in json.dumps(out).lower()


# Regression pins for the safe shapes the origin rule must keep showing.
@pytest.mark.parametrize("value,shown", [
    ("https://tracker.example", "https://tracker.example"),
    ("http://192.168.1.10:9696/", "http://192.168.1.10:9696"),
    ("https://[2001:db8::1]:8443/x", "https://[2001:db8::1]:8443"),
    ("https://tracker.example:443?k=PK", "https://tracker.example:443"),
])
async def test_indexer_detail_base_url_keeps_plain_origins(mock_http, value, shown):
    mock_http.get(f"{BASE}/indexer/7").respond(json={"id": 7, "fields": [
        {"name": "baseUrl", "type": "textbox", "privacy": "normal", "value": value},
    ]})
    out = await prowlarr.prowlarr_indexer_detail(7)
    assert out["fields"] == {"baseUrl": shown}


async def test_indexer_detail_base_url_out_of_range_port_redacted(mock_http):
    mock_http.get(f"{BASE}/indexer/7").respond(json={"id": 7, "fields": [
        {"name": "baseUrl", "type": "textbox", "privacy": "normal", "value": "https://t.example:99999/"},
    ]})
    out = await prowlarr.prowlarr_indexer_detail(7)
    assert out["fields"] == {"baseUrl": R}


# The origin rule's real guarantee is its output alphabet: scheme, then a host
# of letters, digits, ".", "-", "_" (or a bracketed IPv6 literal), then an
# optional numeric port. Sweep every BMP code point outside that alphabet as the
# joint between host and secret; none may carry the secret through.
async def test_indexer_detail_base_url_unicode_joint_sweep():
    leaked = []
    for cp in range(0x10000):
        c = chr(cp)
        if 0xD800 <= cp <= 0xDFFF or c.isalnum() or c in ".-_":
            continue
        field = {"name": "baseUrl", "type": "textbox", "privacy": "normal",
                 "value": f"https://tracker.example{c}{_SEP_SECRET}/"}
        out = prowlarr._shown_value(field)
        if _SEP_SECRET.lower() in json.dumps(out, ensure_ascii=False).lower():
            leaked.append(f"U+{cp:04X}")
    assert leaked == []


_ORIGIN = re.compile(r"^https?://(\[[0-9A-Fa-f:.]+\]|[\w.\-]+)(:\d+)?$")


async def test_indexer_detail_base_url_output_stays_in_origin_alphabet():
    rng = random.Random(1234)
    alphabet = [chr(c) for c in range(0x20, 0x7F)] + list("éтａ١⁄ ​́。")
    off = []
    for _ in range(20000):
        value = ("https://" + "".join(rng.choice(alphabet) for _ in range(rng.randint(1, 16)))
                 + rng.choice(["", "/x", ":80", ":80/x?k=v"]))
        out = prowlarr._shown_value({"name": "baseUrl", "type": "select", "privacy": "normal", "value": value})
        if out != R and not _ORIGIN.match(out):
            off.append((value, out))
    assert off == []


async def test_indexer_detail_redacts_through_mcp_call_tool(mock_http):
    """The wiring: the redaction must hold in what the MCP layer serialises."""
    mock_http.get(f"{BASE}/indexer/3").respond(json={"id": 3, "name": "T", "fields": [
        {"name": "baseUrl", "type": "select", "privacy": "normal", "value": f"https://t.example/{_SEP_SECRET}"},
        {"name": "passkey", "type": "textbox", "privacy": "normal", "value": _SEP_SECRET},
        {"name": "freeleech", "type": "checkbox", "privacy": "normal", "value": True},
    ]})
    result = await server.mcp.call_tool("prowlarr_indexer_detail", {"indexer_id": 3})
    dumped = json.dumps(result, default=lambda o: o.model_dump() if hasattr(o, "model_dump") else str(o))
    assert _SEP_SECRET not in dumped
    assert "https://t.example" in dumped and "freeleech" in dumped
