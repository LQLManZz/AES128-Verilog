import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("kitcheck", Path(__file__).parents[1] / "kitcheck" / "kitcheck.py")
kitcheck = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kitcheck)


def test_phy_lines_keeps_only_addresses_that_answer():
    text = "00 FFFF FFFF FFFF\r\n03 0007 05A2 7949\r\n04 FFFF FFFF FFFF\r\n0"
    assert kitcheck.phy_lines(text) == [("03", "0007", "05A2", "7949")]
