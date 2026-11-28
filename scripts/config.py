"""Central, environment-overridable path configuration for the audit pipeline.

The defaults preserve the original Windows layout (`D:\\Projects\\...`) so that the
Windows checkout keeps working unchanged.  On any other machine (or any layout change)
set the roots via environment variables:

    BOOKS_REPO   /path/to/booksofdictionary
    IOS_REPO     /path/to/tajikdictionaryios
    AND_REPO     /path/to/tajikdictionaryandroid
    EXTRACTED    /path/to/booksofdictionary/extracted      (optional)
    BOOKS_DIR    /path/to/dir/holding/the/book/files        (optional)
    DATASETS_DIR /path/to/booksofdictionary/datasets       (optional)

`BOOKS_DIR` defaults to `<BOOKS_REPO>/books` when that directory exists and to
`<BOOKS_REPO>` otherwise, because some checkouts keep the PDF/zip/clean-text at the
repository root.
"""
from __future__ import annotations

import os

# ---------------------------------------------------------------------------
# roots
# ---------------------------------------------------------------------------
# `scripts/` lives directly inside the books repository, so the repository root and its
# sibling app checkouts are discovered relative to this file.  That makes the defaults
# portable (Windows `D:\Projects\...` and this macOS checkout both resolve correctly)
# while every root remains overridable from the environment.
_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.dirname(_HERE)
_PROJECTS = os.path.dirname(_REPO)

BOOKS_REPO = os.environ.get("BOOKS_REPO") or _REPO
IOS_REPO = os.environ.get("IOS_REPO") or os.path.join(_PROJECTS, "tajikdictionaryios")
AND_REPO = os.environ.get("AND_REPO") or os.path.join(_PROJECTS, "tajikdictionaryandroid")

# short aliases used by the pipeline scripts
IOS = IOS_REPO
AND = AND_REPO


def _existing_dir_or(preferred: str, fallback: str) -> str:
    """Prefer `preferred` when it is a directory, else `fallback`."""
    return preferred if os.path.isdir(preferred) else fallback


BOOKS = os.environ.get("BOOKS_DIR") or _existing_dir_or(
    os.path.join(BOOKS_REPO, "books"), BOOKS_REPO
)
DATASETS = os.environ.get("DATASETS_DIR") or os.path.join(BOOKS_REPO, "datasets")
EXT = os.environ.get("EXTRACTED") or os.path.join(BOOKS_REPO, "extracted")

# ---------------------------------------------------------------------------
# derived extraction layout
# ---------------------------------------------------------------------------
SHARDS = os.path.join(EXT, "shards")
PATCHES = os.path.join(EXT, "patches")
BACKUP = os.path.join(EXT, "backup")
BASELINE = os.path.join(EXT, "baseline")
BASELINE_FILE = os.path.join(BASELINE, "entry_id_baseline.json")
HEADWORD_MAP = os.path.join(BASELINE, "headword_id_map.json")
VERDICTS = os.path.join(PATCHES, "verdicts")
REVIEW_CHUNKS = os.path.join(PATCHES, "review_chunks_v2")
MERGED = os.path.join(PATCHES, "merged_verdicts.json")
REPORTS = os.path.join(PATCHES, "reports")

# ---------------------------------------------------------------------------
# source books
# ---------------------------------------------------------------------------
PDF_GLOB = os.path.join(BOOKS, "*Big-English*")
ZIP_PATH = os.path.join(BOOKS, "farhangi_tojiki_rusi.zip")
CLEAN_TXT = os.path.join(BOOKS, "saymiddinov2006_clean.txt")
BASE_JSON = os.path.join(BOOKS, "saymiddinov2006_tj-ru.json")
MINISTRY_TXT = os.path.join(BOOKS, "vozhahoi_seristemol.txt")

# ---------------------------------------------------------------------------
# app repositories (data + shipped assets)
# ---------------------------------------------------------------------------
IOS_CSV = os.path.join(IOS_REPO, "data", "source", "dictionary.csv")
AND_CSV = os.path.join(AND_REPO, "data", "source", "dictionary.csv")
IOS_SUP = os.path.join(IOS_REPO, "data", "source", "dictionary_supplement.csv")
AND_SUP = os.path.join(AND_REPO, "data", "source", "dictionary_supplement.csv")
IOS_DB = os.path.join(IOS_REPO, "TajikDictionary", "Resources", "dictionary.sqlite")
AND_DB = os.path.join(AND_REPO, "app", "src", "main", "assets", "dictionary.sqlite")

#: relative path of the build tool inside each app repository
BUILD_TOOL = os.path.join("tools", "build_dictionary.py")


def describe() -> str:
    """Human-readable dump used by the pipeline scripts at startup."""
    return (
        f"BOOKS_REPO={BOOKS_REPO}\n  BOOKS={BOOKS}\n  DATASETS={DATASETS}\n"
        f"  EXT={EXT}\n  IOS={IOS_REPO}\n  AND={AND_REPO}\n"
        f"  IOS_CSV={IOS_CSV}\n  AND_CSV={AND_CSV}\n"
    )


if __name__ == "__main__":
    print(describe())
