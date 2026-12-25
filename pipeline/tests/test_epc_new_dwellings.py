import zipfile

from atlas.datasets.countries.gb import epc

HEADER = "address1,address2,address3,postcode,lodgement_date,transaction_type,uprn"


def register(tmp_path, files: dict[str, list[str]]):
    path = tmp_path / "domestic-csv.zip"
    with zipfile.ZipFile(path, "w") as archive:
        for name, rows in files.items():
            archive.writestr(name, "\n".join([HEADER, *rows]) + "\n")
    return path


def test_new_dwellings_are_counted_by_postcode_and_month_of_the_first_certificate(tmp_path):
    path = register(
        tmp_path,
        {
            "certificates-2023.csv": [
                "Flat 1,1 Road,,E1 1AA,2023-05-02,new dwelling,1",
                "Flat 2,1 Road,,E1 1AA,2023-05-30,New Dwelling,2",
                "Flat 3,1 Road,,E1 1AA,2023-06-01,marketed sale,3",  # an old home
            ],
            "certificates-2024.csv": [
                "Flat 1,1 Road,,E1 1AA,2024-01-02,new dwelling,1",  # lodged again
                "Flat 4,1 Road,,E1 1AA,2024-01-02,new dwelling,",
                "Flat 4,1 Road,,E1 1AA,2024-02-02,new dwelling,",  # again, without a UPRN
                "Flat 1,2 Road,,M1 1AA,2024-01-02,new dwelling,9",  # another region
            ],
        },
    )
    found = epc.read_new_dwellings(path, {"E11AA"})
    assert found.to_dict("records") == [
        {"postcode": "E11AA", "month": "2023-05", "homes": 2},
        {"postcode": "E11AA", "month": "2024-01", "homes": 1},
    ]
    # No address and no UPRN is kept.
    assert list(found.columns) == ["postcode", "month", "homes"]


def test_a_register_without_new_dwellings_gives_an_empty_table(tmp_path):
    path = register(tmp_path, {"certificates-2023.csv": ["1 Road,,,E1 1AA,2023-05-02,sale,1"]})
    assert epc.read_new_dwellings(path, {"E11AA"}).empty
