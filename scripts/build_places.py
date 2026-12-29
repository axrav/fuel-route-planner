import argparse
import csv
import gzip
import io
import re
import zipfile

# GeoNames feature codes for abandoned, historical and destroyed places
DEFUNCT = {"PPLQ", "PPLH", "PPLW"}

# Census names carry their legal type: "Fairfield city", "Boise City city"
LEGAL_SUFFIX = re.compile(r"(?: (?:CDP|[a-z]+))+(?: \(balance\))?$")

HEADER = [
    "source",
    "name",
    "state",
    "latitude",
    "longitude",
    "population",
    "alternate_names",
]


def census_places(path):
    with zipfile.ZipFile(path) as archive:
        (member,) = archive.namelist()
        with archive.open(member) as raw:
            text = io.TextIOWrapper(raw, encoding="utf-8-sig")
            for row in csv.DictReader(text, delimiter="|"):
                row = {key.strip(): value.strip() for key, value in row.items()}
                name = LEGAL_SUFFIX.sub("", row["NAME"])
                yield [
                    "census",
                    name,
                    row["USPS"],
                    row["INTPTLAT"],
                    row["INTPTLONG"],
                    0,
                    "",
                ]


def geonames_places(path):
    with zipfile.ZipFile(path) as archive, archive.open("US.txt") as raw:
        for line in io.TextIOWrapper(raw, encoding="utf-8"):
            row = line.rstrip("\n").split("\t")
            if row[6] != "P" or row[7] in DEFUNCT:
                continue
            alternates = {n for n in (row[1], *row[3].split(",")) if n.isascii()}
            alternates.discard(row[2])
            yield [
                "geonames",
                row[2],
                row[10],
                row[4],
                row[5],
                row[14],
                ",".join(sorted(alternates)),
            ]


def main():
    parser = argparse.ArgumentParser(
        description="Build the US places file from the Census gazetteer and GeoNames."
    )
    parser.add_argument("census", help="<year>_Gaz_place_national.zip from census.gov")
    parser.add_argument(
        "geonames", help="US.zip from download.geonames.org/export/dump/"
    )
    parser.add_argument("output", help="e.g. data/us_places.tsv.gz")
    args = parser.parse_args()

    with gzip.open(args.output, "wt", encoding="utf-8", newline="") as out:
        writer = csv.writer(out, delimiter="\t")
        writer.writerow(HEADER)
        writer.writerows(census_places(args.census))
        writer.writerows(geonames_places(args.geonames))


if __name__ == "__main__":
    main()
