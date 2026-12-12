"""Asks every source that a build downloads from for one reply, the way a build asks, and
prints what came back. A temporary check: it shows which services refuse a GitHub runner, so
they can all be fixed together instead of one per refresh. Not to be merged."""

import datetime
import importlib
import pkgutil

import requests

import atlas.datasets

# A templated address, with a real value put in, or a base that a build adds a path to.
SAMPLES = {
    "atlas.datasets.world.worldcover": (
        "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/"
        "ESA_WorldCover_10m_2021_v200_N51E000_Map.tif"
    ),
    "atlas.datasets.countries.gb.police_uk": "https://data.police.uk/data/archive/2026-09.zip",
    "atlas.datasets.countries.gb.hm_land_registry": (
        "https://price-paid-data.publicdata.landregistry.gov.uk/pp-2025.csv"
    ),
    "atlas.datasets.countries.gb.planning_data": (
        "https://files.planning.data.gov.uk/dataset/conservation-area.csv"
    ),
    "atlas.datasets.countries.gb.nhs_ods": (
        "https://www.odsdatasearchandexport.nhs.uk/api/getReport?report=RO76"
    ),
    "atlas.datasets.countries.gb.nhs_ae": (
        "https://www.nhs.uk/service-search/find-an-accident-and-emergency-service/results?location=E14"
    ),
    "atlas.datasets.countries.gb.fsa": "https://api.ratings.food.gov.uk/Authorities",
    "atlas.datasets.cities.london.tfl_api": "https://api.tfl.gov.uk/Line/Mode/tube/Status",
    "atlas.datasets.countries.gb.nhs_ae_waits": (
        "https://www.england.nhs.uk/statistics/wp-content/uploads/sites/2/"
        "2026/11/October-2026-CSV-WD35qg.csv"
    ),
    "atlas.datasets.countries.gb.ea_flood_risk": (
        "https://environment.data.gov.uk/spatialdata/risk-of-flooding-from-rivers-and-sea/wms"
        "?service=WMS&request=GetCapabilities"
    ),
}
HEADERS = {"atlas.datasets.countries.gb.fsa": {"x-api-version": "2", "accept": "application/json"}}


def addresses() -> dict[str, set[str]]:
    """Each dataset module's complete addresses: its module-level strings that start with https,
    have no template field left in them and are not a base that a path is added to."""
    found: dict[str, set[str]] = {}
    for info in pkgutil.walk_packages(atlas.datasets.__path__, "atlas.datasets."):
        module = importlib.import_module(info.name)
        urls = {
            value
            for value in vars(module).values()
            if isinstance(value, str)
            and value.startswith("https://")
            and "{" not in value
            and not value.endswith("/")
        }
        if info.name in SAMPLES:
            urls = {SAMPLES[info.name]}
        if urls:
            found[info.name] = urls
    day = (datetime.date.today() - datetime.timedelta(days=2)).strftime("%Y%m%d")
    found["atlas.datasets.countries.gb.gias"] = {
        f"https://ea-edubase-api-prod.azurewebsites.net/edubase/downloads/public/edubasealldata{day}.csv"
    }
    # Addresses that live in a function or a data class, not in a module-level string.
    found["atlas.datasets.world.openstreetmap"] = {
        "https://download.geofabrik.de/europe/united-kingdom/england/greater-london-latest.osm.pbf"
    }
    found["atlas.datasets.countries.gb.dft_stats19"] = {
        "https://data.dft.gov.uk/road-accidents-safety-data/dft-road-casualty-statistics-collision-2024.csv"
    }
    found["atlas.datasets.countries.gb.defra_noise"] = {
        "https://environment.data.gov.uk/spatialdata/noise-data/wcs?service=WCS&request=GetCapabilities"
    }
    return found


def ask(url: str, headers: dict[str, str]) -> str:
    try:
        with requests.get(url, headers=headers, stream=True, timeout=(20, 60)) as reply:
            return str(reply.status_code)
    except requests.RequestException as error:
        return type(error).__name__ + ": " + str(error).splitlines()[0][:120]


def main() -> None:
    for name, urls in sorted(addresses().items()):
        for url in sorted(urls):
            reply = ask(url, HEADERS.get(name, {}))
            print(f"{reply:>6}  {name.removeprefix('atlas.datasets.')}  {url}")


if __name__ == "__main__":
    main()
