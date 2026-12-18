from api_client import fetch_exits, fetch_all_exits
from geo_utils import (
    bounding_box_description,
    canonicalize_exit_code,
    display_station_name,
    format_coords_plain,
)
from line_lookup import canonical_station_name, resolve_line_code, station_lines
from validators import validate_string


async def list_exits_by_line(line_code: str) -> str:
    """
    List all MRT exits on a specific MRT/LRT line.

    Accepts a line code (e.g. 'TEL', 'NSL', 'CCL') or a full line name
    (e.g. 'Thomson-East Coast Line', 'Downtown Line'). Exits are grouped
    by station and described in plain text.
    """
    err = validate_string(line_code, "line_code")
    if err:
        return err

    resolved = resolve_line_code(line_code)
    if resolved is None:
        return (
            f"Unrecognised line: '{line_code}'. Valid codes include: "
            "NSL, EWL, NEL, CCL, DTL, TEL, BPL, SLRT, PLRT. "
            "Full names like 'Thomson-East Coast Line' are also accepted."
        )

    # Fetch the full dataset once (served from cache on warm calls).
    # Filtering in memory avoids one API call per station — a line like EWL
    # has 34 stations, so this turns O(N) network round-trips into O(1).
    all_exits = await fetch_all_exits()
    if isinstance(all_exits, str):
        return all_exits

    # Group by canonical name so a code-keyed row such as 'DT36' or
    # 'DT37 / TE31' joins the same station as a full-name row.
    by_station: dict[str, list[dict]] = {}
    for e in all_exits:
        canonical = canonical_station_name(e.get("station_na", ""))
        if resolved not in station_lines(canonical):
            continue
        by_station.setdefault(canonical, []).append(e)

    lines_out: list[str] = [
        f"MRT exits on the {resolved} ({line_code.upper()}) line:\n"
    ]
    total_exits = 0

    for station_na in sorted(by_station):
        exits = by_station[station_na]
        display = display_station_name(station_na)
        lines_out.append(f"\n{display} ({len(exits)} exit(s)):")
        for e in sorted(exits, key=lambda x: canonicalize_exit_code(x["exit_code"])):
            coords = format_coords_plain(e["lat"], e["lng"])
            lines_out.append(f"  • {canonicalize_exit_code(e['exit_code'])} — {coords}")
        total_exits += len(exits)

    lines_out.append(f"\nTotal: {total_exits} exits across {len(by_station)} station(s).")
    return "\n".join(lines_out)


async def get_station_footprint(station_name: str) -> str:
    """
    Get the complete spatial footprint of a station — all its exits with
    coordinates — to understand how it spreads across street level.

    Returns a list of exits, their coordinates, and a plain-text spread summary
    describing the bounding box (north-south and east-west span in metres).
    """
    err = validate_string(station_name, "station_name")
    if err:
        return err

    exits = await fetch_exits(station_name=station_name)
    if isinstance(exits, str):
        return exits
    if not exits:
        return (
            f"No MRT exits found matching '{station_name}'. "
            "Try a broader search term or check the station name."
        )

    station_na = exits[0]["station_na"]
    display = display_station_name(station_na)
    bbox = bounding_box_description(exits)

    lines: list[str] = [f"Spatial footprint of {display} ({len(exits)} exit(s)):\n"]
    for e in sorted(exits, key=lambda x: canonicalize_exit_code(x["exit_code"])):
        coords = format_coords_plain(e["lat"], e["lng"])
        lines.append(f"  • {canonicalize_exit_code(e['exit_code'])} — {coords}")

    lines.append(f"\nSpread summary: {bbox}")
    return "\n".join(lines)


def register(mcp) -> None:
    mcp.tool()(list_exits_by_line)
    mcp.tool()(get_station_footprint)
