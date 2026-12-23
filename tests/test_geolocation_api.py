from __future__ import annotations

import pytest

from vapix_python import GeoPosition, VapixResponseError

NAMESPACED_GET_RESPONSE = """<?xml version="1.0" encoding="UTF-8"?>
<GeolocationResponse xmlns="http://www.axis.com/vapix/http_cgi/geolocation1"
                     SchemaVersion="1.0">
  <Success>
    <GetSuccess>
      <Location>
        <Lat>59.3293</Lat>
        <Lng>18.0686</Lng>
        <Heading>90.5</Heading>
        <StandardDevPosition>1.25</StandardDevPosition>
        <StandardDevHeading>2.5</StandardDevHeading>
        <Text>Stockholm roof</Text>
        <ValidPosition>true</ValidPosition>
        <ValidHeading>false</ValidHeading>
      </Location>
    </GetSuccess>
  </Success>
</GeolocationResponse>
"""

ERROR_RESPONSE = """<GeolocationResponse>
  <Error>
    <ErrorCode>10</ErrorCode>
    <ErrorDescription>Invalid latitude</ErrorDescription>
  </Error>
</GeolocationResponse>
"""

NESTED_ERROR_RESPONSE = """<GeolocationResponse>
  <Failure>
    <Error>
      <ErrorCode>20</ErrorCode>
      <ErrorDescription>Heading unavailable</ErrorDescription>
    </Error>
  </Failure>
</GeolocationResponse>
"""


def get_response(fields: str) -> str:
    return (
        f"<GeolocationResponse><Success><GetSuccess><Location>{fields}</Location>"
        "</GetSuccess></Success></GeolocationResponse>"
    )


def test_get_position_parses_official_namespaced_schema(api, fake_session):
    fake_session.queue(NAMESPACED_GET_RESPONSE)

    assert api.geolocation.get_position() == GeoPosition(
        lat=59.3293,
        lon=18.0686,
        heading=90.5,
        valid_position=True,
        valid_heading=False,
        text="Stockholm roof",
        std_dev_position=1.25,
        std_dev_heading=2.5,
    )
    assert fake_session.last["url"].endswith("geolocation/get.cgi")


def test_get_position_parses_official_sibling_metadata_layout(api, fake_session):
    fake_session.queue(
        """<?xml version="1.0" encoding="utf-8"?>
<PositionResponse SchemaVersion="1.0">
  <Success>
    <GetSuccess>
      <Location>
        <Lat>55.718455642</Lat>
        <Lng>013.220431302</Lng>
        <Heading>15.0</Heading>
      </Location>
      <StandardDevPosition>0.5</StandardDevPosition>
      <StandardDevHeading>1.2</StandardDevHeading>
      <Text>Lund lab</Text>
      <ValidPosition>true</ValidPosition>
      <ValidHeading>true</ValidHeading>
    </GetSuccess>
  </Success>
</PositionResponse>"""
    )

    assert api.geolocation.get_position() == GeoPosition(
        lat=55.718455642,
        lon=13.220431302,
        heading=15.0,
        valid_position=True,
        valid_heading=True,
        text="Lund lab",
        std_dev_position=0.5,
        std_dev_heading=1.2,
    )


def test_get_position_defaults_absent_optional_fields(api, fake_session):
    fake_session.queue(get_response("<Lat>1.5</Lat><Lng>-2.5</Lng>"))

    assert api.geolocation.get_position() == GeoPosition(
        lat=1.5,
        lon=-2.5,
        heading=None,
        valid_position=False,
        valid_heading=False,
    )


def test_get_position_supports_location_without_standard_wrapper(api, fake_session):
    fake_session.queue(
        "<GeolocationResponse><Location><Lat>1</Lat><Lng>2</Lng>"
        "<ValidPosition>true</ValidPosition><ValidHeading>true</ValidHeading>"
        "</Location></GeolocationResponse>"
    )

    position = api.geolocation.get_position()
    assert position.lat == 1
    assert position.lon == 2
    assert position.valid_position is True
    assert position.valid_heading is True


def test_get_position_raises_on_invalid_xml(api, fake_session):
    body = "not xml at all"
    fake_session.queue(body)

    with pytest.raises(VapixResponseError) as error:
        api.geolocation.get_position()
    assert error.value.body == body


@pytest.mark.parametrize(
    "fields",
    [
        "<Lng>2</Lng>",
        "<Lat>1</Lat>",
        "<Lat></Lat><Lng>2</Lng>",
        "<Lat>1</Lat><Lng></Lng>",
    ],
)
def test_get_position_raises_on_missing_coordinates(api, fake_session, fields):
    fake_session.queue(get_response(fields))

    with pytest.raises(VapixResponseError):
        api.geolocation.get_position()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("Lat", "north"),
        ("Lng", "east"),
        ("Heading", "clockwise"),
        ("StandardDevPosition", "precise"),
        ("StandardDevHeading", "precise"),
    ],
)
def test_get_position_raises_on_non_numeric_fields(api, fake_session, field, value):
    values = {"Lat": "1", "Lng": "2"}
    values[field] = value
    fields = "".join(f"<{name}>{field_value}</{name}>" for name, field_value in values.items())
    fake_session.queue(get_response(fields))

    with pytest.raises(VapixResponseError, match=field):
        api.geolocation.get_position()


def test_get_position_rejects_non_boolean_validity(api, fake_session):
    fake_session.queue(
        get_response(
            "<Lat>1</Lat><Lng>2</Lng><ValidPosition>maybe</ValidPosition>"
            "<ValidHeading>false</ValidHeading>"
        )
    )

    with pytest.raises(VapixResponseError, match="Invalid ValidPosition boolean"):
        api.geolocation.get_position()


@pytest.mark.parametrize("body", [ERROR_RESPONSE, NESTED_ERROR_RESPONSE])
def test_get_position_preserves_error_code(api, fake_session, body):
    fake_session.queue(body)

    with pytest.raises(VapixResponseError) as error:
        api.geolocation.get_position()
    expected_code = "10" if body == ERROR_RESPONSE else "20"
    assert error.value.error_code == expected_code
    assert error.value.body == body


def test_set_position_sends_formatted_partial_update(api, fake_session):
    fake_session.queue("OK")

    result = api.geolocation.set_position(lat=1.5, lon=2.0)

    assert result is None
    assert fake_session.last["method"] == "POST"
    assert fake_session.last["url"].endswith("geolocation/set.cgi")
    assert fake_session.last["data"] == {"lat": "01.500000", "lng": "002.000000"}
    assert "heading" not in fake_session.last["data"]
    assert "text" not in fake_session.last["data"]


def test_set_position_formats_negative_longitude_and_includes_requested_fields(api, fake_session):
    fake_session.queue("")

    api.geolocation.set_position(lon=-71.0589, heading=45, text="roof")

    assert fake_session.last["data"] == {
        "lng": "-071.058900",
        "heading": 45,
        "text": "roof",
    }


@pytest.mark.parametrize(
    "kwargs",
    [
        {},
        {"lat": 91},
        {"lon": -181},
        {"heading": -1},
        {"heading": 361},
    ],
)
def test_set_position_validates_updates(api, fake_session, kwargs):
    with pytest.raises(ValueError, match=r"field|lat|lon|heading"):
        api.geolocation.set_position(**kwargs)
    assert fake_session.requests == []


def test_get_position_rejects_dtd_and_entity_declarations(api, fake_session):
    body = '<!DOCTYPE foo [<!ENTITY xxe "secret">]><GeolocationResponse/>'
    fake_session.queue(body)

    with pytest.raises(VapixResponseError, match="forbidden DTD") as error:
        api.geolocation.get_position()
    assert error.value.body == body


def test_set_position_preserves_xml_error_code(api, fake_session):
    fake_session.queue(ERROR_RESPONSE)

    with pytest.raises(VapixResponseError, match="Invalid latitude") as error:
        api.geolocation.set_position(lat=1)
    assert error.value.error_code == "10"
    assert error.value.body == ERROR_RESPONSE


def test_set_position_rejects_plain_text_error(api, fake_session):
    body = "Error: unsupported parameter"
    fake_session.queue(body)

    with pytest.raises(VapixResponseError, match="unsupported parameter") as error:
        api.geolocation.set_position(text="roof")
    assert error.value.body == body


@pytest.mark.parametrize("body", ["", "  ", "OK"])
def test_set_position_accepts_empty_or_plain_success(api, fake_session, body):
    fake_session.queue(body)

    assert api.geolocation.set_position(text="roof") is None
