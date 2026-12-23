from __future__ import annotations

import math

import pytest

from vapix_python import VapixResponseError
from vapix_python.ptz_control import PTZPosition


def assert_endpoint(fake_session, endpoint: str) -> None:
    assert fake_session.last["url"].endswith(f"/axis-cgi/{endpoint}")
    assert fake_session.last["method"] == "GET"


def test_live_command_uses_ptz_endpoint_and_base_arguments(api, fake_session):
    fake_session.queue()

    api.ptz.absolute_move(pan=10, speed=40, camera=2)

    assert_endpoint(fake_session, "com/ptz.cgi")
    params = fake_session.last["params"]
    assert params["camera"] == 2
    assert params["html"] == "no"
    assert isinstance(params["timestamp"], int)
    assert params["pan"] == 10.0
    assert params["speed"] == 40


def test_config_command_uses_ptzconfig_endpoint_and_base_arguments(api, fake_session):
    fake_session.queue()

    api.ptz.set_preset_name("Gate", camera=3)

    assert_endpoint(fake_session, "com/ptzconfig.cgi")
    params = fake_session.last["params"]
    assert params["camera"] == 3
    assert params["html"] == "no"
    assert isinstance(params["timestamp"], int)


def test_get_position_parses_full_position(api, fake_session):
    body = (
        "zoom=100\n"
        "autofocus=ON\n"
        "tilt=-4.25\n"
        "focus=2500\n"
        "pan=12.5\n"
        "autoiris=off\n"
        "iris=1750\n"
        "brightness=500\n"
    )
    fake_session.queue(body)

    position = api.ptz.get_position(camera=2)

    assert position == PTZPosition(
        pan=12.5,
        tilt=-4.25,
        zoom=100.0,
        autofocus=True,
        autoiris=False,
        focus=2500,
        iris=1750,
        brightness=500,
        raw={
            "zoom": "100",
            "autofocus": "ON",
            "tilt": "-4.25",
            "focus": "2500",
            "pan": "12.5",
            "autoiris": "off",
            "iris": "1750",
            "brightness": "500",
        },
    )
    assert fake_session.last["params"]["query"] == "position"
    assert fake_session.last["params"]["camera"] == 2


def test_get_position_allows_missing_optional_fields(api, fake_session):
    fake_session.queue("pan=1\ntilt=2\nzoom=3\n")

    assert api.ptz.get_position() == PTZPosition(
        1.0, 2.0, 3.0, raw={"pan": "1", "tilt": "2", "zoom": "3"}
    )


@pytest.mark.parametrize(
    "body",
    [
        "pan=bad\ntilt=2\nzoom=3",
        "pan=1\ntilt=2",
        "pan=1\ntilt=2\nzoom=3\nautofocus=maybe",
        "pan=1\ntilt=2\nzoom=3\nautoiris=true",
        "pan=1\ntilt=2\nzoom=3\nfocus=near",
        "pan=1\ntilt=2\nzoom=3\niris=open",
        "pan=1\ntilt=2\nzoom=3\nbrightness=bright",
    ],
)
def test_get_position_rejects_missing_or_bad_fields(api, fake_session, body):
    fake_session.queue(body)

    with pytest.raises(VapixResponseError) as error:
        api.ptz.get_position()

    assert error.value.body == body


def test_get_limits_parses_key_value_response(api, fake_session):
    fake_session.queue("MinPan=-180\r\nMaxPan=180\r\nMinZoom=1\r\n")

    assert api.ptz.get_limits() == {
        "MinPan": "-180",
        "MaxPan": "180",
        "MinZoom": "1",
    }
    assert fake_session.last["params"]["query"] == "limits"
    assert_endpoint(fake_session, "com/ptz.cgi")


def test_get_presets_filters_multicamera_response(api, fake_session):
    fake_session.queue(
        "Preset Positions for camera 1\n"
        "presetposno1=Lobby\n"
        "Preset Positions for camera 2\n"
        "presetposno1=Gate\n"
        "presetposno3=Parking\n"
    )

    assert api.ptz.get_presets(camera=2) == {1: "Gate", 3: "Parking"}
    assert fake_session.last["params"]["query"] == "presetposall"
    assert fake_session.last["params"]["camera"] == 2


@pytest.mark.parametrize("body", ["speed=50\n", "50\n"])
def test_get_speed_accepts_key_value_and_bare_responses(api, fake_session, body):
    fake_session.queue(body)

    assert api.ptz.get_speed() == 50
    assert fake_session.last["params"]["query"] == "speed"


def test_get_speed_rejects_unparseable_response(api, fake_session):
    body = "speed=fast"
    fake_session.queue(body)

    with pytest.raises(VapixResponseError) as error:
        api.ptz.get_speed()

    assert error.value.body == body


def test_get_capabilities_returns_raw_info(api, fake_session):
    fake_session.queue("PTZ=yes\nContinuousPan=yes\n")

    assert api.ptz.get_capabilities(camera=4) == "PTZ=yes\nContinuousPan=yes\n"
    assert fake_session.last["params"]["info"] == 1
    assert fake_session.last["params"]["camera"] == 4


@pytest.mark.parametrize(
    ("body", "method", "kwargs"),
    [
        ("# Error: PTZ not available", "get_capabilities", {}),
        ("Error: preset is read-only", "set_home", {}),
    ],
)
def test_http_200_vapix_error_bodies_are_rejected(api, fake_session, body, method, kwargs):
    fake_session.queue(body)

    with pytest.raises(VapixResponseError, match="PTZ command rejected") as error:
        getattr(api.ptz, method)(**kwargs)

    assert error.value.body == body


def test_absolute_and_relative_moves_send_only_selected_axes(api, fake_session):
    fake_session.queue()
    assert api.ptz.absolute_move(pan=1, zoom=3, speed=25) is None
    assert fake_session.last["params"]["pan"] == 1.0
    assert "tilt" not in fake_session.last["params"]
    assert fake_session.last["params"]["zoom"] == 3.0

    fake_session.queue()
    assert api.ptz.relative_move(tilt=-2, camera=2) is None
    assert "rpan" not in fake_session.last["params"]
    assert fake_session.last["params"]["rtilt"] == -2.0
    assert "rzoom" not in fake_session.last["params"]


def test_continuous_movement_commands_use_axis_parameters(api, fake_session):
    fake_session.queue()
    api.ptz.continuous_move(-50, 25, 10)
    assert fake_session.last["params"]["continuouspantiltmove"] == "-50,25"
    assert fake_session.last["params"]["continuouszoommove"] == 10

    cases = [
        ("continuous_pantilt", (20, -30), "continuouspantiltmove", "20,-30"),
        ("continuous_zoom", (40,), "continuouszoommove", 40),
        ("continuous_focus", (-10,), "continuousfocusmove", -10),
        ("continuous_iris", (15,), "continuousirismove", 15),
        ("continuous_brightness", (5,), "continuousbrightnessmove", 5),
    ]
    for method, arguments, parameter, expected in cases:
        fake_session.queue()
        getattr(api.ptz, method)(*arguments)
        assert fake_session.last["params"][parameter] == expected


def test_stop_zeroes_continuous_movement(api, fake_session):
    fake_session.queue()

    assert api.ptz.stop() is None

    params = fake_session.last["params"]
    assert params["continuouspantiltmove"] == "0,0"
    assert params["continuouszoommove"] == 0


def test_center_area_direction_home_and_speed_commands(api, fake_session):
    fake_session.queue()
    api.ptz.center_move(100, 200, speed=50)
    assert fake_session.last["params"]["center"] == "100,200"

    fake_session.queue()
    api.ptz.area_zoom(100, 200, 300, speed=50)
    assert fake_session.last["params"]["areazoom"] == "100,200,300"

    fake_session.queue()
    api.ptz.move("left", speed=30)
    assert fake_session.last["params"]["move"] == "left"

    fake_session.queue()
    api.ptz.go_home(speed=20)
    assert fake_session.last["params"]["move"] == "home"

    fake_session.queue()
    api.ptz.set_speed(80)
    assert fake_session.last["params"]["speed"] == 80


@pytest.mark.parametrize(
    ("method", "arguments", "parameter", "value"),
    [
        ("goto_preset_name", ("Gate",), "gotoserverpresetname", "Gate"),
        ("goto_preset_no", (3,), "gotoserverpresetno", 3),
        ("goto_device_preset", (7,), "gotodevicepreset", 7),
    ],
)
def test_preset_recall_uses_live_endpoint(api, fake_session, method, arguments, parameter, value):
    fake_session.queue()

    result = getattr(api.ptz, method)(*arguments, speed=60)

    assert result is None
    assert_endpoint(fake_session, "com/ptz.cgi")
    assert fake_session.last["params"][parameter] == value
    assert fake_session.last["params"]["speed"] == 60


@pytest.mark.parametrize(
    ("method", "level", "parameter"),
    [
        ("set_iris", 1000, "iris"),
        ("set_focus", 2000, "focus"),
        ("set_zoom", 3000, "zoom"),
        ("set_brightness", 4000, "brightness"),
    ],
)
def test_optical_level_commands_return_none(api, fake_session, method, level, parameter):
    fake_session.queue()

    assert getattr(api.ptz, method)(level) is None

    assert_endpoint(fake_session, "com/ptz.cgi")
    assert fake_session.last["params"][parameter] == level


def test_auto_imaging_commands_translate_booleans(api, fake_session):
    fake_session.queue()
    assert api.ptz.set_autofocus(False) is None
    assert fake_session.last["params"]["autofocus"] == "off"

    fake_session.queue()
    assert api.ptz.set_autoiris() is None
    assert fake_session.last["params"]["autoiris"] == "on"


def test_set_preset_name_can_also_set_home(api, fake_session):
    fake_session.queue()

    assert api.ptz.set_preset_name("Lobby", home=True, camera=2) is None

    assert_endpoint(fake_session, "com/ptzconfig.cgi")
    params = fake_session.last["params"]
    assert params["setserverpresetname"] == "Lobby"
    assert params["home"] == "yes"
    assert params["camera"] == 2


def test_numbered_preset_configuration_uses_config_endpoint(api, fake_session):
    cases = [
        ("set_preset_no", (2,), {"setserverpresetno": 2}),
        (
            "rename_preset_no",
            (3, "Gate"),
            {"renameserverpresetno": 3, "newname": "Gate"},
        ),
        ("remove_preset_name", ("Lobby",), {"removeserverpresetname": "Lobby"}),
        ("remove_preset_no", (4,), {"removeserverpresetno": 4}),
        ("set_device_preset", (5,), {"setdevicepreset": 5}),
    ]
    for method, arguments, expected in cases:
        fake_session.queue()
        assert getattr(api.ptz, method)(*arguments) is None
        assert_endpoint(fake_session, "com/ptzconfig.cgi")
        for key, value in expected.items():
            assert fake_session.last["params"][key] == value


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        ({}, {"home": "yes"}),
        (
            {"preset_name": "Entrance"},
            {"home": "yes", "setserverpresetname": "Entrance"},
        ),
        (
            {"preset_number": 6},
            {"home": "yes", "setserverpresetno": 6},
        ),
    ],
)
def test_set_home_uses_config_endpoint(api, fake_session, kwargs, expected):
    fake_session.queue()

    api.ptz.set_home(**kwargs)

    assert_endpoint(fake_session, "com/ptzconfig.cgi")
    for key, value in expected.items():
        assert fake_session.last["params"][key] == value


def test_set_home_rejects_name_and_number_together(api):
    with pytest.raises(ValueError, match="mutually exclusive"):
        api.ptz.set_home(preset_name="Gate", preset_number=2)


@pytest.mark.parametrize("speed", [0, 101])
def test_speed_validation(api, speed):
    with pytest.raises(ValueError, match="speed"):
        api.ptz.set_speed(speed)
    with pytest.raises(ValueError, match="speed"):
        api.ptz.go_home(speed=speed)


@pytest.mark.parametrize("value", [-101, 101])
def test_continuous_speed_validation(api, value):
    methods = [
        ("continuous_move", (value, 0, 0)),
        ("continuous_pantilt", (0, value)),
        ("continuous_zoom", (value,)),
        ("continuous_focus", (value,)),
        ("continuous_iris", (value,)),
        ("continuous_brightness", (value,)),
    ]
    for method, arguments in methods:
        with pytest.raises(
            ValueError,
            match=r"between -100 and 100|continuous|speed|move|focus|iris|brightness|zoom|pan|tilt",
        ):
            getattr(api.ptz, method)(*arguments)


@pytest.mark.parametrize("level", [-1, 10000])
@pytest.mark.parametrize("method", ["set_iris", "set_focus", "set_zoom", "set_brightness"])
def test_optical_level_validation(api, method, level):
    with pytest.raises(ValueError, match=r"iris|focus|zoom|brightness"):
        getattr(api.ptz, method)(level)


def test_axis_moves_require_at_least_one_axis(api):
    with pytest.raises(ValueError, match="requires"):
        api.ptz.absolute_move()
    with pytest.raises(ValueError, match="requires"):
        api.ptz.relative_move()


@pytest.mark.parametrize("value", [math.inf, -math.inf, math.nan])
def test_axis_moves_require_finite_values(api, value):
    with pytest.raises(ValueError, match="finite"):
        api.ptz.absolute_move(pan=value)


def test_camera_validation(api):
    with pytest.raises(ValueError, match="camera"):
        api.ptz.get_capabilities(camera=0)


@pytest.mark.parametrize(
    ("method", "arguments"),
    [
        ("goto_preset_name", ("",)),
        ("set_preset_name", ("   ",)),
        ("remove_preset_name", ("",)),
        ("move", ("  ",)),
    ],
)
def test_names_and_direction_must_be_nonempty(api, method, arguments):
    with pytest.raises(ValueError, match="non-empty"):
        getattr(api.ptz, method)(*arguments)


@pytest.mark.parametrize(
    ("method", "arguments"),
    [
        ("goto_preset_no", (0,)),
        ("goto_device_preset", (0,)),
        ("set_preset_no", (0,)),
        ("rename_preset_no", (0, "name")),
        ("remove_preset_no", (0,)),
        ("set_device_preset", (0,)),
    ],
)
def test_preset_numbers_start_at_one(api, method, arguments):
    with pytest.raises(ValueError, match="preset_number"):
        getattr(api.ptz, method)(*arguments)
