"""Nature reserves in London that are not open to someone who walks up to them, though no open
dataset says so. Each has the source that says it, read on 2026-12-24.

OpenStreetMap is where this belongs: when it marks a reserve as closed or as charging a fee, the
reserve can leave this list. The names are OpenStreetMap's.
"""

CLOSED_GROUNDS = {
    "Kempton Nature Reserve": (
        "for holders of a paid permit (Thames Water, membership conditions of the Friends of "
        "Kempton Nature Reserve); OpenStreetMap marks only one of its two outlines"
    ),
    "Ruxley Gravel Pits": (
        "not usually open to the public (North West Kent Countryside Partnership); by prior "
        "arrangement (Greenspace Information for Greater London, site M105)"
    ),
    "The London Wetland Centre": "charges for admission (Wildfowl and Wetlands Trust, prices)",
}
