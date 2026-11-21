from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path, PurePosixPath
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


ROOT = Path(__file__).parents[2]
REPOSITORY = "XiaofengAlg/MechVQA"
REVISION = "5a6553a85134388907ace147ab4c10caeb1ae903"
LOCAL_DATA_ROOT = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local"))
SPLITS = {
    "train": (12_749, 3_126, "427d15a2a54a16bd5a4f3fb19e1476445f171d90a799eeada24ebebeffe110ee"),
    "val": (766, 245, "8bf9dfe4e2e2e82cd08275cfe8ece5b84c121559a26a182d9b36d9aa5065028d"),
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(url: str, destination: Path, expected_sha256: str | None = None) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        if expected_sha256 is None or sha256_file(destination) == expected_sha256:
            return
        raise ValueError(f"Existing file does not match its expected SHA-256: {destination}")

    temporary = destination.with_name(f"{destination.name}.part")
    last_error: Exception | None = None
    for attempt in range(5):
        try:
            request = Request(url, headers={"User-Agent": "ForgeSight-dataset-fetch/1.0"})
            with urlopen(request, timeout=120) as response, temporary.open("wb") as output:
                shutil.copyfileobj(response, output, length=1024 * 1024)
            if expected_sha256 is not None and sha256_file(temporary) != expected_sha256:
                temporary.unlink(missing_ok=True)
                raise ValueError(f"Downloaded file failed SHA-256 verification: {url}")
            os.replace(temporary, destination)
            return
        except (HTTPError, URLError, TimeoutError, OSError, ValueError) as exc:
            last_error = exc
            temporary.unlink(missing_ok=True)
            if isinstance(exc, ValueError) and "SHA-256" in str(exc):
                raise
            if attempt < 4:
                time.sleep(min(2 ** attempt, 16))
    raise RuntimeError(f"Could not download {url}: {last_error}") from last_error


def read_jsonl(path: Path, expected_rows: int) -> list[dict]:
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if len(rows) != expected_rows:
        raise ValueError(f"Expected {expected_rows} records in {path.name}, found {len(rows)}")
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description="Download and SHA-256 verify all MechVQA drawing images.")
    parser.add_argument("--destination", type=Path, default=LOCAL_DATA_ROOT / "ForgeSight/datasets/MechVQA")
    parser.add_argument("--workers", type=int, default=12)
    args = parser.parse_args()
    if not 1 <= args.workers <= 32:
        parser.error("--workers must be between 1 and 32")

    destination = args.destination.resolve()
    data_dir = destination / "data"
    download_items: list[tuple[str, str, str]] = []
    image_entries: list[dict] = []
    split_paths: dict[str, set[str]] = {}

    for split, (record_count, image_count, jsonl_hash) in SPLITS.items():
        jsonl_path = data_dir / f"{split}.jsonl"
        source_url = f"https://huggingface.co/datasets/{REPOSITORY}/resolve/{REVISION}/data/{split}.jsonl?download=true"
        if not jsonl_path.exists():
            cached = Path.home() / "AppData/Local/Temp" / f"forgesight-mechvqa-{split}.jsonl"
            if cached.exists() and sha256_file(cached) == jsonl_hash:
                jsonl_path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(cached, jsonl_path)
            else:
                download(source_url, jsonl_path, jsonl_hash)
        if sha256_file(jsonl_path) != jsonl_hash:
            raise ValueError(f"Release JSONL hash mismatch for {jsonl_path}")

        rows = read_jsonl(jsonl_path, record_count)
        paths = {image for row in rows for image in row["images"]}
        if len(paths) != image_count:
            raise ValueError(f"Expected {image_count} unique {split} images, found {len(paths)}")
        split_paths[split] = paths
        for source_path in sorted(paths):
            relative = PurePosixPath(source_path)
            digest = relative.stem.lower()
            if len(digest) != 64 or any(char not in "0123456789abcdef" for char in digest):
                raise ValueError(f"Image path is not content-addressed: {source_path}")
            if relative.parent.name != digest[:2]:
                raise ValueError(f"Image hash prefix does not match its parent path: {source_path}")
            local_path = destination.joinpath(*relative.parts)
            image_entries.append({
                "split": split,
                "source_path": source_path,
                "local_path": relative.as_posix(),
                "sha256": digest,
                "extension": relative.suffix.lower(),
            })
            url = f"https://huggingface.co/datasets/{REPOSITORY}/resolve/{REVISION}/{source_path}?download=true"
            download_items.append((url, str(local_path), digest))

    if split_paths["train"] & split_paths["val"]:
        raise ValueError("Train and validation image paths overlap")
    if len(image_entries) != sum(info[1] for info in SPLITS.values()):
        raise ValueError("The combined splits do not contain the expected number of unique images")

    print(f"Downloading {len(download_items)} images into {destination}", flush=True)
    failures: list[str] = []
    completed = 0
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = {
            executor.submit(download, url, Path(path), digest): path
            for url, path, digest in download_items
        }
        for future in as_completed(futures):
            try:
                future.result()
                completed += 1
                if completed % 100 == 0 or completed == len(futures):
                    print(f"Verified {completed}/{len(futures)} images", flush=True)
            except Exception as exc:
                failures.append(f"{futures[future]}: {exc}")

    if failures:
        print("Download failures:", file=sys.stderr)
        for failure in failures[:30]:
            print(f"- {failure}", file=sys.stderr)
        raise SystemExit(f"{len(failures)} image(s) failed. Rerun to resume verified downloads.")

    for entry in image_entries:
        image_path = destination / Path(entry["local_path"])
        entry["bytes"] = image_path.stat().st_size
        if sha256_file(image_path) != entry["sha256"]:
            raise ValueError(f"Image failed final SHA-256 verification: {image_path}")

    fixture_license = ROOT / "test-fixtures/public-engineering-drawings/LICENSE"
    license_path = destination / "LICENSE"
    if not license_path.exists():
        shutil.copyfile(fixture_license, license_path)
    elif license_path.read_bytes() != fixture_license.read_bytes():
        raise ValueError(f"Existing license file differs from the Apache-2.0 license copy: {license_path}")

    manifest = {
        "dataset": "MechVQA VQA SFT",
        "repository": f"https://huggingface.co/datasets/{REPOSITORY}",
        "revision": REVISION,
        "license": "Apache-2.0",
        "records": {split: SPLITS[split][0] for split in SPLITS},
        "unique_images": {split: SPLITS[split][1] for split in SPLITS},
        "images": image_entries,
    }
    (destination / "download_manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    readme = "# MechVQA Drawing Corpus\n\n"
    readme += "Full local copy of the [MechVQA VQA SFT dataset](https://huggingface.co/datasets/XiaofengAlg/MechVQA).\n\n"
    readme += "- License: Apache-2.0 (see `LICENSE`).\n"
    readme += "- Train: 12,749 QA records, 3,126 unique images.\n"
    readme += "- Validation: 766 QA records, 245 unique images.\n"
    readme += "- Total: 13,515 records, 3,371 unique PNG/JPEG images.\n"
    readme += f"- Source revision: `{REVISION}`.\n"
    readme += "- `data/train.jsonl` and `data/val.jsonl` are the upstream records; `images/` preserves content-addressed upstream paths.\n"
    readme += "- `download_manifest.json` records each image's split, source path, byte length, and verified SHA-256.\n\n"
    readme += "This is a visual question-answering dataset, not exhaustive OCR text/box ground truth. Its QA answers must not be reported as OCR accuracy labels. The downloader verifies the release JSONL hashes and every image hash; it does not run ForgeSight or perform an OCR benchmark.\n"
    (destination / "README.md").write_text(readme, encoding="utf-8")

    total_bytes = sum(entry["bytes"] for entry in image_entries)
    print(json.dumps({
        "destination": str(destination),
        "verified_images": len(image_entries),
        "train_images": sum(entry["split"] == "train" for entry in image_entries),
        "validation_images": sum(entry["split"] == "val" for entry in image_entries),
        "image_bytes": total_bytes,
        "dataset_bytes_including_records_and_license": total_bytes + sum((data_dir / f"{s}.jsonl").stat().st_size for s in SPLITS) + license_path.stat().st_size,
    }, indent=2))


if __name__ == "__main__":
    main()
