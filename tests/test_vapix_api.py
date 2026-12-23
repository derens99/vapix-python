from __future__ import annotations

import math

import pytest
import requests
from requests.auth import HTTPBasicAuth, HTTPDigestAuth

from vapix_python import VapixAPI, VapixAuthenticationError, VapixError, VapixRequestError
from vapix_python.exceptions import VapixPermissionError, VapixResponseError


def test_base_url_defaults_to_http():
    with VapixAPI(" cam.local/ ", "root", "secret") as api:
        assert api.base_url == "http://cam.local/axis-cgi"
        assert isinstance(api.session.auth, HTTPDigestAuth)


def test_secure_port_and_basic_auth():
    with VapixAPI(
        "cam.local", "root", "secret", port=8443, secure=True, auth_method="basic"
    ) as api:
        assert api.base_url == "https://cam.local:8443/axis-cgi"
        assert isinstance(api.session.auth, HTTPBasicAuth)


@pytest.mark.parametrize(
    ("host", "expected"),
    [
        ("2001:db8::1", "http://[2001:db8::1]/axis-cgi"),
        ("cam.local:8080", "http://cam.local:8080/axis-cgi"),
    ],
)
def test_host_normalization(host, expected):
    with VapixAPI(host, "root", "secret") as api:
        assert api.base_url == expected


def test_explicit_port_rejected_when_host_contains_port():
    with pytest.raises(ValueError, match="already includes"):
        VapixAPI("cam.local:8080", "root", "secret", port=8081)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"host": "  "},
        {"port": True},
        {"port": 0},
        {"port": 65536},
        {"timeout": True},
        {"timeout": 0},
        {"timeout": math.nan},
        {"timeout": math.inf},
        {"timeout": (1.0,)},
        {"timeout": (1.0, 0)},
        {"camera": True},
        {"camera": 0},
        {"auth_method": "ntlm"},
    ],
)
def test_invalid_init_does_not_create_session(monkeypatch, kwargs):
    calls = 0

    def session():
        nonlocal calls
        calls += 1
        return requests.Session()

    monkeypatch.setattr("vapix_python.vapix_api.requests.Session", session)
    arguments = {"host": "cam.local", **kwargs}
    with pytest.raises(ValueError, match=r"host|port|timeout|camera|auth_method"):
        VapixAPI(arguments.pop("host"), "root", "secret", **arguments)
    assert calls == 0


def test_timeout_tuple_is_forwarded(api, fake_session):
    api.timeout = (1.5, 3.0)
    fake_session.queue("ok")
    api._request_text("some/endpoint.cgi")
    assert fake_session.last["timeout"] == (1.5, 3.0)


def test_request_text_sends_get_params(api, fake_session):
    fake_session.queue("ok")
    assert api._request_text("/some/endpoint.cgi", params={"query": "position"}) == "ok"
    assert fake_session.last == {
        "method": "GET",
        "url": "http://192.168.0.90/axis-cgi/some/endpoint.cgi",
        "timeout": 5.0,
        "params": {"query": "position"},
        "data": None,
    }


def test_request_bytes_returns_raw_body(api, fake_session):
    fake_session.queue_bytes(b"\xff\xd8jpeg")
    assert api._request_bytes("jpg/image.cgi") == b"\xff\xd8jpeg"


def test_transport_does_not_inject_extra_params(api, fake_session):
    fake_session.queue("ok")
    api._request_text("geolocation/get.cgi")
    assert fake_session.last["params"] is None


def test_post_request_sends_form_data(api, fake_session):
    fake_session.queue("ok")
    api._request_text("geolocation/set.cgi", method="post", params={"lat": 1})
    assert fake_session.last["method"] == "POST"
    assert fake_session.last["data"] == {"lat": 1}
    assert fake_session.last["params"] is None


def test_unsupported_method_raises(api):
    with pytest.raises(ValueError, match="Unsupported HTTP method"):
        api._request("com/ptz.cgi", method="DELETE")


@pytest.mark.parametrize(
    ("status", "error_type"),
    [(401, VapixAuthenticationError), (403, VapixPermissionError), (500, VapixRequestError)],
)
def test_http_errors_have_status_and_url(api, fake_session, status, error_type):
    fake_session.queue(status_code=status)
    with pytest.raises(error_type) as raised:
        api._request_text("com/ptz.cgi")
    assert raised.value.status_code == status
    assert raised.value.url == "http://192.168.0.90/axis-cgi/com/ptz.cgi"


def test_permission_error_is_distinct_from_authentication_error():
    assert not issubclass(VapixPermissionError, VapixAuthenticationError)


def test_network_error_has_url(api, fake_session):
    def boom(*_args, **_kwargs):
        raise requests.ConnectionError("no route to host")

    fake_session.request = boom
    with pytest.raises(VapixRequestError) as raised:
        api._request_text("com/ptz.cgi")
    assert raised.value.status_code is None
    assert raised.value.url == "http://192.168.0.90/axis-cgi/com/ptz.cgi"


def test_request_errors_catchable_as_requests_exception():
    assert issubclass(VapixRequestError, requests.RequestException)
    assert issubclass(VapixAuthenticationError, requests.RequestException)
    assert issubclass(VapixPermissionError, requests.RequestException)
    assert issubclass(VapixRequestError, VapixError)


def test_get_parameters_parses_rfc_key_values(api, fake_session):
    fake_session.queue("root.Brand.Brand=AXIS\nroot.Brand.ProdNbr=P5655-E\n")
    params = api.get_parameters(group="Brand")
    assert params == {"root.Brand.Brand": "AXIS", "root.Brand.ProdNbr": "P5655-E"}
    assert fake_session.last["params"] == {
        "action": "list",
        "responseformat": "rfc",
        "group": "Brand",
    }


def test_get_parameters_forwards_empty_group(api, fake_session):
    fake_session.queue("")
    api.get_parameters(group="")
    assert fake_session.last["params"]["group"] == ""


def test_get_parameters_raises_for_http_200_error(api, fake_session):
    fake_session.queue("# Error: invalid group")
    with pytest.raises(VapixResponseError, match="invalid group"):
        api.get_parameters()


@pytest.mark.parametrize(
    ("name", "body"),
    [
        ("root.Brand.Brand", "root.Brand.Brand=AXIS"),
        ("Brand.Brand", "root.Brand.Brand=AXIS"),
    ],
)
def test_get_parameter_accepts_exact_or_rooted_name(api, fake_session, name, body):
    fake_session.queue(body)
    assert api.get_parameter(name) == "AXIS"
    assert fake_session.last["params"]["group"] == name


def test_get_parameter_validates_and_reports_missing(api, fake_session):
    with pytest.raises(ValueError, match="name"):
        api.get_parameter(" ")
    fake_session.queue("root.Other=value")
    with pytest.raises(VapixResponseError, match="not present"):
        api.get_parameter("Brand.Brand")


def test_update_parameters_posts_values_and_converts_bools(api, fake_session):
    fake_session.queue("OK")
    api.update_parameters({"root.Enabled": True, "root.Count": 2, "root.Off": False})
    assert fake_session.last["method"] == "POST"
    assert fake_session.last["data"] == {
        "action": "update",
        "responseformat": "rfc",
        "root.Enabled": "yes",
        "root.Count": 2,
        "root.Off": "no",
    }


def test_update_parameters_validates_mapping_and_response(api, fake_session):
    with pytest.raises(ValueError, match="non-empty mapping"):
        api.update_parameters({})
    with pytest.raises(ValueError, match="non-empty strings"):
        api.update_parameters({"": "bad"})
    fake_session.queue("# Error: update rejected")
    with pytest.raises(VapixResponseError, match="update rejected") as raised:
        api.update_parameters({"root.Enabled": "yes"})
    assert raised.value.body == "# Error: update rejected"


def test_get_snapshot_returns_bytes_and_sends_options(api, fake_session):
    fake_session.queue_bytes(b"jpeg")
    assert api.get_snapshot(camera=2, resolution="1920x1080", compression=25) == b"jpeg"
    assert fake_session.last["params"] == {
        "camera": 2,
        "resolution": "1920x1080",
        "compression": 25,
    }


def test_get_snapshot_uses_configured_camera(api, fake_session):
    fake_session.queue_bytes(b"jpeg")
    api.get_snapshot()
    assert fake_session.last["params"] == {"camera": 1}


@pytest.mark.parametrize(
    "kwargs",
    [
        {"camera": 0},
        {"camera": True},
        {"compression": -1},
        {"compression": 101},
        {"compression": True},
    ],
)
def test_get_snapshot_validates_options(api, kwargs):
    with pytest.raises(ValueError, match=r"camera|compression"):
        api.get_snapshot(**kwargs)


def test_credentials_available_but_repr_hides_password():
    with VapixAPI("cam.local", "root", "secret") as api:
        assert api.user == "root"
        assert api.password == "secret"
        assert "secret" not in repr(api)


def test_request_logs_debug_without_leaking_password(api, fake_session, caplog):
    fake_session.queue("ok")
    with caplog.at_level("DEBUG", logger="vapix_python"):
        api._request_text("com/ptz.cgi")
    assert "GET http://192.168.0.90/axis-cgi/com/ptz.cgi -> HTTP 200" in caplog.text
    assert "secret" not in caplog.text


def test_context_manager_closes_session(api, fake_session):
    with api:
        pass
    assert fake_session.closed
