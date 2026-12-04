"""Kontrollera att publika byggen saknar betalningsmottagare."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import donate_info as DI

assert not (DI.PAYPAL_BAS or DI.KOFI_URL or DI.swish_nummer())
assert not DI.las_ok()
assert not DI.swish_aktiv()
assert DI.clamp_belopp(-1) == DI.BELOPP_MIN
assert DI.clamp_belopp(None) == DI.BELOPP_STANDARD
