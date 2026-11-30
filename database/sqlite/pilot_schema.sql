PRAGMA foreign_keys=ON;
CREATE TABLE documents(source_run_id TEXT,asset_id TEXT,metadata_json TEXT NOT NULL,PRIMARY KEY(source_run_id,asset_id));
CREATE TABLE pages(source_run_id TEXT,asset_id TEXT,page INTEGER,text TEXT NOT NULL,text_sha256 TEXT NOT NULL,
 PRIMARY KEY(source_run_id,asset_id,page),FOREIGN KEY(source_run_id,asset_id) REFERENCES documents);
CREATE TABLE chunks(chunk_id TEXT PRIMARY KEY,source_run_id TEXT,asset_id TEXT,page INTEGER,start INTEGER,end INTEGER,
 content TEXT NOT NULL,content_sha256 TEXT NOT NULL,kind TEXT,flags_json TEXT,review_status TEXT NOT NULL CHECK(review_status='unreviewed'),
 CHECK(start>=0 AND end>start),CHECK(length(content)=end-start),
 FOREIGN KEY(source_run_id,asset_id,page) REFERENCES pages);
