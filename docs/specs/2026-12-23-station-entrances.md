# One table of stations, with their entrances

Status: built on 2026-12-23, after an audit of the published data.

## The problem

The walk to the nearest station (`station-proximity`) said that it went to the nearest entrance. It went to the stations' own points: `naptan.py` read NaPTAN's stop types RLY and MET, and not the entrances, RSE and TMU. Two faults followed.

- **A station was missing.** NaPTAN gives Barking Riverside an easting and a northing but no longitude or latitude, and the module read the latter. The station's own cell had a walk of 39 minutes, to Upney, while the same bundle's lines and travel links knew the station.
- **Walks were too long** where the entrance is far from the station's point, or on another street, as at Rayners Lane and Elm Park.

A third fault went the other way: NaPTAN's stations include the cable car and the Ruislip Lido heritage railway, which nobody commutes from. Cells near them had a short walk to a "station" with no line.

The cause of all three is that each part of the bundle took its stations from a source of its own: NaPTAN for the walk, TfL's line stops for the lines and the travel links, and TfL's station topology with OpenStreetMap for the step-free walk.

## The design

One table, `indicators/stations.ways_in`, has a row for each way into each station. Every indicator that walks to a station reads it.

- **A station is one where a line stops**, in TfL's data. A closed station, one that is not open yet, a cable car and a heritage railway have no line there, so they drop out with no list of exceptions. Tram stops count, as before.
- **The ways into it** are its own point, its active entrances in NaPTAN, and TfL's step-free doors.
- **An entrance belongs to the station whose code it carries.** An entrance's NaPTAN code is the station's code with a number after it. If the code is that of a station with no line, the entrance belongs to none. If it names no station, it belongs to the nearest one within 350 m.
- **The step-free walk** still learns from TfL's topology which stations are step-free, since nothing else says so, and now ends at the step-free doors. OpenStreetMap's `wheelchair=yes` only says which other stations count; their places come from the table.

The fare zone (`travel-cost`) is unchanged: it takes the zone of the nearest station in a straight line, from the same line stops.

## Why the station's own point stays

The entrances alone would be purer, and worse. NaPTAN lacks some entrances, and some join a street that leads nowhere near on foot: with entrances only, the walk is up to 14 minutes too long at Wood Street, and also wrong at Chislehurst, Crayford, North Sheen and Lea Bridge. With both, the walk is too short by up to 4.6 minutes at East Acton and 3.2 in one cell at Rayners Lane. Measured against OpenStreetMap's entrances, which are independent:

| Ways in | Homes whose walk is over 1.5 minutes too long | Over 1.5 minutes too short |
| --- | --- | --- |
| The published bundle | 103,391 | 33,018 |
| Entrances only | 9,363 | 53,781 |
| Point and entrances (chosen) | 7,221 | 58,532 |

These were measured before TfL's step-free doors joined the table. OpenStreetMap lacks entrances too, so part of the last column is its own error.

## The checks

The QA report has a new group, "Stations" (`qa/stations.py`), which reads the parts of a bundle against each other:

1. A cell has lines nearby exactly where its walk to a station is within 12 minutes.
2. The travel links reach a station at least as soon as the walk does.
3. No step-free station is nearer than the nearest station.
4. Every station is within 20 minutes of its own cell or one of the six around it. The neighbours count because a cell's centre may lie across a railway from the way in: Elmstead Woods is 29 minutes from the centre of its own cell. The longest is 16 minutes, at Heathrow Terminals 2 and 3, which no public path reaches.

The published bundle of version `01eb396a5f73` fails all four (in 76, 249 and 3,746 cells, and at Barking Riverside). A known fact also asks for a short walk and a line at Barking Riverside.

## Known limits

- The walk ends at the way in, not at the platform.
- An entrance that is open only at some hours counts as open.
- An entrance snaps to the nearest street of the walking network, which may be the wrong side of a wall.
