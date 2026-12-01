-- 계정·동의·게스트·사용량·API 캐시·계정별 저장. 시각은 ISO-8601 UTC 문자열, 날짜(usage_daily.day)는 한국 시간.

CREATE TABLE IF NOT EXISTS accounts (
  id INTEGER PRIMARY KEY,
  login_id TEXT NOT NULL UNIQUE,          -- 소문자·공백 제거 후 저장
  password_hash TEXT NOT NULL,            -- scrypt$n$r$p$salt$hash
  created_at TEXT NOT NULL,
  last_login_at TEXT,
  disabled INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS consents (     -- 동의 이력(지우지 않고 쌓는다)
  id INTEGER PRIMARY KEY,
  account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
  terms_key TEXT NOT NULL,                -- 'privacy' | 'service'
  terms_version TEXT NOT NULL,
  agreed_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS guests (
  guest_id TEXT PRIMARY KEY,              -- 서명 쿠키의 무작위 ID
  ip_hash TEXT NOT NULL,                  -- HMAC(APP_SECRET, IP) 앞 16자. IP 원문은 저장하지 않는다
  first_seen TEXT NOT NULL,
  last_seen TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS usage_daily (
  subject TEXT NOT NULL,                  -- 'account:{id}' | 'guest:{guest_id}'
  day TEXT NOT NULL,                      -- YYYY-MM-DD (Asia/Seoul)
  kind TEXT NOT NULL,                     -- building_api | search_api | llm_call | llm_tokens
  amount INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (subject, day, kind)
);

CREATE TABLE IF NOT EXISTS api_cache (    -- 대장·공고 검색 결과(지오코딩은 넣지 않는다)
  namespace TEXT NOT NULL,                -- 'bldg_title' | 'hunt'
  cache_key TEXT NOT NULL,
  payload TEXT NOT NULL,                  -- JSON
  fetched_at TEXT NOT NULL,
  PRIMARY KEY (namespace, cache_key)
);

CREATE TABLE IF NOT EXISTS saved_notices (
  id INTEGER PRIMARY KEY,
  account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
  sigungu_cd TEXT NOT NULL,               -- 대표 시군구(목록 묶음용). 적용 지역 전체는 notice_json 안
  title TEXT NOT NULL,
  notice_json TEXT NOT NULL,
  file_name TEXT,
  file_path TEXT,
  file_sha256 TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS saved_building_lists (
  id INTEGER PRIMARY KEY,
  account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
  sigungu_cd TEXT NOT NULL,
  label TEXT NOT NULL,
  basis TEXT NOT NULL,                    -- 'notice' | 'ordinance'
  notice_id TEXT,
  bjdong_cds_json TEXT NOT NULL,
  pks_json TEXT NOT NULL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS templates (    -- 안내문 틀·상급자 보고서 틀
  id INTEGER PRIMARY KEY,
  account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
  kind TEXT NOT NULL,                     -- 'letter' | 'report'
  name TEXT NOT NULL,
  body TEXT NOT NULL,
  meta_json TEXT NOT NULL DEFAULT '{}',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  UNIQUE (account_id, kind, name)
);

CREATE INDEX IF NOT EXISTS idx_saved_notices_account ON saved_notices (account_id, sigungu_cd);
CREATE INDEX IF NOT EXISTS idx_lists_account ON saved_building_lists (account_id, sigungu_cd);
