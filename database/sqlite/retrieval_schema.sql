-- Derived from one immutable library snapshot. page_id is cleaned_pages.rowid
-- in that exact file, guarded by the catalog SHA-256 recorded in metadata.
CREATE TABLE metadata (
    version TEXT NOT NULL,
    library_sha256 TEXT NOT NULL,
    documents INTEGER NOT NULL,
    pages INTEGER NOT NULL,
    vocabulary INTEGER NOT NULL
);
CREATE TABLE terms (
    term TEXT PRIMARY KEY,
    idf REAL NOT NULL
) WITHOUT ROWID;
CREATE TABLE indexed_pages (page_id INTEGER PRIMARY KEY);
CREATE TABLE postings (
    term TEXT NOT NULL REFERENCES terms(term),
    page_id INTEGER NOT NULL REFERENCES indexed_pages(page_id),
    weight REAL NOT NULL,
    PRIMARY KEY (term, page_id)
) WITHOUT ROWID;
