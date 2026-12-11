import json
import re

import pytest


FIRST, SECOND = "2024-06-01", "2024-06-02"


@pytest.fixture
def contract(direct_deploy):
    return direct_deploy("contracts/cycle_stack.py", "BER", FIRST, 2, sdk_version="v0.2.16")


def supply(vm, day, values, edit=None):
    url = ("https://archive-api.open-meteo.com/v1/archive?latitude=52.52&longitude=13.41"
           f"&start_date={day}&end_date={day}&hourly=temperature_2m&timezone=GMT&models=era5")
    obj = {"latitude": 52.5, "longitude": 13.5, "utc_offset_seconds": 0,
           "hourly_units": {"temperature_2m": "°C"},
           "hourly": {"time": [f"{day}T{i:02d}:00" for i in range(24)], "temperature_2m": values}}
    if edit:
        edit(obj)
    vm.clear_mocks()
    vm.mock_web(re.escape(url), {"status": 200, "body": json.dumps(obj).encode()})


def test_nested_cycle_and_boundary_residue(direct_vm, contract, direct_bob):
    supply(direct_vm, FIRST, [0] * 12 + [5] * 12)
    with direct_vm.prank(direct_bob):
        first = contract.append_day(FIRST)
    assert direct_vm.run_validator() is True
    assert first["summary"]["pending"] == [23, 50]
    assert first["summary"]["reversals"] == [[11, 0]]
    assert first["cycles"] == [] and first["final"] is False
    supply(direct_vm, SECOND, [2] * 5 + [4] * 5 + [1] * 14)
    last = contract.append_day(SECOND)
    assert direct_vm.run_validator() is True
    assert last["cycles"] == [
        {"from_hour": 28, "to_hour": 33, "range_tenths_c": 20, "half_cycles": 2},
        {"from_hour": 11, "to_hour": 23, "range_tenths_c": 50, "half_cycles": 1},
        {"from_hour": 23, "to_hour": 47, "range_tenths_c": 40, "half_cycles": 1},
    ]
    assert last["summary"]["spectrum"] == {"20": 2, "40": 1, "50": 1}
    assert last["summary"]["reversals"] == [] and last["summary"]["pending"] is None
    assert last["summary"] == contract.get_summary()
    assert contract.get_day(SECOND) == {key: value for key, value in last.items() if key != "summary"}
    with direct_vm.expect_revert("Time series is complete"):
        contract.append_day(SECOND)


def test_exact_evidence_agreement_even_when_cycles_match(direct_vm, contract):
    supply(direct_vm, FIRST, [0] * 12 + [5] * 12)
    assert contract.append_day(FIRST)["cycles"] == []
    supply(direct_vm, FIRST, [0] * 12 + [4] + [5] * 11)
    assert direct_vm.run_validator() is False
    with direct_vm.expect_revert("Expected the next archive day"):
        contract.append_day(FIRST)


def test_grid_cell_cannot_change_between_days(direct_vm, contract):
    supply(direct_vm, FIRST, [0] * 24)
    contract.append_day(FIRST)
    supply(direct_vm, SECOND, [0] * 24, edit=lambda data: data.update(latitude=52.75))
    with direct_vm.expect_revert("ERA5 grid cell changed"):
        contract.append_day(SECOND)
    assert contract.get_day(SECOND) is None
    supply(direct_vm, SECOND, [0] * 24)
    assert contract.append_day(SECOND)["summary"]["spectrum"] == {}


@pytest.mark.parametrize("edit", [
    lambda data: data.update(utc_offset_seconds=3600),
    lambda data: data["hourly_units"].update(temperature_2m="°F"),
    lambda data: data["hourly"]["time"].reverse(),
    lambda data: data["hourly"]["temperature_2m"].pop(),
])
def test_invalid_source_does_not_advance(direct_vm, contract, edit):
    supply(direct_vm, FIRST, [10] * 24, edit=edit)
    with direct_vm.expect_revert("Invalid or incomplete ERA5 temperature evidence"):
        contract.append_day(FIRST)
    assert contract.get_day(FIRST) is None and contract.get_summary()["processed"] == 0
