from audio import bluetooth


def test_list_devices_returns_list():
    devs = bluetooth.list_devices()
    assert isinstance(devs, list)


def test_get_default_returns_dict():
    d = bluetooth.get_default()
    assert isinstance(d, dict)
    assert "input" in d and "output" in d
