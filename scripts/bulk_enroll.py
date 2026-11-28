"""Enrol many existing users in one go.

Input is a CSV with two columns and no header: userId,image
where image is a local file path or an http(s) URL.

    python scripts/bulk_enroll.py users.csv
    python scripts/bulk_enroll.py users.csv --url http://127.0.0.1:8000 --collection default

Failed rows are printed with the reason and written to <csv>.failed.csv so
they can be fixed and re-run. Re-running is safe: enrolment replaces.
"""
import argparse
import csv
import sys
from pathlib import Path

import httpx


def load_image(source: str, http: httpx.Client) -> bytes:
    if source.startswith(("http://", "https://")):
        res = http.get(source, follow_redirects=True)
        res.raise_for_status()
        return res.content
    return Path(source).expanduser().read_bytes()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("csv_file")
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--collection", default="default")
    args = parser.parse_args()

    done, failed = 0, []
    with httpx.Client(timeout=30) as http, open(args.csv_file, newline="") as fh:
        for row in csv.reader(fh):
            if len(row) < 2 or not row[0].strip():
                continue
            user_id, source = row[0].strip(), row[1].strip()
            try:
                res = http.post(
                    f"{args.url}/enroll",
                    data={"userId": user_id, "collection": args.collection},
                    files={"image": ("image", load_image(source, http))},
                )
                if res.status_code == 200:
                    done += 1
                    continue
                body = res.json()
                reason = body.get("error") or body.get("detail") or f"HTTP {res.status_code}"
            except (OSError, httpx.HTTPError, ValueError) as exc:
                reason = f"{type(exc).__name__}: {exc}"
            failed.append((user_id, source, reason))
            print(f"FAILED  {user_id}  {reason}", file=sys.stderr)

    if failed:
        out = Path(args.csv_file).with_suffix(".failed.csv")
        with out.open("w", newline="") as fh:
            csv.writer(fh).writerows(failed)
        print(f"failed rows written to {out}")
    print(f"enrolled {done}, failed {len(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
