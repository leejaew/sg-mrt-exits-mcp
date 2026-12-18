"""Line and station lookups for TEL5, DTL3e, and code-keyed LTA exits."""

import os
import sys
import time
import unittest
from pathlib import Path

os.environ.setdefault("API_BASE_URL", "https://example.test")
os.environ.setdefault("API_ENDPOINT_PATH", "/mrt-exits")
os.environ.setdefault("API_USERNAME", "test-user")
os.environ.setdefault("API_TOKEN", "test-token")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import api_client
from api_client import _parse_records
from geo_utils import canonicalize_exit_code, display_station_name, normalize_exit_code, parse_coordinates
from line_lookup import (
    canonical_station_name,
    get_stations_for_line,
    station_code_aliases,
    station_lines,
)
from tools.line_tools import list_exits_by_line
from tools.search_tools import get_exit_detail, search_exits_by_station


def _feature(station: str, exit_code: str, *, lng: float = 103.9, lat: float = 1.32, object_id: int = 1, as_list: bool = True) -> dict:
    coordinates: list | str = [lng, lat] if as_list else f"{lng}, {lat}"
    return {
        "properties": {
            "OBJECT_ID": object_id,
            "STATION_NA": station,
            "EXIT_CODE": exit_code,
            "INC_CRC": "TEST",
            "FMEL_UPD_D": "20261216120000",
        },
        "geometry": {"coordinates": coordinates},
    }


def _raw_exit(station: str, exit_code: str, *, lat: float = 1.32, lng: float = 103.9, object_id: int = 1) -> dict:
    """An exit dict as stored before name/code canonicalisation."""
    return {
        "object_id": object_id,
        "station_na": station,
        "exit_code": exit_code,
        "inc_crc": "TEST",
        "fmel_upd_d": "20261216120000",
        "lat": lat,
        "lng": lng,
    }


class StationLineMapTests(unittest.TestCase):
    def test_tel5_and_dtl3e_lines(self) -> None:
        self.assertEqual(station_lines("BEDOK SOUTH MRT STATION"), ["TEL"])
        self.assertEqual(station_lines("XILIN MRT STATION"), ["DTL"])
        self.assertEqual(station_lines("SUNGEI BEDOK MRT STATION"), ["TEL", "DTL"])

        tel = get_stations_for_line("TEL")
        dtl = get_stations_for_line("DTL")
        self.assertIn("BEDOK SOUTH MRT STATION", tel)
        self.assertIn("SUNGEI BEDOK MRT STATION", tel)
        self.assertIn("MARINA SOUTH MRT STATION", tel)
        self.assertNotIn("XILIN MRT STATION", tel)
        self.assertIn("XILIN MRT STATION", dtl)
        self.assertIn("SUNGEI BEDOK MRT STATION", dtl)
        self.assertNotIn("BEDOK SOUTH MRT STATION", dtl)

    def test_other_recent_stations(self) -> None:
        ccl = get_stations_for_line("CCL")
        nel = get_stations_for_line("NEL")
        self.assertIn("KEPPEL MRT STATION", ccl)
        self.assertIn("CANTONMENT MRT STATION", ccl)
        self.assertIn("PRINCE EDWARD ROAD MRT STATION", ccl)
        self.assertIn("PUNGGOL COAST MRT STATION", nel)
        self.assertEqual(station_lines("MARINA SOUTH MRT STATION"), ["TEL"])

    def test_lrt_interchange_rows_are_mapped(self) -> None:
        self.assertEqual(station_lines("BUKIT PANJANG LRT STATION"), ["BPL"])
        self.assertEqual(station_lines("CHOA CHU KANG LRT STATION"), ["BPL"])
        self.assertEqual(station_lines("PUNGGOL LRT STATION"), ["PLRT"])
        self.assertEqual(display_station_name("BUKIT PANJANG LRT STATION"), "Bukit Panjang LRT")
        self.assertEqual(display_station_name("COMPASSVALE LRT STATION"), "Compassvale")

    def test_every_code_alias_resolves_to_a_mapped_station(self) -> None:
        expected = {
            "TE30": "BEDOK SOUTH MRT STATION",
            "DT36": "XILIN MRT STATION",
            "DT37 / TE31": "SUNGEI BEDOK MRT STATION",
            "DT37/TE31": "SUNGEI BEDOK MRT STATION",
            "TE31 / DT37": "SUNGEI BEDOK MRT STATION",
            "DT37": "SUNGEI BEDOK MRT STATION",
            "TE31": "SUNGEI BEDOK MRT STATION",
            "CC30": "KEPPEL MRT STATION",
            "CC31": "CANTONMENT MRT STATION",
            "CC32": "PRINCE EDWARD ROAD MRT STATION",
            "NE18": "PUNGGOL COAST MRT STATION",
            "CC9": "PAYA LEBAR MRT STATION",
            "DT4": "HUME MRT STATION",
            "DT18": "TELOK AYER MRT STATION",
        }
        for code, station in expected.items():
            self.assertEqual(canonical_station_name(code), station, code)
            self.assertEqual(canonical_station_name(code.lower()), station, code)
            self.assertIn(code, station_code_aliases(station))
            self.assertTrue(station_lines(code), code)

        self.assertEqual(
            canonical_station_name("XILIN MRT STATION"),
            "XILIN MRT STATION",
        )
        self.assertEqual(display_station_name("DT36"), "Xilin")
        self.assertEqual(display_station_name("DT37 / TE31"), "Sungei Bedok")
        self.assertEqual(display_station_name("CC32"), "Prince Edward Road")


class ExitCodeTests(unittest.TestCase):
    def test_prefixed_and_bare_codes_match(self) -> None:
        pairs = [("1", "Exit 1"), ("E", "exit e"), ("A", "Exit A"), ("10", "Exit 10")]
        for bare, prefixed in pairs:
            self.assertEqual(normalize_exit_code(bare), normalize_exit_code(prefixed))
            self.assertEqual(canonicalize_exit_code(bare), canonicalize_exit_code(prefixed))
            self.assertTrue(canonicalize_exit_code(bare).startswith("Exit "))

    def test_coordinates_accept_string_and_geojson_pair(self) -> None:
        self.assertEqual(parse_coordinates("103.95, 1.32"), (1.32, 103.95))
        self.assertEqual(parse_coordinates("103.95,1.32"), (1.32, 103.95))
        self.assertEqual(parse_coordinates([103.95, 1.32]), (1.32, 103.95))


class ParseRecordTests(unittest.TestCase):
    def test_code_keyed_names_and_bare_exits_are_normalised(self) -> None:
        parsed = _parse_records(
            [
                _feature("DT36", "1", object_id=1),
                _feature("DT37 / TE31", "2", object_id=2),
                _feature("TE30", "5", object_id=3, as_list=False),
                _feature("XILIN MRT STATION", "Exit 3", object_id=4, as_list=False),
                _feature("CC9", "E", object_id=5),
                _feature("BUGIS MRT STATION", "G", object_id=6),
                {
                    "properties": {
                        "OBJECTID": 7,
                        "STATION_NA": "NE18",
                        "EXIT_CODE": "2",
                        "INC_CRC": "TEST",
                        "FMEL_UPD_D": "20261216120000",
                    },
                    "geometry": {"coordinates": [103.9, 1.41]},
                },
            ]
        )
        by_id = {row["object_id"]: row for row in parsed}
        self.assertEqual(by_id[7]["station_na"], "PUNGGOL COAST MRT STATION")
        self.assertEqual(by_id[7]["exit_code"], "Exit 2")
        self.assertEqual(by_id[1]["station_na"], "XILIN MRT STATION")
        self.assertEqual(by_id[1]["exit_code"], "Exit 1")
        self.assertEqual(by_id[2]["station_na"], "SUNGEI BEDOK MRT STATION")
        self.assertEqual(by_id[2]["exit_code"], "Exit 2")
        self.assertEqual(by_id[3]["station_na"], "BEDOK SOUTH MRT STATION")
        self.assertEqual(by_id[3]["exit_code"], "Exit 5")
        self.assertEqual(by_id[4]["station_na"], "XILIN MRT STATION")
        self.assertEqual(by_id[4]["exit_code"], "Exit 3")
        self.assertEqual(by_id[5]["station_na"], "PAYA LEBAR MRT STATION")
        self.assertEqual(by_id[5]["exit_code"], "Exit E")
        self.assertEqual(by_id[6]["exit_code"], "Exit G")
        self.assertEqual(by_id[3]["lat"], 1.32)
        self.assertEqual(by_id[3]["lng"], 103.9)


class LookupTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self._previous = dict(api_client._cache)
        features = [
            _feature("TE30", "1", lat=1.321, lng=103.950, object_id=1),
            _feature("TE30", "2", lat=1.322, lng=103.951, object_id=2),
            _feature("BEDOK SOUTH MRT STATION", "Exit 5", lat=1.323, lng=103.952, object_id=3, as_list=False),
            _feature("DT36", "1", lat=1.331, lng=103.960, object_id=4),
            _feature("DT36", "2", lat=1.332, lng=103.961, object_id=5),
            _feature("DT36", "3", lat=1.333, lng=103.962, object_id=6),
            _feature("DT37 / TE31", "1", lat=1.341, lng=103.970, object_id=7),
            _feature("DT37 / TE31", "2", lat=1.342, lng=103.971, object_id=8),
            _feature("DT37 / TE31", "3", lat=1.343, lng=103.972, object_id=9),
            _feature("CC30", "1", lat=1.271, lng=103.821, object_id=10),
            _feature("CC31", "4", lat=1.272, lng=103.822, object_id=11),
            _feature("CC32", "1", lat=1.273, lng=103.823, object_id=12),
            _feature("NE18", "1", lat=1.411, lng=103.901, object_id=13),
            _feature("MARINA SOUTH MRT STATION", "Exit 1", lat=1.275, lng=103.865, object_id=14, as_list=False),
            _feature("PAYA LEBAR MRT STATION", "Exit A", lat=1.318, lng=103.893, object_id=15, as_list=False),
            _feature("CC9", "E", lat=1.319, lng=103.894, object_id=16),
            _feature("CC9", "F", lat=1.317, lng=103.892, object_id=17),
            _feature("DT4", "1", lat=1.355, lng=103.769, object_id=18),
            _feature("DT18", "D", lat=1.282, lng=103.848, object_id=19),
            _feature("BUKIT PANJANG LRT STATION", "Exit A", lat=1.378, lng=103.764, object_id=20, as_list=False),
        ]
        api_client._cache["data"] = _parse_records(features)
        api_client._cache["ts"] = time.monotonic()

    def tearDown(self) -> None:
        api_client._cache.clear()
        api_client._cache.update(self._previous)

    async def test_line_listings_include_tel5_and_dtl3e(self) -> None:
        tel = await list_exits_by_line("TEL")
        dtl = await list_exits_by_line("Downtown Line")

        self.assertIn("Bedok South (3 exit(s))", tel)
        self.assertIn("Sungei Bedok (3 exit(s))", tel)
        self.assertIn("Marina South (1 exit(s))", tel)
        self.assertNotIn("Xilin", tel)

        self.assertIn("Xilin (3 exit(s))", dtl)
        self.assertIn("Sungei Bedok (3 exit(s))", dtl)
        self.assertIn("Hume (1 exit(s))", dtl)
        self.assertNotIn("Bedok South", dtl)
        self.assertIn("Exit 1", dtl)
        self.assertIn("Exit 3", dtl)

    async def test_other_new_lines_and_merged_code_exits(self) -> None:
        ccl = await list_exits_by_line("CCL")
        nel = await list_exits_by_line("NEL")
        bpl = await list_exits_by_line("BPL")

        self.assertIn("Keppel (1 exit(s))", ccl)
        self.assertIn("Cantonment (1 exit(s))", ccl)
        self.assertIn("Prince Edward Road (1 exit(s))", ccl)
        self.assertIn("Paya Lebar (3 exit(s))", ccl)
        self.assertIn("Exit A", ccl)
        self.assertIn("Exit E", ccl)
        self.assertIn("Exit F", ccl)
        self.assertNotIn("Cc9", ccl)

        self.assertIn("Punggol Coast (1 exit(s))", nel)
        self.assertIn("Bukit Panjang LRT (1 exit(s))", bpl)

    async def test_station_search_accepts_names_and_codes(self) -> None:
        by_name = await search_exits_by_station("xilin")
        by_code = await search_exits_by_station("dt36")
        self.assertIn("Xilin (3 exit(s))", by_name)
        self.assertIn("Exit 1", by_name)
        self.assertIn("Xilin (3 exit(s))", by_code)
        self.assertEqual(by_name.split("\n", 1)[1], by_code.split("\n", 1)[1])

        sungei = await search_exits_by_station("DT37/TE31")
        self.assertIn("Sungei Bedok (3 exit(s))", sungei)
        spaced = await search_exits_by_station("te31 / dt37")
        self.assertIn("Sungei Bedok (3 exit(s))", spaced)

        paya = await search_exits_by_station("Paya Lebar")
        self.assertIn("Paya Lebar (3 exit(s))", paya)
        self.assertNotIn("Cc9", paya)

    async def test_exit_detail_accepts_either_exit_form(self) -> None:
        by_bare = await get_exit_detail("Xilin", "1")
        by_prefixed = await get_exit_detail("DT36", "Exit 1")
        self.assertIn("Station:      Xilin", by_bare)
        self.assertIn("Exit code:    Exit 1", by_bare)
        self.assertEqual(by_bare, by_prefixed)

        sungei = await get_exit_detail("Sungei Bedok", "Exit 2")
        self.assertIn("Station:      Sungei Bedok", sungei)
        self.assertIn("Exit code:    Exit 2", sungei)
        self.assertIn("Last updated: 2026-12-16", sungei)

        bedok_south = await get_exit_detail("TE30", "5")
        self.assertIn("Station:      Bedok South", bedok_south)
        self.assertIn("Exit code:    Exit 5", bedok_south)

        missing = await get_exit_detail("Xilin", "9")
        self.assertIn("Exit '9' not found", missing)
        self.assertIn("Exit 1", missing)


class RawCodeCacheTests(unittest.IsolatedAsyncioTestCase):
    """Lookups still work when cached rows keep the dataset's raw codes."""

    def setUp(self) -> None:
        self._previous = dict(api_client._cache)
        api_client._cache["data"] = [
            _raw_exit("DT36", "1", object_id=1),
            _raw_exit("DT36", "2", object_id=2),
            _raw_exit("XILIN MRT STATION", "Exit 3", lat=1.333, object_id=3),
            _raw_exit("DT37 / TE31", "3", lat=1.34, object_id=4),
            _raw_exit("SUNGEI BEDOK MRT STATION", "Exit 1", lat=1.341, object_id=5),
            _raw_exit("CC9", "F", lat=1.318, object_id=6),
            _raw_exit("PAYA LEBAR MRT STATION", "Exit A", lat=1.319, object_id=7),
            _raw_exit("BUGIS MRT STATION", "E", lat=1.300, object_id=8),
        ]
        api_client._cache["ts"] = time.monotonic()

    def tearDown(self) -> None:
        api_client._cache.clear()
        api_client._cache.update(self._previous)

    async def test_raw_codes_group_onto_both_lines(self) -> None:
        dtl = await list_exits_by_line("DTL")
        tel = await list_exits_by_line("TEL")
        self.assertIn("Xilin (3 exit(s))", dtl)
        self.assertIn("Sungei Bedok (2 exit(s))", dtl)
        self.assertIn("Exit 1", dtl)
        self.assertIn("Exit 3", dtl)
        self.assertIn("Sungei Bedok (2 exit(s))", tel)
        self.assertNotIn("Xilin", tel)

        detail = await get_exit_detail("Xilin", "Exit 1")
        self.assertIn("Station:      Xilin", detail)
        self.assertIn("Exit code:    Exit 1", detail)

        bugis = await get_exit_detail("Bugis", "Exit E")
        self.assertIn("Exit code:    Exit E", bugis)

        paya = await search_exits_by_station("CC9")
        self.assertIn("Paya Lebar (2 exit(s))", paya)
        self.assertIn("Exit A", paya)
        self.assertIn("Exit F", paya)


if __name__ == "__main__":
    unittest.main()
