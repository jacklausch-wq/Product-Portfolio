"""Local, offline device fingerprinting.

Turns a raw BLE advertisement (the exact bytes captured over the air, stored in
``signal_logs.raw_payload->>'adv_hex'``) into a human-readable identity:

    {vendor, category, model, details}

Everything runs locally against reference databases bundled in ``app/data/``:

  * ``company_ids.json``  — Bluetooth SIG "Company Identifiers" (Nordic mirror).
  * ``service_uuids.json`` — Bluetooth SIG assigned GATT service names.
  * ``manuf``              — Wireshark OUI table for Wi-Fi BSSID vendor lookup.
  * ``mcc-mnc-table.csv``  — MCC/MNC -> carrier table for cellular.

No captured data leaves the machine; we only read shipped reference tables.

If the optional native ``TheengsDecoder`` package is importable we additionally
run manufacturer/service data through it to recover concrete sensor models and
live readings (temperature, humidity, battery, ...). It is fully optional — a
missing/broken import never affects the pure-Python decode below.
"""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

_DATA = Path(__file__).resolve().parent / "data"

# Our category taxonomy (mirrors the desktop icon set):
#   audio phone tablet computer watch wearable tag sensor appliance tv health
#   vehicle hid beacon camera lighting ble_generic  (+ wifi cell drone)


# --------------------------------------------------------------------------- #
# Reference-database loading (once, at import; degrade gracefully if missing). #
# --------------------------------------------------------------------------- #

# Minimal fallback so vendor lookup still works if company_ids.json is absent.
_FALLBACK_COMPANY_IDS: Dict[int, str] = {
    0x004C: "Apple, Inc.",
    0x0006: "Microsoft",
    0x0075: "Samsung Electronics Co. Ltd.",
    0x00E0: "Google",
    0x009E: "Bose Corporation",
    0x0157: "Anhui Huami (Tile/Amazfit)",
    0x0087: "Garmin International",
    0x00BB: "Fitbit, Inc.",
    0x004F: "APT Ltd. (Sonos)",
    0x0171: "Amazon.com Services LLC",
    0x00D2: "Sony Corporation",
    0x0059: "Nordic Semiconductor ASA",
    0x0499: "Ruuvi Innovations Ltd.",
    0x038F: "Xiaomi Inc.",
}


def _load_company_ids() -> Dict[int, str]:
    path = _DATA / "company_ids.json"
    try:
        raw = json.loads(path.read_text())
        out = {int(e["code"]): str(e["name"]) for e in raw}
        # Make sure the fallback essentials are present even if the DB shifts.
        for code, name in _FALLBACK_COMPANY_IDS.items():
            out.setdefault(code, name)
        return out
    except Exception:  # noqa: BLE001 - any failure -> inline fallback
        return dict(_FALLBACK_COMPANY_IDS)


def _load_service_uuids() -> Dict[str, str]:
    path = _DATA / "service_uuids.json"
    try:
        raw = json.loads(path.read_text())
        return {str(e["uuid"]).lower().zfill(4): str(e["name"]) for e in raw}
    except Exception:  # noqa: BLE001
        return {}


def _load_oui() -> Dict[str, str]:
    """Wireshark ``manuf`` -> {AA:BB:CC (upper): vendor}. 24-bit blocks only."""
    path = _DATA / "manuf"
    out: Dict[str, str] = {}
    oui24 = re.compile(r"^[0-9A-Fa-f]{2}:[0-9A-Fa-f]{2}:[0-9A-Fa-f]{2}$")
    try:
        with path.open("r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if not line or line.startswith("#"):
                    continue
                cols = [c.strip() for c in line.rstrip("\n").split("\t") if c.strip()]
                if len(cols) < 2 or not oui24.match(cols[0]):
                    continue
                name = cols[2] if len(cols) >= 3 else cols[1]
                out[cols[0].upper()] = name
    except Exception:  # noqa: BLE001
        pass
    return out


def _load_mcc_mnc() -> Tuple[Dict[Tuple[str, str], str], Dict[str, str]]:
    """Return ((mcc,mnc)->network, mcc->country) from the bundled CSV."""
    path = _DATA / "mcc-mnc-table.csv"
    nets: Dict[Tuple[str, str], str] = {}
    # A single MCC can span many territories (e.g. 310/311 = US + Guam + PR);
    # pick the country with the most rows so the label reads sensibly.
    country_counts: Dict[str, Dict[str, int]] = {}
    try:
        with path.open("r", encoding="utf-8", errors="replace") as fh:
            for row in csv.DictReader(fh):
                mcc = (row.get("MCC") or "").strip()
                mnc = (row.get("MNC") or "").strip()
                net = (row.get("Network") or "").strip()
                country = (row.get("Country") or "").strip()
                if mcc and country:
                    country_counts.setdefault(mcc, {})
                    country_counts[mcc][country] = country_counts[mcc].get(country, 0) + 1
                if mcc and mnc and net:
                    # Index under several MNC spellings so a "1" matches "01".
                    for variant in {mnc, mnc.lstrip("0") or "0", mnc.zfill(2), mnc.zfill(3)}:
                        nets.setdefault((mcc, variant), net)
    except Exception:  # noqa: BLE001
        pass
    countries = {mcc: max(c, key=c.get) for mcc, c in country_counts.items()}
    return nets, countries


COMPANY_IDS = _load_company_ids()
SERVICE_UUIDS = _load_service_uuids()
OUI = _load_oui()
MCC_MNC, MCC_COUNTRY = _load_mcc_mnc()


# --------------------------------------------------------------------------- #
# Static mapping tables.                                                       #
# --------------------------------------------------------------------------- #

# Apple "Continuity" message type (first byte after the 0x004C company id).
# Ref: furiousMAC "Handoff All Your Privacy" + Apple BLE Continuity research.
APPLE_MSG: Dict[int, Tuple[str, str]] = {
    0x02: ("beacon", "iBeacon"),
    0x03: ("phone", "Apple device (AirPrint)"),
    0x05: ("phone", "Apple device (AirDrop)"),
    0x06: ("appliance", "HomeKit accessory"),
    0x07: ("audio", "AirPods / Beats (proximity pairing)"),
    0x08: ("phone", "Apple device (Hey Siri)"),
    0x09: ("tv", "AirPlay target (Apple TV / HomePod)"),
    0x0A: ("phone", "Apple device (AirPlay source)"),
    0x0B: ("watch", "Apple Watch (MagicSwitch)"),
    0x0C: ("phone", "Apple device (Handoff)"),
    0x0D: ("phone", "Apple device (tethering target)"),
    0x0E: ("phone", "Apple device (tethering source)"),
    0x0F: ("phone", "Apple device (Nearby Action)"),
    0x10: ("phone", "Apple device (Nearby Info)"),
    0x12: ("tag", "Apple Find My"),
}

# Bluetooth SIG appearance CATEGORY (appearance >> 6) -> (our category, label).
APPEARANCE_CAT: Dict[int, Tuple[str, str]] = {
    1: ("phone", "Phone"),
    2: ("computer", "Computer"),
    3: ("watch", "Watch"),
    5: ("tv", "Display"),
    6: ("hid", "Remote Control"),
    7: ("wearable", "Glasses"),
    8: ("tag", "Tag"),
    9: ("tag", "Keyring"),
    10: ("tv", "Media Player"),
    11: ("hid", "Barcode Scanner"),
    12: ("sensor", "Thermometer"),
    13: ("health", "Heart Rate Sensor"),
    14: ("health", "Blood Pressure"),
    15: ("hid", "Human Interface Device"),
    16: ("health", "Glucose Meter"),
    17: ("wearable", "Running/Walking Sensor"),
    18: ("wearable", "Cycling"),
    21: ("sensor", "Sensor"),
    22: ("lighting", "Light Fixture"),
    24: ("appliance", "HVAC"),
    25: ("appliance", "Air Conditioning"),
    26: ("appliance", "Humidifier"),
    27: ("appliance", "Heating"),
    31: ("lighting", "Light Source"),
    33: ("audio", "Audio Sink"),
    34: ("audio", "Audio Source"),
    35: ("vehicle", "Motorized Vehicle"),
    36: ("appliance", "Domestic Appliance"),
    37: ("audio", "Wearable Audio"),
    38: ("drone", "Aircraft"),
    39: ("tv", "AV Equipment"),
    40: ("tv", "Display Equipment"),
    41: ("health", "Hearing Aid"),
    42: ("hid", "Gaming"),
    44: ("health", "Pulse Oximeter"),
    45: ("health", "Weight Scale"),
    47: ("health", "Glucose Monitor"),
    48: ("health", "Insulin Pump"),
    81: ("wearable", "Outdoor Sports"),
}

# 16-bit service UUID -> (category|None, label, is_model). ``is_model`` marks a
# service that pins a concrete product (Tile, OpenDroneID) vs. a mere category.
SERVICE_CAT: Dict[int, Tuple[Optional[str], str, bool]] = {
    0x1809: ("sensor", "Health Thermometer", False),
    0x180D: ("health", "Heart Rate", False),
    0x1810: ("health", "Blood Pressure", False),
    0x1808: ("health", "Glucose", False),
    0x1812: ("hid", "HID", False),
    0x1826: ("wearable", "Fitness Machine", False),
    0x1818: ("wearable", "Cycling Power", False),
    0xFEED: ("tag", "Tile", True),
    0xFEEC: ("tag", "Tile", True),
    0xFD3C: ("tag", "Tile", True),
    0xFFFA: ("drone", "OpenDroneID / ASTM Remote ID", True),
    0xFEAA: ("beacon", "Eddystone", True),
    0xFE9F: (None, "Google", False),
    0xFDCD: ("sensor", "Xiaomi/Qingping", False),
    0xFE95: ("sensor", "Xiaomi MiBeacon", False),
    0xFEE0: ("wearable", "Anhui Huami (Amazfit/Mi Band)", False),
    0xFD6F: ("phone", "Exposure Notification", False),
}

# AD types that carry 16-bit service UUID lists.
_SVC16_ADTYPES = {0x02, 0x03, 0x14}
_SVC128_ADTYPES = {0x06, 0x07, 0x15}

# Little-endian first 12 bytes of the Bluetooth Base UUID
# (0000xxxx-0000-1000-8000-00805F9B34FB) — used to recover a 16-bit alias.
_BT_BASE_LE_PREFIX = bytes(
    [0xFB, 0x34, 0x9B, 0x5F, 0x80, 0x00, 0x00, 0x80, 0x00, 0x10, 0x00, 0x00]
)

# Priority tiers (higher wins) for choosing the best (category, model).
_P_VENDOR = 1  # ble_generic, vendor only
_P_SERVICE_HINT = 2  # weak service-UUID category hint
_P_APPEARANCE = 3  # SIG appearance
_P_MODEL = 4  # exact model (Apple/MS/Tile/OpenDroneID)
_P_THEENGS = 5  # native TheengsDecoder hit (concrete model + live readings)


# --------------------------------------------------------------------------- #
# Optional native decoder.                                                     #
# --------------------------------------------------------------------------- #
try:  # pragma: no cover - presence depends on the runtime image
    from TheengsDecoder import decodeBLE as _theengs_decodeBLE  # type: ignore

    _THEENGS_OK = True
except Exception:  # noqa: BLE001 - never let a missing/broken package break us
    _theengs_decodeBLE = None  # type: ignore
    _THEENGS_OK = False


def theengs_available() -> bool:
    return _THEENGS_OK


# Properties from TheengsDecoder that are device metadata, not live readings.
_THEENGS_META = {"brand", "model", "model_id", "type", "mac", "id", "name",
                 "rssi", "manufacturerdata", "servicedata", "servicedatauuid",
                 "track", "cidc", "acts", "cont", "device", "prmac"}

# TheengsDecoder model_id -> our category. ``None`` means "recognized but not
# specific enough" (e.g. generic Apple Continuity) — defer to our own parsing.
_THEENGS_MODEL_CAT: Dict[str, Optional[str]] = {
    "APPLEDEVICE": "phone",
    "APPLEWATCH": "watch",
    "APPLEAIRPODS": "audio",
    "APPLE_CONT": None,
    "IBEACON": "beacon",
    "GAENVELOPE": None,
}


def _run_theengs(
    name: Optional[str],
    mfg_hex: Optional[str],
    service_data: List[Tuple[int, str]],
) -> Optional[Dict[str, Any]]:
    """Best-effort call into the native decoder. Returns a hit dict or None."""
    if not _THEENGS_OK or _theengs_decodeBLE is None:
        return None
    payload: Dict[str, Any] = {"id": "00:00:00:00:00:00"}
    if name:
        payload["name"] = name
    if mfg_hex:
        payload["manufacturerdata"] = mfg_hex
    if service_data:
        uuid16, data = service_data[0]
        payload["servicedatauuid"] = f"0000{uuid16:04x}-0000-1000-8000-00805f9b34fb"
        payload["servicedata"] = data
    try:
        out = _theengs_decodeBLE(json.dumps(payload))
        if not out:
            return None
        dec = json.loads(out)
        if not isinstance(dec, dict) or "model_id" not in dec:
            return None
        return dec
    except Exception:  # noqa: BLE001
        return None


def _reading_category(readings: Dict[str, Any]) -> str:
    """Infer sensor|appliance|health from the live properties Theengs decoded."""
    keys = set(readings)
    if keys & {"weight", "weightkg", "impedance", "heart_rate", "hr", "spo2"}:
        return "health"
    if keys & {"open", "state", "leak", "presence", "motion", "power",
               "energy", "button", "water", "contact"}:
        return "appliance"
    return "sensor"


def _theengs_interpret(
    dec: Dict[str, Any], readings: Dict[str, Any]
) -> Tuple[Optional[str], Optional[str]]:
    """Turn a Theengs hit into (category, model). category None => not specific
    enough to override our own category logic (but readings still merge)."""
    model_id = str(dec.get("model_id") or "")
    brand = dec.get("brand")
    model = dec.get("model")
    if model and brand and str(model).lower().startswith(str(brand).lower()):
        pretty: Optional[str] = str(model)
    else:
        pretty = " ".join(str(x) for x in (brand, model) if x) or (model_id or None)

    if model_id in _THEENGS_MODEL_CAT:
        return _THEENGS_MODEL_CAT[model_id], pretty
    if readings:  # a genuine sensor/appliance/health device with live data
        return _reading_category(readings), pretty
    return None, pretty  # recognized brand only — defer category, keep model


# --------------------------------------------------------------------------- #
# AD-structure parsing.                                                        #
# --------------------------------------------------------------------------- #

def _parse_ad_structures(adv_hex: str) -> List[Tuple[int, bytes]]:
    """Iterate ``[len][adType][data...]`` structures. Trailing zero padding and
    malformed lengths terminate the scan cleanly (never raises)."""
    try:
        data = bytes.fromhex(adv_hex.strip())
    except (ValueError, AttributeError):
        return []
    out: List[Tuple[int, bytes]] = []
    i = 0
    n = len(data)
    while i < n:
        length = data[i]
        if length == 0:  # padding / end of meaningful data
            break
        if i + 1 + length > n:  # truncated -> stop
            break
        ad_type = data[i + 1]
        out.append((ad_type, data[i + 2 : i + 1 + length]))
        i += 1 + length
    return out


def _clean_tx_power(tx_power: Any) -> Optional[int]:
    """The Android sensor stores INT32_MIN (-2147483648) as 'unknown'."""
    if tx_power is None:
        return None
    try:
        v = int(float(tx_power))
    except (ValueError, TypeError):
        return None
    if v <= -128 or v > 127:  # sentinel / out of the valid 1-byte dBm range
        return None
    return v


# --------------------------------------------------------------------------- #
# Public: BLE.                                                                 #
# --------------------------------------------------------------------------- #

def decode_ble_adv(adv_hex: Optional[str], tx_power: Any = None) -> Dict[str, Any]:
    """Decode a BLE advertisement into {vendor, category, model, details}."""
    result: Dict[str, Any] = {
        "vendor": None,
        "category": "ble_generic",
        "model": None,
        "details": {},
    }
    details: Dict[str, Any] = result["details"]

    txp = _clean_tx_power(tx_power)
    if txp is not None:
        details["tx_power"] = txp

    if not adv_hex:
        return result

    ads = _parse_ad_structures(adv_hex)
    if not ads:
        return result

    # (priority, category, model) candidates — the highest priority wins.
    candidates: List[Tuple[int, str, Optional[str]]] = []
    service_names: List[str] = []
    mfg_hex: Optional[str] = None
    service_data: List[Tuple[int, str]] = []
    local_name: Optional[str] = None

    for ad_type, data in ads:
        # ---- Local name ---------------------------------------------------- #
        if ad_type in (0x08, 0x09) and data:
            local_name = data.decode("utf-8", errors="replace").rstrip("\x00")

        # ---- Manufacturer specific data ------------------------------------ #
        elif ad_type == 0xFF and len(data) >= 2:
            company_id = data[0] | (data[1] << 8)  # little-endian
            mfg_hex = data.hex()
            details["company_id"] = f"0x{company_id:04X}"
            vendor = COMPANY_IDS.get(company_id)
            if vendor:
                result["vendor"] = vendor
                candidates.append((_P_VENDOR, "ble_generic", None))
            if company_id == 0x004C and len(data) >= 3:
                # Apple Continuity: [msg_type][len][value...] TLVs.
                msg_type = data[2]
                details["apple_msg_type"] = f"0x{msg_type:02X}"
                cat, model = APPLE_MSG.get(msg_type, ("phone", "Apple device"))
                candidates.append((_P_MODEL, cat, model))
            elif company_id == 0x0006:
                # Microsoft "Swift Pair" beacon.
                candidates.append((_P_MODEL, "computer", "Windows device (Swift Pair)"))

        # ---- Appearance ---------------------------------------------------- #
        elif ad_type == 0x19 and len(data) >= 2:
            appearance = data[0] | (data[1] << 8)
            cat_num = appearance >> 6
            details["appearance"] = appearance
            hit = APPEARANCE_CAT.get(cat_num)
            if hit:
                details["appearance_label"] = hit[1]
                candidates.append((_P_APPEARANCE, hit[0], hit[1]))

        # ---- 16-bit service UUID lists ------------------------------------- #
        elif ad_type in _SVC16_ADTYPES:
            for off in range(0, len(data) - 1, 2):
                uuid16 = data[off] | (data[off + 1] << 8)
                _apply_service_uuid(uuid16, candidates, service_names, result)

        # ---- 16-bit service DATA (also names the service + Theengs input) -- #
        elif ad_type == 0x16 and len(data) >= 2:
            uuid16 = data[0] | (data[1] << 8)
            service_data.append((uuid16, data[2:].hex()))
            _apply_service_uuid(uuid16, candidates, service_names, result)

        # ---- 128-bit service UUID lists ------------------------------------ #
        elif ad_type in _SVC128_ADTYPES and len(data) >= 16:
            # Recover the 16-bit alias when the UUID is in the Bluetooth Base
            # range (…-0000-1000-8000-00805F9B34FB), transmitted little-endian.
            for off in range(0, len(data) - 15, 16):
                chunk = data[off : off + 16]
                if chunk[0:12] == _BT_BASE_LE_PREFIX and chunk[14:16] == b"\x00\x00":
                    uuid16 = chunk[12] | (chunk[13] << 8)
                    _apply_service_uuid(uuid16, candidates, service_names, result)

    # ---- Native decoder (concrete sensor model + live readings) ----------- #
    dec = _run_theengs(local_name, mfg_hex, service_data)
    if dec:
        readings = {
            k: v
            for k, v in dec.items()
            if k not in _THEENGS_META and not isinstance(v, (dict, list))
        }
        category, pretty = _theengs_interpret(dec, readings)
        if category is not None:
            # Authoritative: Theengs pinned a concrete device type.
            details["theengs_model_id"] = dec.get("model_id")
            details.update(readings)
            if dec.get("brand") and result["vendor"] is None:
                result["vendor"] = dec["brand"]
            candidates.append((_P_THEENGS, category, pretty))
        elif readings:
            # Recognized but generic (e.g. Apple Continuity): keep the live
            # readings but let our own parser decide the category.
            details.update(readings)

    if service_names:
        details["services"] = service_names

    # ---- Pick the winning category/model ---------------------------------- #
    if candidates:
        best = max(candidates, key=lambda c: c[0])
        result["category"] = best[1]
        if best[2]:
            result["model"] = best[2]

    return result


def _apply_service_uuid(
    uuid16: int,
    candidates: List[Tuple[int, str, Optional[str]]],
    service_names: List[str],
    result: Dict[str, Any],
) -> None:
    """Record a service UUID: category hint (if known) + human name."""
    name = SERVICE_UUIDS.get(f"{uuid16:04x}")
    known = SERVICE_CAT.get(uuid16)
    if known:
        cat, label, is_model = known
        if not name:
            name = label
        if cat:
            candidates.append((_P_MODEL if is_model else _P_SERVICE_HINT, cat, label if is_model else None))
        elif label and result.get("vendor") is None:
            result["vendor"] = label  # e.g. Google (0xFE9F)
    if name and name not in service_names:
        service_names.append(name)


# --------------------------------------------------------------------------- #
# Public: Wi-Fi + Cellular.                                                    #
# --------------------------------------------------------------------------- #

def wifi_vendor(bssid: Optional[str]) -> Optional[str]:
    """OUI -> vendor for a Wi-Fi BSSID. None for randomized/unknown MACs."""
    if not bssid:
        return None
    hexonly = re.sub(r"[^0-9A-Fa-f]", "", bssid)
    if len(hexonly) < 6:
        return None
    first = int(hexonly[0:2], 16)
    if first & 0x02:  # locally administered (randomized) — no real vendor
        return None
    oui = f"{hexonly[0:2]}:{hexonly[2:4]}:{hexonly[4:6]}".upper()
    return OUI.get(oui)


def cell_carrier(mcc: Optional[str], mnc: Optional[str]) -> Optional[str]:
    """(MCC, MNC) -> 'Carrier (Country)'. Falls back to just the country."""
    if not mcc:
        return None
    mcc = str(mcc).strip()
    country = MCC_COUNTRY.get(mcc)
    if mnc:
        mnc = str(mnc).strip()
        for variant in (mnc, mnc.lstrip("0") or "0", mnc.zfill(2), mnc.zfill(3)):
            net = MCC_MNC.get((mcc, variant))
            if net:
                return f"{net} ({country})" if country else net
    return country
