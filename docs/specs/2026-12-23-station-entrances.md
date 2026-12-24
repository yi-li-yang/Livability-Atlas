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
- **A door of an interchange belongs to the nearest station of that interchange.** TfL gives a step-free door to the interchange as a whole, and four of them are nearer to a station outside it: Bond Street's at Hanover Square (Oxford Circus), Farringdon's at Barbican, Canary Wharf's at Heron Quays, and Bank's at Monument. TfL's stop data name the interchange of every station (`hubNaptanCode`), so the table of line stops keeps it.
- **The step-free walk** still learns from TfL's topology which stations are step-free, since nothing else says so, and now ends at the step-free doors. OpenStreetMap's `wheelchair=yes` only says which other stations count; their places come from the table. A station in the topology where no line stops does not count, by its own id or its interchange's. So a station that closes for long, or is listed before it opens, leaves every measure at once, and the checks below still pass: tried by taking away the lines of Barking Riverside, Tottenham Hale, Cutty Sark and Battersea Power Station.

The fare zone (`travel-cost`) is unchanged: it takes the zone of the nearest station in a straight line, from the same line stops.

## Why the station's own point stays

The entrances alone would be purer, and worse. NaPTAN lacks some entrances, and some join a path that leads nowhere near on foot. East Acton shows it: its entrance lies on a footway that OpenStreetMap does not join to Erconwald Street, a few metres away, so from the street the entrance is 7.6 minutes off. The station's own point joins Erconwald Street, beside the real entrance, and gives the right walk. With entrances only, the walk is up to 14 minutes too long at Wood Street.

Measured against OpenStreetMap's entrances, which are independent (a station with none there keeps ours, and a way out only does not count):

| Ways in | Homes whose walk is over 1.5 minutes too long | Over 1.5 minutes too short |
| --- | --- | --- |
| The published bundle | 224,183 | 13,445 |
| Entrances only | 31,936 | 27,571 |
| The point only for a station with no entrance | 29,119 | 27,571 |
| Point and entrances (chosen) | 5,656 | 31,771 |

Dropping the point makes the walk too long for five times as many homes. Of the 31,771 homes that the chosen way seems to make too short, 3,905 are at East Acton, where the reference is what is wrong.

## The checks

The QA report has a new group, "Stations" (`qa/stations.py`), which reads the parts of a bundle against each other:

1. A cell has lines nearby exactly where its walk to a station is within 12 minutes.
2. The travel links reach a station at least as soon as the walk does.
3. No step-free station is nearer than the nearest station.
4. Every station is within 20 minutes of its own cell or one of the six around it. The neighbours count because a cell's centre may lie across a railway from the way in: Elmstead Woods is 29 minutes from the centre of its own cell. The longest is 16 minutes, at Heathrow Terminals 2 and 3, which no public path reaches.

The published bundle of version `01eb396a5f73` fails all four (in 76, 249 and 3,746 cells, and at Barking Riverside). A known fact also asks for a short walk to Barking Riverside, as long as a line runs there.

## Known limits

- The walk ends at the way in, not at the platform.
- An entrance that is open only at some hours counts as open.
- An entrance snaps to the nearest street of the walking network, which may be the wrong side of a wall.
- A few of NaPTAN's entrances look misplaced, and make the walk too short: Borough's second (up to 2.0 minutes, 2,237 homes), Angel's (1.6 minutes, 1,583 homes) and perhaps Wembley Central's second (4.0 minutes, 991 homes). No general rule finds them. Each is 110 to 170 m from the nearest entrance in OpenStreetMap, but so are real entrances that OpenStreetMap lacks, such as Battersea Power Station's second and those of Heathrow and Canary Wharf. The cure is a correction in NaPTAN.
