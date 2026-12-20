"""Tests for ClimateGui LVGL screen using a lightweight mock lvgl module."""

from entities.climate import ClimateHandler
from gui.climategui import ClimateGui
from gui.discovery import discover_handlers as discover_guis
from test_lightgui import _FakeLV


def test_climate_gui_discovery():
    guis = discover_guis()
    assert "climate" in guis
    assert guis["climate"] is ClimateGui
    print("PASS: test_climate_gui_discovery")


def test_climate_arc_rotary_and_toggle():
    lv = _FakeLV()
    climate = ClimateHandler("climate.living_room")
    gui = ClimateGui(climate, lv_mod=lv)
    gui.build()

    assert gui.screen.size == (360, 360)
    assert gui.temp_arc.angles == (195, 345)
    assert gui.temp_arc.range == (60, 80)
    assert gui.temp_arc.value == 70
    assert gui.current_label.text == "Room 70F"
    assert gui.target_label.text == "Set 70F HEAT"

    # Rotary adjusts target temp
    gui.on_rotary(3)
    assert climate.get_state()["target_temp"] == 73
    assert gui.temp_arc.value == 73
    assert gui.target_label.text == "Set 73F HEAT"

    # Clamps at 80 and 60
    gui.on_rotary(20)
    assert climate.get_state()["target_temp"] == 80
    gui.on_rotary(-30)
    assert climate.get_state()["target_temp"] == 60

    # Tap center toggles off/on
    gui.center_btn.trigger(lv.EVENT.CLICKED)
    assert climate.get_state()["on"] is False
    assert gui.target_label.text == "OFF"
    gui.center_btn.trigger(lv.EVENT.CLICKED)
    assert climate.get_state()["on"] is True
    assert gui.target_label.text == "Set 60F HEAT"
    print("PASS: test_climate_arc_rotary_and_toggle")


if __name__ == "__main__":
    test_climate_gui_discovery()
    test_climate_arc_rotary_and_toggle()
    print("ALL CLIMATEGUI TESTS PASSED")
