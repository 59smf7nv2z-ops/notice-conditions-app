-- 올린 공고 파일 내용을 DB에 둔다(DATABASE_URL이면 PostgreSQL에 함께 남도록). 키는 saved_notices.file_path와 같다.
CREATE TABLE IF NOT EXISTS saved_files (
  path TEXT PRIMARY KEY,                  -- files/{account_id}/{sha256}{확장자}
  data BLOB NOT NULL
);
