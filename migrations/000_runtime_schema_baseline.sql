-- 000_runtime_schema_baseline.sql
--
-- The schema that the application used to create at runtime, moved into the
-- migration ledger so that migrations/ is the single source of truth.
--
-- Before this file, ~450 CREATE/ALTER statements lived inside Python:
-- app._run_startup_migrations() (development only) and ~30 per-blueprint
-- _ensure_schema() helpers that ran on the first request of every worker.
-- Nothing recorded which of them a database had, and an empty database could
-- not be built at all (001_add_users_telegram_id.sql needs the users table,
-- which only the runtime code created).
--
-- How this file was produced: the runtime schema functions of the code at
-- 2f660be were executed against an empty PostgreSQL database, statement by
-- statement, until no new statement succeeded; every successful DDL statement
-- is listed below in that order, grouped by the function that issued it.
-- Applying this file and then 001..023 + add_*.sql yields exactly the schema
-- that the old runtime code + those migrations produced (verified with
-- pg_dump --schema-only on PostgreSQL 18).
--
-- Every statement is idempotent (IF NOT EXISTS / guarded DO blocks), so on an
-- existing database it only creates what is missing. Run
--   python scripts/migrate.py detect
-- first to see which objects (if any) a database lacks, then either
--   python scripts/migrate.py apply --yes      (creates the missing objects)
-- or record it with `migrate.py baseline` when everything is present.
--
-- Data upkeep that the helpers also did (grant column sync, conference
-- field_id backfill, dissertation block cleanup) is NOT schema and stays in
-- the code; development seed data stays in app._seed_dev_data().

-- ── app._run_startup_migrations ───────────────────────────────────────────
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    username TEXT UNIQUE NOT NULL,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    is_admin BOOLEAN DEFAULT FALSE,
    telegram_id BIGINT,
    created_at TIMESTAMP DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS import_audit_log (
    id BIGSERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    file_name VARCHAR(255) NOT NULL,
    imported_rows INTEGER NOT NULL DEFAULT 0,
    result VARCHAR(20) NOT NULL
        CHECK (result IN ('success', 'failure')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_import_audit_created ON import_audit_log(created_at DESC);
CREATE TABLE IF NOT EXISTS dissertations (
    id SERIAL PRIMARY KEY,
    sana TEXT,
    daraja TEXT,
    olim TEXT,
    mavzu TEXT,
    ixtisoslik TEXT,
    muassasa TEXT,
    ilmiy_rahbar TEXT,
    link TEXT,
    created_at TIMESTAMP DEFAULT NOW()
);
ALTER TABLE dissertations ADD COLUMN IF NOT EXISTS fan_tarmoqi TEXT;
ALTER TABLE dissertations ADD COLUMN IF NOT EXISTS ixtisoslik_nomi TEXT;
ALTER TABLE dissertations ADD COLUMN IF NOT EXISTS mavzu_raqami TEXT;
ALTER TABLE dissertations ADD COLUMN IF NOT EXISTS ilmiy_kengash TEXT;
ALTER TABLE dissertations ADD COLUMN IF NOT EXISTS ilmiy_kengash_raqami TEXT;
ALTER TABLE dissertations ADD COLUMN IF NOT EXISTS opponent_1 TEXT;
ALTER TABLE dissertations ADD COLUMN IF NOT EXISTS opponent_2 TEXT;
ALTER TABLE dissertations ADD COLUMN IF NOT EXISTS opponent_3 TEXT;
ALTER TABLE dissertations ADD COLUMN IF NOT EXISTS yetakchi_tashkilot TEXT;
ALTER TABLE dissertations ADD COLUMN IF NOT EXISTS ilmiy_rahbar_daraja TEXT;
ALTER TABLE dissertations ADD COLUMN IF NOT EXISTS yonalish TEXT;
ALTER TABLE dissertations ADD COLUMN IF NOT EXISTS photo_url TEXT;
ALTER TABLE dissertations ADD COLUMN IF NOT EXISTS ilmiy_rahbar_photo_url TEXT;
ALTER TABLE dissertations ADD COLUMN IF NOT EXISTS data_quality VARCHAR(20) DEFAULT 'complete';
CREATE INDEX IF NOT EXISTS idx_dissertations_quality ON dissertations(data_quality);
CREATE TABLE IF NOT EXISTS notifications (
    id SERIAL PRIMARY KEY,
    message TEXT,
    count INTEGER DEFAULT 0,
    created_at TIMESTAMP DEFAULT NOW(),
    is_read BOOLEAN DEFAULT FALSE
);
CREATE TABLE IF NOT EXISTS page_visits (
    id SERIAL PRIMARY KEY,
    user_id INTEGER,
    username TEXT,
    page TEXT,
    ip_address TEXT,
    user_agent TEXT,
    visited_at TIMESTAMP DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_visits_time ON page_visits(visited_at);
CREATE INDEX IF NOT EXISTS idx_visits_user ON page_visits(user_id);
ALTER TABLE page_visits ADD COLUMN IF NOT EXISTS user_id INTEGER;
ALTER TABLE page_visits ADD COLUMN IF NOT EXISTS username VARCHAR(200);
ALTER TABLE page_visits ADD COLUMN IF NOT EXISTS user_agent TEXT;
ALTER TABLE page_visits ADD COLUMN IF NOT EXISTS referrer VARCHAR(500);
ALTER TABLE page_visits ADD COLUMN IF NOT EXISTS session_id VARCHAR(100);
ALTER TABLE page_visits ADD COLUMN IF NOT EXISTS country VARCHAR(10);
CREATE TABLE IF NOT EXISTS blocked_users (
    id SERIAL PRIMARY KEY,
    ip_address VARCHAR(50),
    user_id INTEGER,
    reason VARCHAR(500),
    blocked_by VARCHAR(100) DEFAULT 'admin',
    blocked_until TIMESTAMP,
    is_permanent BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_blocked_ip ON blocked_users(ip_address);
ALTER TABLE blocked_users ADD COLUMN IF NOT EXISTS is_active BOOLEAN DEFAULT TRUE;
ALTER TABLE blocked_users ADD COLUMN IF NOT EXISTS duration_text VARCHAR(50);
ALTER TABLE blocked_users ADD COLUMN IF NOT EXISTS unblocked_at TIMESTAMP;
ALTER TABLE blocked_users ADD COLUMN IF NOT EXISTS unblocked_by VARCHAR(100);
CREATE TABLE IF NOT EXISTS admin_broadcasts (
    id SERIAL PRIMARY KEY,
    message TEXT NOT NULL,
    message_type VARCHAR(50) DEFAULT 'info',
    is_active BOOLEAN DEFAULT TRUE,
    show_to VARCHAR(50) DEFAULT 'all',
    created_at TIMESTAMP DEFAULT NOW(),
    expires_at TIMESTAMP
);
CREATE TABLE IF NOT EXISTS survey_questions (
    id SERIAL PRIMARY KEY,
    question_text VARCHAR(500) NOT NULL,
    question_group INTEGER DEFAULT 1,
    question_order INTEGER DEFAULT 0,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS survey_responses (
    id SERIAL PRIMARY KEY,
    question_id INTEGER REFERENCES survey_questions(id),
    ip_address VARCHAR(50),
    user_id INTEGER,
    username VARCHAR(200),
    answer VARCHAR(20) NOT NULL,
    custom_text TEXT,
    created_at TIMESTAMP DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_survey_responses_question ON survey_responses(question_id);
CREATE INDEX IF NOT EXISTS idx_survey_responses_ip ON survey_responses(ip_address);
CREATE TABLE IF NOT EXISTS universities (
    id SERIAL PRIMARY KEY,
    name VARCHAR(500) NOT NULL UNIQUE,
    short_name VARCHAR(200),
    logo_url VARCHAR(500),
    website VARCHAR(500),
    city VARCHAR(200),
    region VARCHAR(200),
    university_type VARCHAR(100),
    description TEXT,
    founded_year INTEGER,
    rector VARCHAR(300),
    address VARCHAR(500),
    phone VARCHAR(100),
    email VARCHAR(200),
    telegram VARCHAR(200),
    student_count INTEGER,
    teacher_count INTEGER,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_universities_name ON universities (LOWER(name));
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE INDEX IF NOT EXISTS idx_trgm_universities_name ON universities USING gin (lower(name) gin_trgm_ops);
ALTER TABLE universities ADD COLUMN IF NOT EXISTS instagram VARCHAR(200);
ALTER TABLE universities ADD COLUMN IF NOT EXISTS facebook VARCHAR(200);
ALTER TABLE universities ADD COLUMN IF NOT EXISTS youtube VARCHAR(200);
ALTER TABLE universities ADD COLUMN IF NOT EXISTS rector_photo_url VARCHAR(500);
CREATE TABLE IF NOT EXISTS university_images (
    id SERIAL PRIMARY KEY,
    university_id INTEGER REFERENCES universities(id) ON DELETE CASCADE,
    image_url VARCHAR(500) NOT NULL,
    caption VARCHAR(300),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_university_images_uid ON university_images (university_id);
CREATE TABLE IF NOT EXISTS institution_map (
    id SERIAL PRIMARY KEY,
    cyrillic_name TEXT NOT NULL UNIQUE,
    canonical_name TEXT,
    latin_name TEXT,
    category VARCHAR(50) DEFAULT 'universitet',
    region VARCHAR(100),
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT NOW()
);
ALTER TABLE institution_map ADD COLUMN IF NOT EXISTS canonical_name TEXT;
ALTER TABLE institution_map ADD COLUMN IF NOT EXISTS is_active BOOLEAN DEFAULT TRUE;
CREATE INDEX IF NOT EXISTS idx_institution_map_canonical ON institution_map (canonical_name);
CREATE TABLE IF NOT EXISTS institution_renames (
    id SERIAL PRIMARY KEY,
    old_name TEXT NOT NULL,
    new_name TEXT NOT NULL,
    was_merge BOOLEAN DEFAULT FALSE,
    moved_variants JSONB,
    admin_username TEXT,
    created_at TIMESTAMP DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_institution_renames_old ON institution_renames (old_name);
CREATE TABLE IF NOT EXISTS institutions (
    id BIGSERIAL PRIMARY KEY,
    canonical_name TEXT NOT NULL,
    normalized_name TEXT NOT NULL UNIQUE,
    latin_name TEXT,
    category VARCHAR(50) NOT NULL DEFAULT 'boshqa',
    region VARCHAR(100),
    parent_id BIGINT REFERENCES institutions(id) ON DELETE SET NULL,
    merged_into_id BIGINT REFERENCES institutions(id) ON DELETE SET NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS institution_aliases (
    id BIGSERIAL PRIMARY KEY,
    institution_id BIGINT NOT NULL REFERENCES institutions(id) ON DELETE CASCADE,
    raw_name TEXT NOT NULL,
    normalized_name TEXT NOT NULL UNIQUE,
    alias_type VARCHAR(30) NOT NULL DEFAULT 'variant',
    source VARCHAR(50) NOT NULL DEFAULT 'admin',
    review_status VARCHAR(20) NOT NULL DEFAULT 'approved'
        CHECK (review_status IN ('approved', 'rejected')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (institution_id, raw_name)
);
CREATE TABLE IF NOT EXISTS institution_resolution_queue (
    id BIGSERIAL PRIMARY KEY,
    raw_name TEXT NOT NULL UNIQUE,
    normalized_name TEXT NOT NULL,
    reason VARCHAR(30) NOT NULL
        CHECK (reason IN ('unresolved', 'multiple', 'legacy_review')),
    source VARCHAR(50) NOT NULL,
    suggested_institution_id BIGINT REFERENCES institutions(id) ON DELETE SET NULL,
    occurrence_count INTEGER NOT NULL DEFAULT 1,
    status VARCHAR(20) NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'resolved', 'ignored')),
    first_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    resolved_at TIMESTAMPTZ,
    resolved_by TEXT
);
CREATE TABLE IF NOT EXISTS institution_identity_events (
    id BIGSERIAL PRIMARY KEY,
    action VARCHAR(30) NOT NULL,
    source_institution_id BIGINT REFERENCES institutions(id) ON DELETE SET NULL,
    target_institution_id BIGINT REFERENCES institutions(id) ON DELETE SET NULL,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    admin_username TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    undone_at TIMESTAMPTZ,
    undone_by TEXT
);
ALTER TABLE dissertations ADD COLUMN IF NOT EXISTS institution_id BIGINT;
DO $$ BEGIN
    ALTER TABLE dissertations ADD CONSTRAINT dissertations_institution_id_fkey
        FOREIGN KEY (institution_id) REFERENCES institutions(id) ON DELETE SET NULL;
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;
CREATE INDEX IF NOT EXISTS idx_dissertations_institution_id ON dissertations(institution_id);
CREATE INDEX IF NOT EXISTS idx_institution_queue_status ON institution_resolution_queue(status, last_seen_at DESC);
CREATE INDEX IF NOT EXISTS idx_institution_aliases_institution ON institution_aliases(institution_id);
CREATE TABLE IF NOT EXISTS journals (
    id SERIAL PRIMARY KEY,
    name VARCHAR(500) NOT NULL,
    name_en VARCHAR(500),
    issn VARCHAR(20),
    eissn VARCHAR(20),
    publisher VARCHAR(500),
    country VARCHAR(100),
    language VARCHAR(100),
    category VARCHAR(200),
    specialty_codes VARCHAR(500),
    indexing VARCHAR(200),
    website VARCHAR(500),
    description TEXT,
    impact_factor DECIMAL(5,3),
    publish_fee VARCHAR(200),
    review_period VARCHAR(100),
    frequency VARCHAR(100),
    is_predatory BOOLEAN DEFAULT FALSE,
    is_active BOOLEAN DEFAULT TRUE,
    logo_url VARCHAR(500),
    oak_approved BOOLEAN DEFAULT FALSE,
    scopus_indexed BOOLEAN DEFAULT FALSE,
    wos_indexed BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_journals_name ON journals (name);
CREATE INDEX IF NOT EXISTS idx_journals_name ON journals (LOWER(name));
CREATE INDEX IF NOT EXISTS idx_trgm_journals_name ON journals USING gin (lower(name) gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_journals_category ON journals (category);
CREATE INDEX IF NOT EXISTS idx_journals_specialty ON journals (specialty_codes);
ALTER TABLE journals ADD COLUMN IF NOT EXISTS languages VARCHAR(200);
ALTER TABLE journals ADD COLUMN IF NOT EXISTS requirements TEXT;
ALTER TABLE journals ADD COLUMN IF NOT EXISTS registered_number VARCHAR(100);
ALTER TABLE journals ADD COLUMN IF NOT EXISTS registered_date VARCHAR(100);
ALTER TABLE journals ADD COLUMN IF NOT EXISTS article_requirements TEXT;
ALTER TABLE journals ADD COLUMN IF NOT EXISTS accepts_languages VARCHAR(200);
ALTER TABLE journals ADD COLUMN IF NOT EXISTS publish_format VARCHAR(200);
ALTER TABLE journals ADD COLUMN IF NOT EXISTS scholar_indexed BOOLEAN DEFAULT FALSE;
CREATE TABLE IF NOT EXISTS journal_specialties (
    id SERIAL PRIMARY KEY,
    journal_id INTEGER REFERENCES journals(id) ON DELETE CASCADE,
    specialty_code VARCHAR(20) NOT NULL,
    specialty_name VARCHAR(200)
);
CREATE INDEX IF NOT EXISTS idx_journal_spec_code ON journal_specialties (specialty_code);
CREATE INDEX IF NOT EXISTS idx_journal_spec_jid ON journal_specialties (journal_id);
-- The unique index below was only ever built by the development startup code,
-- which de-duplicated first; do the same so it cannot fail on an existing DB.
DELETE FROM journal_specialties a USING journal_specialties b
WHERE a.id > b.id AND a.journal_id = b.journal_id
  AND a.specialty_code = b.specialty_code;
CREATE UNIQUE INDEX IF NOT EXISTS uq_journal_spec ON journal_specialties (journal_id, specialty_code);
CREATE TABLE IF NOT EXISTS yangiliklar (
    id SERIAL PRIMARY KEY,
    title VARCHAR(500) NOT NULL,
    content TEXT,
    summary VARCHAR(1000),
    image_url VARCHAR(500),
    source_url VARCHAR(500),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    is_published BOOLEAN DEFAULT TRUE
);
CREATE INDEX IF NOT EXISTS idx_yangiliklar_created ON yangiliklar(created_at);
ALTER TABLE yangiliklar ADD COLUMN IF NOT EXISTS image_data TEXT;
CREATE TABLE IF NOT EXISTS vacancies (
    id SERIAL PRIMARY KEY,
    title VARCHAR(500) NOT NULL,
    organization VARCHAR(500) NOT NULL,
    location VARCHAR(300),
    specialty VARCHAR(300),
    requirements TEXT,
    description TEXT,
    salary VARCHAR(200),
    contact_info VARCHAR(500),
    contact_url VARCHAR(500),
    vacancy_type VARCHAR(100) DEFAULT 'full_time',
    is_published BOOLEAN DEFAULT TRUE,
    deadline DATE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_vacancies_created ON vacancies(created_at);
CREATE TABLE IF NOT EXISTS olim_profiles (
    id SERIAL PRIMARY KEY,
    olim_name VARCHAR(500) NOT NULL UNIQUE,
    photo_url VARCHAR(500),
    bio TEXT,
    scopus_url VARCHAR(500),
    wos_url VARCHAR(500),
    scholar_url VARCHAR(500),
    youtube_url VARCHAR(500),
    facebook_url VARCHAR(500),
    twitter_url VARCHAR(500),
    instagram_url VARCHAR(500),
    telegram_url VARCHAR(500),
    pinterest_url VARCHAR(500),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS olim_maqolalar (
    id SERIAL PRIMARY KEY,
    olim_name VARCHAR(500) NOT NULL,
    title VARCHAR(1000) NOT NULL,
    authors TEXT,
    journal VARCHAR(500),
    year INTEGER,
    citations INTEGER DEFAULT 0,
    url VARCHAR(500),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS olim_konferensiyalar (
    id SERIAL PRIMARY KEY,
    olim_name VARCHAR(500) NOT NULL,
    title VARCHAR(1000) NOT NULL,
    conference_name VARCHAR(500),
    location VARCHAR(500),
    date DATE,
    url VARCHAR(500),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS olim_ish_faoliyati (
    id SERIAL PRIMARY KEY,
    olim_name VARCHAR(500) NOT NULL,
    position VARCHAR(500) NOT NULL,
    organization VARCHAR(500),
    start_date DATE,
    end_date DATE,
    is_current BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS olim_rasmlar (
    id SERIAL PRIMARY KEY,
    olim_name VARCHAR(500) NOT NULL,
    image_url VARCHAR(500) NOT NULL,
    caption VARCHAR(500),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_olim_maqolalar_name ON olim_maqolalar(olim_name);
CREATE INDEX IF NOT EXISTS idx_olim_konferensiyalar_name ON olim_konferensiyalar(olim_name);
CREATE INDEX IF NOT EXISTS idx_olim_ish_faoliyati_name ON olim_ish_faoliyati(olim_name);
CREATE INDEX IF NOT EXISTS idx_olim_rasmlar_name ON olim_rasmlar(olim_name);
CREATE TABLE IF NOT EXISTS cabinet_users (
    id SERIAL PRIMARY KEY,
    email VARCHAR(255) UNIQUE,
    password_hash VARCHAR(255),
    telegram_id BIGINT UNIQUE,
    telegram_username VARCHAR(100),
    telegram_first_name VARCHAR(100),
    olim_name VARCHAR(500),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_login TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
ALTER TABLE cabinet_users ADD COLUMN IF NOT EXISTS google_id VARCHAR(100);
ALTER TABLE cabinet_users ADD COLUMN IF NOT EXISTS photo_url VARCHAR(500);
ALTER TABLE olim_profiles ADD COLUMN IF NOT EXISTS first_name VARCHAR(200);
ALTER TABLE olim_profiles ADD COLUMN IF NOT EXISTS last_name VARCHAR(200);
ALTER TABLE olim_profiles ADD COLUMN IF NOT EXISTS patronymic VARCHAR(200);
ALTER TABLE olim_profiles ADD COLUMN IF NOT EXISTS title VARCHAR(200);
ALTER TABLE olim_profiles ADD COLUMN IF NOT EXISTS position VARCHAR(300);
ALTER TABLE olim_profiles ADD COLUMN IF NOT EXISTS institution VARCHAR(500);
ALTER TABLE olim_profiles ADD COLUMN IF NOT EXISTS birth_year INTEGER;
ALTER TABLE olim_profiles ADD COLUMN IF NOT EXISTS orcid_url VARCHAR(500);
ALTER TABLE olim_profiles ADD COLUMN IF NOT EXISTS website_url VARCHAR(500);
ALTER TABLE olim_profiles ADD COLUMN IF NOT EXISTS cabinet_user_id INTEGER;
ALTER TABLE olim_profiles ADD COLUMN IF NOT EXISTS academic_degree VARCHAR(50);
ALTER TABLE olim_profiles ADD COLUMN IF NOT EXISTS academic_rank VARCHAR(100);
ALTER TABLE olim_profiles ADD COLUMN IF NOT EXISTS magistratura_mavzu VARCHAR(1000);
ALTER TABLE olim_profiles ADD COLUMN IF NOT EXISTS magistratura_institution VARCHAR(500);
ALTER TABLE olim_profiles ADD COLUMN IF NOT EXISTS magistratura_year INTEGER;
ALTER TABLE olim_profiles ADD COLUMN IF NOT EXISTS region VARCHAR(100);
ALTER TABLE olim_profiles ADD COLUMN IF NOT EXISTS ixtisoslik VARCHAR(100);
ALTER TABLE olim_profiles ADD COLUMN IF NOT EXISTS dissertatsiya_mavzu TEXT;
ALTER TABLE olim_profiles ADD COLUMN IF NOT EXISTS advisor_name VARCHAR(500);
ALTER TABLE olim_profiles ADD COLUMN IF NOT EXISTS consultant_name VARCHAR(500);
ALTER TABLE olim_profiles ADD COLUMN IF NOT EXISTS phd_advisor_name VARCHAR(500);
ALTER TABLE olim_profiles ADD COLUMN IF NOT EXISTS opponents TEXT;
ALTER TABLE olim_profiles ADD COLUMN IF NOT EXISTS defense_year INTEGER;
ALTER TABLE olim_profiles ADD COLUMN IF NOT EXISTS yonalish VARCHAR(300);
ALTER TABLE olim_profiles ADD COLUMN IF NOT EXISTS profile_completed BOOLEAN DEFAULT FALSE;
CREATE INDEX IF NOT EXISTS idx_olim_profiles_olim_name_lower ON olim_profiles (LOWER(TRIM(olim_name)));
ALTER TABLE olim_profiles ADD COLUMN IF NOT EXISTS slug VARCHAR(30);
CREATE UNIQUE INDEX IF NOT EXISTS idx_olim_slug ON olim_profiles(slug) WHERE slug IS NOT NULL;
ALTER TABLE users ADD COLUMN IF NOT EXISTS slug VARCHAR(30);
CREATE UNIQUE INDEX IF NOT EXISTS idx_user_slug ON users(slug) WHERE slug IS NOT NULL;
CREATE TABLE IF NOT EXISTS username_history (
    id SERIAL PRIMARY KEY,
    profile_id INTEGER REFERENCES olim_profiles(id) ON DELETE CASCADE,
    old_slug VARCHAR(30),
    new_slug VARCHAR(30),
    changed_at TIMESTAMP DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_username_history_old ON username_history(old_slug);
CREATE TABLE IF NOT EXISTS olim_shogirdlar (
    id SERIAL PRIMARY KEY,
    olim_name VARCHAR(500) NOT NULL,
    student_name VARCHAR(500) NOT NULL,
    degree VARCHAR(50),
    year INTEGER,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
ALTER TABLE olim_shogirdlar ADD COLUMN IF NOT EXISTS mavzu VARCHAR(500);
ALTER TABLE olim_shogirdlar ADD COLUMN IF NOT EXISTS holati VARCHAR(50) DEFAULT 'jarayonda';
CREATE INDEX IF NOT EXISTS idx_olim_shogirdlar_name ON olim_shogirdlar(olim_name);
CREATE INDEX IF NOT EXISTS idx_dissertations_olim ON dissertations(olim);
CREATE INDEX IF NOT EXISTS idx_dissertations_ixtisoslik ON dissertations(ixtisoslik);
CREATE INDEX IF NOT EXISTS idx_dissertations_ilmiy_rahbar ON dissertations(ilmiy_rahbar);
CREATE INDEX IF NOT EXISTS idx_dissertations_daraja ON dissertations(daraja);
CREATE INDEX IF NOT EXISTS idx_dissertations_sana ON dissertations(sana);
CREATE INDEX IF NOT EXISTS idx_fts ON dissertations
USING gin(to_tsvector('simple',
    coalesce(olim,'') || ' ' ||
    coalesce(mavzu,'') || ' ' ||
    coalesce(ilmiy_rahbar,'') || ' ' ||
    coalesce(muassasa,'')
));
CREATE INDEX IF NOT EXISTS idx_trgm_olim ON dissertations USING gin((LOWER(TRIM(olim))) gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_trgm_mavzu ON dissertations USING gin((LOWER(TRIM(mavzu))) gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_trgm_rahbar ON dissertations USING gin((LOWER(TRIM(ilmiy_rahbar))) gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_trgm_muassasa ON dissertations USING gin((LOWER(TRIM(muassasa))) gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_trgm_opp1 ON dissertations USING gin((LOWER(TRIM(COALESCE(opponent_1,'')))) gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_trgm_opp2 ON dissertations USING gin((LOWER(TRIM(COALESCE(opponent_2,'')))) gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_trgm_opp3 ON dissertations USING gin((LOWER(TRIM(COALESCE(opponent_3,'')))) gin_trgm_ops);
ALTER TABLE journals ADD COLUMN IF NOT EXISTS name_normalized VARCHAR(600);
ALTER TABLE journals ADD COLUMN IF NOT EXISTS quartile VARCHAR(5);
ALTER TABLE journals ADD COLUMN IF NOT EXISTS sjr DECIMAL(6,3);
ALTER TABLE journals ADD COLUMN IF NOT EXISTS h_index INTEGER;
ALTER TABLE journals ADD COLUMN IF NOT EXISTS suspect_reason VARCHAR(200);
ALTER TABLE journals ADD COLUMN IF NOT EXISTS source VARCHAR(30) DEFAULT 'manual';
CREATE INDEX IF NOT EXISTS idx_journals_name_trgm ON journals USING gin (name_normalized gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_journals_issn ON journals (issn) WHERE issn IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_journals_eissn ON journals (eissn) WHERE eissn IS NOT NULL;
CREATE TABLE IF NOT EXISTS suspect_publishers (
    id SERIAL PRIMARY KEY,
    publisher VARCHAR(400) NOT NULL UNIQUE,
    publisher_normalized VARCHAR(400),
    reason VARCHAR(200),
    created_at TIMESTAMP DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS journal_search_log (
    id SERIAL PRIMARY KEY,
    query VARCHAR(300),
    result_count INTEGER DEFAULT 0,
    had_warning BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT NOW()
);
ALTER TABLE olim_maqolalar ADD COLUMN IF NOT EXISTS journal_flag VARCHAR(20);
CREATE TABLE IF NOT EXISTS blog_posts (
    id SERIAL PRIMARY KEY,
    title VARCHAR(500) NOT NULL,
    slug VARCHAR(500) UNIQUE,
    summary VARCHAR(1000),
    content TEXT NOT NULL,
    category VARCHAR(100),
    image_url VARCHAR(500),
    author VARCHAR(200) DEFAULT 'Olimlar.uz jamoasi',
    views INTEGER DEFAULT 0,
    is_published BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_blog_created ON blog_posts(created_at);
CREATE TABLE IF NOT EXISTS course_subscribers (
    id SERIAL PRIMARY KEY,
    email VARCHAR(255) NOT NULL UNIQUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS courses (
    id SERIAL PRIMARY KEY,
    title VARCHAR(300) NOT NULL,
    description VARCHAR(600),
    icon VARCHAR(16),
    status VARCHAR(20) DEFAULT 'planned',
    progress_percent INTEGER DEFAULT 0,
    sort_order INTEGER DEFAULT 0,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS course_interest (
    id SERIAL PRIMARY KEY,
    course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(course_id, user_id)
);
CREATE TABLE IF NOT EXISTS course_views (
    course_id INTEGER PRIMARY KEY REFERENCES courses(id) ON DELETE CASCADE,
    view_count BIGINT DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_course_interest_course ON course_interest(course_id);
ALTER TABLE users ADD COLUMN IF NOT EXISTS region VARCHAR(100);
ALTER TABLE users ADD COLUMN IF NOT EXISTS visit_count INTEGER DEFAULT 0;
ALTER TABLE users ADD COLUMN IF NOT EXISTS telegram_id BIGINT;
CREATE UNIQUE INDEX IF NOT EXISTS uq_users_telegram_id ON users(telegram_id) WHERE telegram_id IS NOT NULL;
ALTER TABLE users ADD COLUMN IF NOT EXISTS acquisition_source VARCHAR(32);
ALTER TABLE users ADD COLUMN IF NOT EXISTS acquisition_source_other TEXT;
ALTER TABLE users ADD COLUMN IF NOT EXISTS acquisition_survey_shown_at TIMESTAMP;
ALTER TABLE users ADD COLUMN IF NOT EXISTS acquisition_survey_answered_at TIMESTAMP;
CREATE INDEX IF NOT EXISTS idx_users_acquisition_source ON users(acquisition_source);

-- ── blueprints.articles._ensure_schema ────────────────────────────────────
CREATE TABLE IF NOT EXISTS scientific_fields (
    id                SERIAL PRIMARY KEY,
    parent_id         INTEGER REFERENCES scientific_fields(id) ON DELETE RESTRICT,
    name_uz           TEXT         NOT NULL,
    name_uz_cyrillic  TEXT,
    name_ru           TEXT,
    code              VARCHAR(32),
    slug              VARCHAR(200) NOT NULL UNIQUE,
    level             SMALLINT     NOT NULL DEFAULT 1,
    description       TEXT,
    sort_order        INTEGER      NOT NULL DEFAULT 0,
    is_active         BOOLEAN      NOT NULL DEFAULT TRUE,
    source_name       TEXT,
    source_url        TEXT,
    source_updated_at DATE,
    created_at        TIMESTAMP    NOT NULL DEFAULT NOW(),
    updated_at        TIMESTAMP    NOT NULL DEFAULT NOW()
);
ALTER TABLE scientific_fields ADD COLUMN IF NOT EXISTS raw_name TEXT;
ALTER TABLE scientific_fields ADD COLUMN IF NOT EXISTS source_line INTEGER;
ALTER TABLE scientific_fields ADD COLUMN IF NOT EXISTS source_sha256 CHAR(64);
ALTER TABLE scientific_fields ADD COLUMN IF NOT EXISTS review_status VARCHAR(24);
ALTER TABLE scientific_fields ADD COLUMN IF NOT EXISTS reviewed_by INTEGER;
ALTER TABLE scientific_fields ADD COLUMN IF NOT EXISTS reviewed_at TIMESTAMP;
ALTER TABLE scientific_fields ADD COLUMN IF NOT EXISTS missing_parent_code VARCHAR(32);
CREATE UNIQUE INDEX IF NOT EXISTS uq_scientific_fields_code ON scientific_fields (code) WHERE code IS NOT NULL AND code <> '';
CREATE INDEX IF NOT EXISTS idx_scientific_fields_review ON scientific_fields (review_status);
CREATE INDEX IF NOT EXISTS idx_scientific_fields_missing_parent ON scientific_fields (missing_parent_code) WHERE missing_parent_code IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_scientific_fields_code_sort ON scientific_fields (code);
CREATE INDEX IF NOT EXISTS idx_scientific_fields_parent ON scientific_fields (parent_id);
CREATE INDEX IF NOT EXISTS idx_scientific_fields_level ON scientific_fields (level, sort_order);
CREATE INDEX IF NOT EXISTS idx_scientific_fields_active ON scientific_fields (is_active) WHERE is_active;
CREATE TABLE IF NOT EXISTS scientific_articles (
    id                  SERIAL PRIMARY KEY,
    title               TEXT         NOT NULL,
    title_uz            TEXT,
    slug                VARCHAR(220) NOT NULL UNIQUE,
    abstract            TEXT,
    keywords            TEXT,
    language            VARCHAR(8)   NOT NULL DEFAULT 'uz',
    publication_year    INTEGER,
    publication_date    DATE,
    journal_name        TEXT,
    volume              VARCHAR(50),
    issue               VARCHAR(50),
    pages               VARCHAR(50),
    doi                 VARCHAR(255),
    external_url        TEXT,
    pdf_path            TEXT,
    pdf_original_name   TEXT,
    pdf_size            BIGINT,
    pdf_mime_type       VARCHAR(100),
    checksum_sha256     CHAR(64),
    license_type        VARCHAR(40)  NOT NULL DEFAULT 'unknown',
    license_url         TEXT,
    access_type         VARCHAR(40)  NOT NULL DEFAULT 'metadata_only',
    version_type        VARCHAR(40)  NOT NULL DEFAULT 'other',
    source_type         VARCHAR(40)  NOT NULL DEFAULT 'other_verified_source',
    source_name         TEXT,
    source_url          TEXT,
    copyright_note      TEXT,
    permission_note     TEXT,
    rights_confirmed_by INTEGER,
    rights_confirmed_at TIMESTAMP,
    index_scopus        BOOLEAN      NOT NULL DEFAULT FALSE,
    index_wos           BOOLEAN      NOT NULL DEFAULT FALSE,
    index_doaj          BOOLEAN      NOT NULL DEFAULT FALSE,
    index_other         TEXT,
    verification_status VARCHAR(24)  NOT NULL DEFAULT 'draft',
    publication_status  VARCHAR(24)  NOT NULL DEFAULT 'draft',
    is_featured         BOOLEAN      NOT NULL DEFAULT FALSE,
    view_count          INTEGER      NOT NULL DEFAULT 0,
    download_count      INTEGER      NOT NULL DEFAULT 0,
    created_by          INTEGER,
    reviewed_by         INTEGER,
    reviewed_at         TIMESTAMP,
    created_at          TIMESTAMP    NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMP    NOT NULL DEFAULT NOW()
);
ALTER TABLE scientific_articles ADD COLUMN IF NOT EXISTS title_uz TEXT;
CREATE UNIQUE INDEX IF NOT EXISTS uq_scientific_articles_doi ON scientific_articles (doi) WHERE doi IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_articles_checksum ON scientific_articles (checksum_sha256) WHERE checksum_sha256 IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_articles_public ON scientific_articles (publication_status, verification_status, publication_year DESC);
CREATE INDEX IF NOT EXISTS idx_articles_year ON scientific_articles (publication_year DESC);
CREATE INDEX IF NOT EXISTS idx_articles_language ON scientific_articles (language);
CREATE INDEX IF NOT EXISTS idx_articles_journal ON scientific_articles (journal_name);
CREATE INDEX IF NOT EXISTS idx_articles_created ON scientific_articles (created_at DESC);
CREATE INDEX IF NOT EXISTS idx_articles_views ON scientific_articles (view_count DESC);
ALTER TABLE scientific_articles ADD COLUMN IF NOT EXISTS openalex_id VARCHAR(32);
ALTER TABLE scientific_articles ADD COLUMN IF NOT EXISTS crossref_member_id VARCHAR(32);
ALTER TABLE scientific_articles ADD COLUMN IF NOT EXISTS primary_issn VARCHAR(20);
ALTER TABLE scientific_articles ADD COLUMN IF NOT EXISTS is_retracted BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE scientific_articles ADD COLUMN IF NOT EXISTS citation_count INTEGER;
ALTER TABLE scientific_articles ADD COLUMN IF NOT EXISTS citation_count_source VARCHAR(24);
ALTER TABLE scientific_articles ADD COLUMN IF NOT EXISTS citation_count_checked_at TIMESTAMP;
ALTER TABLE scientific_articles ADD COLUMN IF NOT EXISTS metadata_last_synced_at TIMESTAMP;
ALTER TABLE scientific_articles ADD COLUMN IF NOT EXISTS metadata_source_summary JSONB;
CREATE UNIQUE INDEX IF NOT EXISTS uq_scientific_articles_openalex ON scientific_articles (openalex_id) WHERE openalex_id IS NOT NULL AND openalex_id <> '';
CREATE INDEX IF NOT EXISTS idx_articles_primary_issn ON scientific_articles (primary_issn) WHERE primary_issn IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_articles_retracted ON scientific_articles (is_retracted) WHERE is_retracted;
CREATE INDEX IF NOT EXISTS idx_articles_metadata_synced ON scientific_articles (metadata_last_synced_at NULLS FIRST);
CREATE TABLE IF NOT EXISTS article_authors (
    id                  SERIAL PRIMARY KEY,
    article_id          INTEGER NOT NULL REFERENCES scientific_articles(id) ON DELETE CASCADE,
    author_name         TEXT    NOT NULL,
    author_order        INTEGER NOT NULL DEFAULT 1,
    orcid               VARCHAR(64),
    affiliation         TEXT,
    linked_user_id      INTEGER,
    linked_scientist_id INTEGER,
    is_corresponding    BOOLEAN NOT NULL DEFAULT FALSE,
    created_at          TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_article_authors_article ON article_authors (article_id, author_order);
CREATE INDEX IF NOT EXISTS idx_article_authors_name ON article_authors (author_name);
ALTER TABLE article_authors ADD COLUMN IF NOT EXISTS openalex_author_id VARCHAR(32);
CREATE INDEX IF NOT EXISTS idx_article_authors_openalex ON article_authors (openalex_author_id) WHERE openalex_author_id IS NOT NULL;
CREATE TABLE IF NOT EXISTS article_scientific_fields (
    id                  SERIAL PRIMARY KEY,
    article_id          INTEGER NOT NULL REFERENCES scientific_articles(id) ON DELETE CASCADE,
    scientific_field_id INTEGER NOT NULL REFERENCES scientific_fields(id) ON DELETE RESTRICT,
    is_primary          BOOLEAN NOT NULL DEFAULT FALSE,
    created_at          TIMESTAMP NOT NULL DEFAULT NOW(),
    UNIQUE (article_id, scientific_field_id)
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_article_primary_field ON article_scientific_fields (article_id) WHERE is_primary;
CREATE INDEX IF NOT EXISTS idx_article_fields_field ON article_scientific_fields (scientific_field_id);

-- ── blueprints.conferences._ensure_schema ─────────────────────────────────
CREATE TABLE IF NOT EXISTS conferences (
    id SERIAL PRIMARY KEY,
    title VARCHAR(600) NOT NULL,
    title_slug VARCHAR(250) UNIQUE,
    scope VARCHAR(10) NOT NULL CHECK (scope IN ('local','international')),
    organizer VARCHAR(400),
    field VARCHAR(200),
    region VARCHAR(100),
    city VARCHAR(150),
    event_type VARCHAR(50),
    start_date DATE,
    end_date DATE,
    is_multiday BOOLEAN DEFAULT FALSE,
    format VARCHAR(20),
    publisher VARCHAR(200),
    is_scopus_indexed BOOLEAN DEFAULT FALSE,
    submission_deadline DATE,
    country VARCHAR(100),
    source_url VARCHAR(500),
    source_id VARCHAR(300) UNIQUE,
    description TEXT,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_conf_scope_date ON conferences(scope, start_date) WHERE is_active = TRUE;
CREATE INDEX IF NOT EXISTS idx_conf_field ON conferences(field);
CREATE INDEX IF NOT EXISTS idx_conf_region ON conferences(region) WHERE scope = 'local';
CREATE INDEX IF NOT EXISTS idx_conf_title_trgm ON conferences USING GIN (title gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_trgm_conferences_title ON conferences USING gin (lower(title) gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_trgm_conferences_organizer ON conferences USING gin (lower(organizer) gin_trgm_ops);
CREATE TABLE IF NOT EXISTS user_conference_bookmarks (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    conference_id INTEGER NOT NULL REFERENCES conferences(id) ON DELETE CASCADE,
    created_at TIMESTAMP DEFAULT NOW(),
    UNIQUE(user_id, conference_id)
);
CREATE INDEX IF NOT EXISTS idx_conf_bm_user ON user_conference_bookmarks(user_id, created_at DESC);
ALTER TABLE IF EXISTS roadmap_conferences ADD COLUMN IF NOT EXISTS source_conference_id INTEGER;
CREATE TABLE IF NOT EXISTS conference_fields (
    id SERIAL PRIMARY KEY,
    name VARCHAR(300) NOT NULL,
    slug VARCHAR(300) UNIQUE
);
ALTER TABLE conferences ADD COLUMN IF NOT EXISTS acronym VARCHAR(50);
ALTER TABLE conferences ADD COLUMN IF NOT EXISTS title_en TEXT;
ALTER TABLE conferences ADD COLUMN IF NOT EXISTS field_id INTEGER;
ALTER TABLE conferences ADD COLUMN IF NOT EXISTS tags TEXT[];
ALTER TABLE conferences ADD COLUMN IF NOT EXISTS notification_date DATE;
ALTER TABLE conferences ADD COLUMN IF NOT EXISTS registration_deadline DATE;
ALTER TABLE conferences ADD COLUMN IF NOT EXISTS venue TEXT;
ALTER TABLE conferences ADD COLUMN IF NOT EXISTS organizer_contact TEXT;
ALTER TABLE conferences ADD COLUMN IF NOT EXISTS cfp_url TEXT;
ALTER TABLE conferences ADD COLUMN IF NOT EXISTS poster_image TEXT;
ALTER TABLE conferences ADD COLUMN IF NOT EXISTS ccf_rank VARCHAR(8);
ALTER TABLE conferences ADD COLUMN IF NOT EXISTS core_rank VARCHAR(8);
ALTER TABLE conferences ADD COLUMN IF NOT EXISTS doi_available BOOLEAN DEFAULT FALSE;
ALTER TABLE conferences ADD COLUMN IF NOT EXISTS source VARCHAR(50);
ALTER TABLE conferences ADD COLUMN IF NOT EXISTS official_url TEXT;
ALTER TABLE conferences ADD COLUMN IF NOT EXISTS source_name VARCHAR(200);
ALTER TABLE conferences ADD COLUMN IF NOT EXISTS source_type VARCHAR(30) DEFAULT 'aggregator';
ALTER TABLE conferences ADD COLUMN IF NOT EXISTS organizer_verified BOOLEAN DEFAULT FALSE;
ALTER TABLE conferences ADD COLUMN IF NOT EXISTS indexing_status VARCHAR(30) DEFAULT 'unverified';
ALTER TABLE conferences ADD COLUMN IF NOT EXISTS indexing_evidence_url TEXT;
ALTER TABLE conferences ADD COLUMN IF NOT EXISTS last_verified_at TIMESTAMP;
ALTER TABLE conferences ADD COLUMN IF NOT EXISTS conference_language VARCHAR(100);
ALTER TABLE conferences ADD COLUMN IF NOT EXISTS paper_language VARCHAR(100);
ALTER TABLE conferences ADD COLUMN IF NOT EXISTS presentation_types TEXT[];
ALTER TABLE conferences ADD COLUMN IF NOT EXISTS audience TEXT[];
ALTER TABLE conferences ADD COLUMN IF NOT EXISTS key_dates JSONB DEFAULT '[]'::jsonb;
ALTER TABLE conferences ADD COLUMN IF NOT EXISTS fees JSONB DEFAULT '[]'::jsonb;
ALTER TABLE conferences ADD COLUMN IF NOT EXISTS travel_grant_status VARCHAR(30) DEFAULT 'unknown';
ALTER TABLE conferences ADD COLUMN IF NOT EXISTS travel_grant_url TEXT;
ALTER TABLE conferences ADD COLUMN IF NOT EXISTS proceedings_name VARCHAR(300);
ALTER TABLE conferences ADD COLUMN IF NOT EXISTS proceedings_status VARCHAR(30) DEFAULT 'unverified';
CREATE INDEX IF NOT EXISTS idx_conf_field_id ON conferences(field_id);
CREATE TABLE IF NOT EXISTS conference_deadline_log (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    conference_id INTEGER NOT NULL REFERENCES conferences(id) ON DELETE CASCADE,
    days_bucket INTEGER NOT NULL,
    sent_at TIMESTAMP DEFAULT NOW(),
    UNIQUE(user_id, conference_id, days_bucket)
);
ALTER TABLE conferences ADD COLUMN IF NOT EXISTS canonical_institution VARCHAR(500);
ALTER TABLE conferences ADD COLUMN IF NOT EXISTS submitted_by INTEGER;
ALTER TABLE conferences ADD COLUMN IF NOT EXISTS moderation_status VARCHAR(20) DEFAULT 'approved';
CREATE INDEX IF NOT EXISTS idx_conf_canonical ON conferences(canonical_institution) WHERE canonical_institution IS NOT NULL;

-- ── blueprints.dissertation._ensure_schema ────────────────────────────────
ALTER TABLE users ADD COLUMN IF NOT EXISTS is_premium BOOLEAN DEFAULT FALSE;
CREATE TABLE IF NOT EXISTS advisor_links (
    id SERIAL PRIMARY KEY,
    student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    advisor_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    status VARCHAR(20) NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'accepted', 'declined', 'removed')),
    invited_by INTEGER REFERENCES users(id),
    invite_message TEXT,
    created_at TIMESTAMP DEFAULT NOW(),
    responded_at TIMESTAMP,
    UNIQUE(student_id, advisor_id),
    CHECK (student_id <> advisor_id)
);
CREATE INDEX IF NOT EXISTS idx_advisor_links_student ON advisor_links(student_id) WHERE status = 'accepted';
CREATE INDEX IF NOT EXISTS idx_advisor_links_advisor ON advisor_links(advisor_id) WHERE status = 'accepted';
CREATE TABLE IF NOT EXISTS diss_projects (
    id SERIAL PRIMARY KEY,
    owner_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title VARCHAR(600) NOT NULL,
    degree_type VARCHAR(30) DEFAULT 'phd'
        CHECK (degree_type IN ('magistr', 'phd', 'dsc')),
    specialty_code VARCHAR(30),
    language VARCHAR(10) DEFAULT 'uz',
    status VARCHAR(30) DEFAULT 'draft'
        CHECK (status IN ('draft', 'in_review', 'revision', 'approved', 'archived')),
    advisor_id INTEGER REFERENCES users(id),
    last_submitted_at TIMESTAMP,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_diss_projects_owner ON diss_projects(owner_id);
CREATE INDEX IF NOT EXISTS idx_diss_projects_advisor ON diss_projects(advisor_id);
CREATE TABLE IF NOT EXISTS dissertation_blocks (
    id SERIAL PRIMARY KEY,
    dissertation_id INTEGER NOT NULL REFERENCES diss_projects(id) ON DELETE CASCADE,
    parent_id INTEGER REFERENCES dissertation_blocks(id) ON DELETE CASCADE,
    title VARCHAR(500) NOT NULL,
    numbering VARCHAR(50),
    sort_order INTEGER NOT NULL DEFAULT 0,
    depth INTEGER NOT NULL DEFAULT 0,
    content TEXT DEFAULT '',
    content_plain TEXT DEFAULT '',
    word_count INTEGER DEFAULT 0,
    review_status VARCHAR(30) DEFAULT 'not_reviewed'
        CHECK (review_status IN ('not_reviewed', 'deficiencies', 'task_assigned', 'approved')),
    review_status_by INTEGER REFERENCES users(id),
    review_status_at TIMESTAMP,
    is_locked_by INTEGER REFERENCES users(id),
    locked_at TIMESTAMP,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW(),
    CHECK (depth >= 0 AND depth <= 3)
);
CREATE INDEX IF NOT EXISTS idx_blocks_dissertation ON dissertation_blocks(dissertation_id, parent_id, sort_order);
ALTER TABLE dissertation_blocks ADD COLUMN IF NOT EXISTS block_type VARCHAR(20) DEFAULT 'chapter';
ALTER TABLE dissertation_blocks ADD COLUMN IF NOT EXISTS word_target INTEGER;
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_constraint
                 WHERE conname = 'dissertation_blocks_block_type_chk') THEN
    ALTER TABLE dissertation_blocks
      ADD CONSTRAINT dissertation_blocks_block_type_chk
      CHECK (block_type IN ('chapter', 'special'));
  END IF;
END $$;
CREATE TABLE IF NOT EXISTS block_versions (
    id SERIAL PRIMARY KEY,
    block_id INTEGER NOT NULL REFERENCES dissertation_blocks(id) ON DELETE CASCADE,
    content TEXT NOT NULL,
    word_count INTEGER DEFAULT 0,
    saved_by INTEGER REFERENCES users(id),
    save_type VARCHAR(20) DEFAULT 'manual'
        CHECK (save_type IN ('manual', 'autosave', 'pre_restore')),
    created_at TIMESTAMP DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_block_versions_block ON block_versions(block_id, created_at DESC);
CREATE TABLE IF NOT EXISTS block_annotations (
    id SERIAL PRIMARY KEY,
    block_id INTEGER NOT NULL REFERENCES dissertation_blocks(id) ON DELETE CASCADE,
    author_id INTEGER NOT NULL REFERENCES users(id),
    annotation_type VARCHAR(20) DEFAULT 'comment'
        CHECK (annotation_type IN ('comment', 'correction', 'task')),
    anchor_text TEXT NOT NULL,
    anchor_prefix VARCHAR(100),
    anchor_suffix VARCHAR(100),
    anchor_offset INTEGER,
    body TEXT NOT NULL,
    status VARCHAR(20) DEFAULT 'open'
        CHECK (status IN ('open', 'resolved', 'orphaned')),
    resolved_by INTEGER REFERENCES users(id),
    resolved_at TIMESTAMP,
    created_at TIMESTAMP DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_annotations_block ON block_annotations(block_id, status);
CREATE TABLE IF NOT EXISTS annotation_replies (
    id SERIAL PRIMARY KEY,
    annotation_id INTEGER NOT NULL REFERENCES block_annotations(id) ON DELETE CASCADE,
    author_id INTEGER NOT NULL REFERENCES users(id),
    body TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_annotation_replies ON annotation_replies(annotation_id);
CREATE TABLE IF NOT EXISTS diss_notifications (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    event_type VARCHAR(40) NOT NULL,
    dissertation_id INTEGER REFERENCES diss_projects(id) ON DELETE CASCADE,
    block_id INTEGER REFERENCES dissertation_blocks(id) ON DELETE CASCADE,
    actor_id INTEGER REFERENCES users(id),
    payload JSONB DEFAULT '{}',
    is_read BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_diss_notif_user ON diss_notifications(user_id, is_read, created_at DESC);
CREATE TABLE IF NOT EXISTS ai_review_requests (
    id SERIAL PRIMARY KEY,
    block_id INTEGER REFERENCES dissertation_blocks(id) ON DELETE CASCADE,
    user_id INTEGER REFERENCES users(id),
    request_type VARCHAR(30),
    status VARCHAR(20) DEFAULT 'pending',
    result JSONB,
    created_at TIMESTAMP DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS advisor_invite_tokens (
    id SERIAL PRIMARY KEY,
    token VARCHAR(64) UNIQUE NOT NULL,
    created_by INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role VARCHAR(15) NOT NULL DEFAULT 'advisor'
        CHECK (role IN ('advisor', 'student', 'collaborator')),
    dissertation_id INTEGER REFERENCES diss_projects(id) ON DELETE CASCADE,
    can_comment BOOLEAN DEFAULT TRUE,
    can_edit BOOLEAN DEFAULT FALSE,
    can_review_status BOOLEAN DEFAULT FALSE,
    expires_at TIMESTAMP DEFAULT (NOW() + INTERVAL '7 days'),
    used_by INTEGER REFERENCES users(id),
    used_at TIMESTAMP,
    created_at TIMESTAMP DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_invite_tokens_token ON advisor_invite_tokens(token);
CREATE TABLE IF NOT EXISTS diss_collaborators (
    id SERIAL PRIMARY KEY,
    dissertation_id INTEGER NOT NULL REFERENCES diss_projects(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    invited_by INTEGER REFERENCES users(id),
    status VARCHAR(20) DEFAULT 'pending'
        CHECK (status IN ('pending', 'accepted', 'declined', 'removed')),
    can_comment BOOLEAN DEFAULT TRUE,
    can_edit BOOLEAN DEFAULT FALSE,
    can_review_status BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT NOW(),
    UNIQUE(dissertation_id, user_id)
);
CREATE INDEX IF NOT EXISTS idx_diss_collab_user ON diss_collaborators(user_id) WHERE status = 'accepted';
CREATE INDEX IF NOT EXISTS idx_diss_collab_diss ON diss_collaborators(dissertation_id);

-- ── blueprints.grants._ensure_schema ──────────────────────────────────────
CREATE TABLE IF NOT EXISTS grants (
    id SERIAL PRIMARY KEY,
    title TEXT NOT NULL,
    description TEXT,
    scientific_codes TEXT,
    country TEXT,
    funding_type VARCHAR(20),
    academic_level VARCHAR(20),
    application_deadline DATE,
    source_url TEXT UNIQUE,
    requirements_json JSONB,
    provider TEXT,
    created_at TIMESTAMP DEFAULT NOW()
);
ALTER TABLE grants ADD COLUMN IF NOT EXISTS title_uz VARCHAR(500);
ALTER TABLE grants ADD COLUMN IF NOT EXISTS slug VARCHAR(200);
ALTER TABLE grants ADD COLUMN IF NOT EXISTS organization VARCHAR(300);
ALTER TABLE grants ADD COLUMN IF NOT EXISTS country_flag VARCHAR(10);
ALTER TABLE grants ADD COLUMN IF NOT EXISTS academic_levels TEXT[] DEFAULT '{}';
ALTER TABLE grants ADD COLUMN IF NOT EXISTS scientific_fields TEXT[] DEFAULT '{}';
ALTER TABLE grants ADD COLUMN IF NOT EXISTS requirements TEXT;
ALTER TABLE grants ADD COLUMN IF NOT EXISTS benefits TEXT;
ALTER TABLE grants ADD COLUMN IF NOT EXISTS documents_checklist JSONB DEFAULT '[]';
ALTER TABLE grants ADD COLUMN IF NOT EXISTS application_tips TEXT;
ALTER TABLE grants ADD COLUMN IF NOT EXISTS start_date DATE;
ALTER TABLE grants ADD COLUMN IF NOT EXISTS stipend_amount VARCHAR(200);
ALTER TABLE grants ADD COLUMN IF NOT EXISTS duration VARCHAR(200);
ALTER TABLE grants ADD COLUMN IF NOT EXISTS language_requirements VARCHAR(300);
ALTER TABLE grants ADD COLUMN IF NOT EXISTS source_id VARCHAR(200);
ALTER TABLE grants ADD COLUMN IF NOT EXISTS cover_image_url VARCHAR(500);
ALTER TABLE grants ADD COLUMN IF NOT EXISTS tags TEXT[] DEFAULT '{}';
ALTER TABLE grants ADD COLUMN IF NOT EXISTS view_count INTEGER DEFAULT 0;
ALTER TABLE grants ADD COLUMN IF NOT EXISTS is_active BOOLEAN DEFAULT TRUE;
ALTER TABLE grants ADD COLUMN IF NOT EXISTS is_featured BOOLEAN DEFAULT FALSE;
ALTER TABLE grants ADD COLUMN IF NOT EXISTS created_by INTEGER;
ALTER TABLE grants ADD COLUMN IF NOT EXISTS updated_at TIMESTAMP DEFAULT NOW();
CREATE UNIQUE INDEX IF NOT EXISTS uq_grants_slug ON grants(slug) WHERE slug IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS uq_grants_source_id ON grants(source_id) WHERE source_id IS NOT NULL;
CREATE TABLE IF NOT EXISTS user_grant_tracking (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL,
    grant_id INTEGER NOT NULL REFERENCES grants(id) ON DELETE CASCADE,
    status VARCHAR(30) DEFAULT 'interested'
        CHECK (status IN ('interested', 'preparing', 'documents_ready',
                          'applied', 'accepted', 'rejected')),
    notes TEXT,
    tracked_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW(),
    UNIQUE(user_id, grant_id)
);
CREATE INDEX IF NOT EXISTS idx_user_grant_tracking_user ON user_grant_tracking(user_id);
CREATE TABLE IF NOT EXISTS grant_success_stories (
    id SERIAL PRIMARY KEY,
    grant_id INTEGER NOT NULL REFERENCES grants(id) ON DELETE CASCADE,
    user_id INTEGER,
    year INTEGER,
    university_name VARCHAR(300),
    country VARCHAR(100),
    testimonial TEXT,
    is_anonymous BOOLEAN DEFAULT FALSE,
    is_approved BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_success_stories_grant ON grant_success_stories(grant_id);
CREATE INDEX IF NOT EXISTS idx_grants_deadline_active ON grants(application_deadline) WHERE is_active = TRUE;
CREATE INDEX IF NOT EXISTS idx_grants_country ON grants(country);
CREATE INDEX IF NOT EXISTS idx_grants_levels ON grants USING GIN(academic_levels);
CREATE INDEX IF NOT EXISTS idx_grants_fields ON grants USING GIN(scientific_fields);
CREATE INDEX IF NOT EXISTS idx_grants_tags ON grants USING GIN(tags);
CREATE INDEX IF NOT EXISTS idx_trgm_grants_title ON grants USING gin (lower(title) gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_trgm_grants_org ON grants USING gin (lower(COALESCE(organization, provider, '')) gin_trgm_ops);

-- ── blueprints.kafedra._ensure_schema ─────────────────────────────────────
CREATE TABLE IF NOT EXISTS generated_documents (
    id UUID PRIMARY KEY,
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    document_type VARCHAR(50) NOT NULL,
    fan_nomi VARCHAR(255) NOT NULL,
    input_data JSONB NOT NULL,
    generated_content JSONB,
    docx_path VARCHAR(500),
    status VARCHAR(20) DEFAULT 'pending',
    error_message TEXT,
    is_paid BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT NOW(),
    completed_at TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_generated_docs_user ON generated_documents(user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_generated_docs_type ON generated_documents(document_type);

-- ── blueprints.maqolalar._ensure_schema ───────────────────────────────────
CREATE TABLE IF NOT EXISTS user_article_bookmarks (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL,
    openalex_id VARCHAR(50) NOT NULL,
    title VARCHAR(600),
    authors TEXT,
    journal VARCHAR(300),
    year INTEGER,
    doi VARCHAR(200),
    oa_url VARCHAR(500),
    saved_at TIMESTAMP DEFAULT NOW(),
    UNIQUE(user_id, openalex_id)
);
CREATE INDEX IF NOT EXISTS idx_article_bm_user ON user_article_bookmarks(user_id, saved_at DESC);
CREATE TABLE IF NOT EXISTS article_search_log (
    id SERIAL PRIMARY KEY,
    user_id INTEGER,
    query VARCHAR(300),
    total_results INTEGER,
    uzbekistan_results INTEGER,
    gap_score FLOAT,
    searched_at TIMESTAMP DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_article_log_user ON article_search_log(user_id, searched_at);

-- ── blueprints.messages._ensure_schema ────────────────────────────────────
CREATE TABLE IF NOT EXISTS conversations (
    id SERIAL PRIMARY KEY,
    conversation_type VARCHAR(20) DEFAULT 'direct'
        CHECK (conversation_type IN ('direct', 'dissertation')),
    dissertation_id INTEGER REFERENCES diss_projects(id) ON DELETE SET NULL,
    created_at TIMESTAMP DEFAULT NOW(),
    last_message_at TIMESTAMP DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS conversation_participants (
    conversation_id INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    last_read_at TIMESTAMP DEFAULT NOW(),
    is_muted BOOLEAN DEFAULT FALSE,
    PRIMARY KEY (conversation_id, user_id)
);
CREATE INDEX IF NOT EXISTS idx_conv_participants_user ON conversation_participants(user_id);
CREATE TABLE IF NOT EXISTS messages (
    id SERIAL PRIMARY KEY,
    conversation_id INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    sender_id INTEGER NOT NULL REFERENCES users(id),
    body TEXT,
    attachment_url VARCHAR(600),
    attachment_name VARCHAR(300),
    attachment_type VARCHAR(50),
    attachment_size INTEGER,
    is_deleted BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT NOW(),
    CHECK (body IS NOT NULL OR attachment_url IS NOT NULL)
);
CREATE INDEX IF NOT EXISTS idx_messages_conversation ON messages(conversation_id, created_at DESC);

-- ── blueprints.notifications._ensure_schema ───────────────────────────────
CREATE TABLE IF NOT EXISTS admin_notifications (
    id SERIAL PRIMARY KEY,
    title TEXT,
    message TEXT NOT NULL,
    level VARCHAR(20) DEFAULT 'info',
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT NOW(),
    expires_at TIMESTAMP
);
CREATE TABLE IF NOT EXISTS broadcast_reads (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL,
    notification_id INTEGER NOT NULL REFERENCES admin_notifications(id) ON DELETE CASCADE,
    read_at TIMESTAMP DEFAULT NOW(),
    UNIQUE (user_id, notification_id)
);
CREATE INDEX IF NOT EXISTS idx_broadcast_reads_user ON broadcast_reads(user_id);
CREATE TABLE IF NOT EXISTS user_alerts (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL,
    title TEXT,
    message TEXT NOT NULL,
    level VARCHAR(20) DEFAULT 'warning',
    is_read BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_user_alerts_user ON user_alerts(user_id, is_read);

-- ── blueprints.notifications._ensure_prefs_schema ─────────────────────────
CREATE TABLE IF NOT EXISTS notification_prefs (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL,
    pref_key VARCHAR(100) NOT NULL,
    is_enabled BOOLEAN DEFAULT TRUE,
    updated_at TIMESTAMP DEFAULT NOW(),
    UNIQUE(user_id, pref_key)
);
CREATE INDEX IF NOT EXISTS idx_notification_prefs_user ON notification_prefs(user_id);

-- ── blueprints.olimlar_catalog._ensure_schema ─────────────────────────────
CREATE TABLE IF NOT EXISTS scholar_follows (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    scholar_name VARCHAR(300) NOT NULL,
    created_at TIMESTAMP DEFAULT NOW(),
    UNIQUE(user_id, scholar_name)
);
CREATE INDEX IF NOT EXISTS idx_scholar_follows_name ON scholar_follows(LOWER(scholar_name));
ALTER TABLE users ADD COLUMN IF NOT EXISTS google_scholar_url VARCHAR(500);

-- ── blueprints.payments._ensure_schema ────────────────────────────────────
CREATE TABLE IF NOT EXISTS payments (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    product_code VARCHAR(40) NOT NULL,
    amount INTEGER NOT NULL,
    currency VARCHAR(3) DEFAULT 'UZS',
    status VARCHAR(20) NOT NULL DEFAULT 'created'
        CHECK (status IN ('created','pending','paid','failed','cancelled','refunded')),
    provider VARCHAR(20) DEFAULT 'atmos',
    provider_transaction_id VARCHAR(100),
    idempotency_key VARCHAR(64) UNIQUE NOT NULL,
    paid_at TIMESTAMP,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW(),
    meta JSONB DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_payments_user ON payments(user_id, status);
CREATE INDEX IF NOT EXISTS idx_payments_provider_tx ON payments(provider_transaction_id);
CREATE TABLE IF NOT EXISTS user_entitlements (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    entitlement VARCHAR(40) NOT NULL,
    credits_remaining INTEGER,
    valid_until TIMESTAMP,
    source_payment_id INTEGER REFERENCES payments(id),
    created_at TIMESTAMP DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_entitlements_user ON user_entitlements(user_id, entitlement);
CREATE TABLE IF NOT EXISTS payments_log (
    id SERIAL PRIMARY KEY,
    payment_id INTEGER,
    provider_transaction_id VARCHAR(100),
    event VARCHAR(40),
    raw TEXT,
    ip VARCHAR(64),
    created_at TIMESTAMP DEFAULT NOW()
);

-- ── blueprints.ranking._ensure_schema ─────────────────────────────────────
CREATE TABLE IF NOT EXISTS h_index_snapshots (
    id SERIAL PRIMARY KEY,
    snapshot_date DATE NOT NULL,
    source TEXT DEFAULT 'uz.h-index.com',
    notes TEXT,
    created_at TIMESTAMP DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS h_index_scholars (
    id SERIAL PRIMARY KEY,
    snapshot_id INTEGER REFERENCES h_index_snapshots(id) ON DELETE CASCADE,
    rank INTEGER,
    scholar_name TEXT NOT NULL,
    scholar_name_cyrillic TEXT,
    institution TEXT,
    h_scopus INTEGER,
    h_wos INTEGER,
    h_scholar INTEGER,
    orcid TEXT,
    olim_match TEXT,
    UNIQUE (snapshot_id, scholar_name)
);
CREATE TABLE IF NOT EXISTS h_index_institutions (
    id SERIAL PRIMARY KEY,
    snapshot_id INTEGER REFERENCES h_index_snapshots(id) ON DELETE CASCADE,
    rank INTEGER,
    institution_name TEXT NOT NULL,
    category TEXT,
    h_scopus INTEGER,
    h_wos INTEGER,
    h_scholar INTEGER,
    national_h_index INTEGER,
    university_match TEXT,
    UNIQUE (snapshot_id, institution_name)
);
CREATE INDEX IF NOT EXISTS idx_hidx_sch_snap ON h_index_scholars(snapshot_id);
CREATE INDEX IF NOT EXISTS idx_hidx_sch_match ON h_index_scholars(LOWER(olim_match));
CREATE INDEX IF NOT EXISTS idx_hidx_inst_snap ON h_index_institutions(snapshot_id);

-- ── blueprints.reminders._ensure_schema ───────────────────────────────────
CREATE TABLE IF NOT EXISTS smart_reminders (
    id SERIAL PRIMARY KEY,
    title VARCHAR(500) NOT NULL,
    description TEXT,
    reminder_type VARCHAR(50) NOT NULL,
    deadline_date DATE,
    reminder_days_before INTEGER[] DEFAULT '{7, 3, 1}',
    target_degrees VARCHAR[] DEFAULT '{}',
    target_specializations VARCHAR[] DEFAULT '{}',
    target_regions VARCHAR[] DEFAULT '{}',
    url VARCHAR(500),
    is_active BOOLEAN DEFAULT TRUE,
    created_by INTEGER,
    created_at TIMESTAMP DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_smart_reminders_deadline ON smart_reminders(deadline_date) WHERE is_active = TRUE;
CREATE TABLE IF NOT EXISTS reminder_sends (
    id SERIAL PRIMARY KEY,
    reminder_id INTEGER NOT NULL REFERENCES smart_reminders(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL,
    days_before INTEGER NOT NULL DEFAULT -1,
    sent_at TIMESTAMP DEFAULT NOW(),
    channel VARCHAR(20) DEFAULT 'site',
    is_read BOOLEAN DEFAULT FALSE,
    UNIQUE (reminder_id, user_id, channel, days_before)
);
CREATE INDEX IF NOT EXISTS idx_reminder_sends_reminder ON reminder_sends(reminder_id);
ALTER TABLE smart_reminders ADD COLUMN IF NOT EXISTS send_channel VARCHAR(20) DEFAULT 'both';

-- ── blueprints.roadmap._ensure_schema ─────────────────────────────────────
CREATE TABLE IF NOT EXISTS roadmap_plans (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    degree_type VARCHAR(30) NOT NULL DEFAULT 'phd'
        CHECK (degree_type IN ('magistr', 'phd', 'dsc')),
    field_name VARCHAR(300),
    specialty_code VARCHAR(30),
    title VARCHAR(600),
    start_date DATE,
    target_defense_date DATE,
    diss_project_id INTEGER REFERENCES diss_projects(id) ON DELETE SET NULL,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_roadmap_plans_active
ON roadmap_plans(user_id) WHERE is_active;
CREATE TABLE IF NOT EXISTS roadmap_publications (
    id SERIAL PRIMARY KEY,
    plan_id INTEGER NOT NULL REFERENCES roadmap_plans(id) ON DELETE CASCADE,
    pub_type VARCHAR(30) NOT NULL DEFAULT 'maqola_milliy'
        CHECK (pub_type IN ('maqola_milliy', 'maqola_xalqaro', 'konferensiya')),
    title VARCHAR(600) NOT NULL,
    venue VARCHAR(500),
    status VARCHAR(20) NOT NULL DEFAULT 'reja'
        CHECK (status IN ('reja', 'yuborilgan', 'qabul', 'chop_etilgan')),
    year INTEGER,
    url VARCHAR(600),
    created_at TIMESTAMP DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_roadmap_pubs_plan ON roadmap_publications(plan_id);
CREATE TABLE IF NOT EXISTS roadmap_meetings (
    id SERIAL PRIMARY KEY,
    plan_id INTEGER NOT NULL REFERENCES roadmap_plans(id) ON DELETE CASCADE,
    title VARCHAR(500) NOT NULL,
    meeting_date DATE,
    notes TEXT,
    is_done BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_roadmap_meet_plan ON roadmap_meetings(plan_id);
CREATE TABLE IF NOT EXISTS roadmap_conferences (
    id SERIAL PRIMARY KEY,
    plan_id INTEGER NOT NULL REFERENCES roadmap_plans(id) ON DELETE CASCADE,
    name VARCHAR(500) NOT NULL,
    location VARCHAR(300),
    event_date DATE,
    deadline DATE,
    url VARCHAR(600),
    status VARCHAR(20) NOT NULL DEFAULT 'reja'
        CHECK (status IN ('reja', 'yuborilgan', 'qabul', 'qatnashgan')),
    created_at TIMESTAMP DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_roadmap_conf_plan ON roadmap_conferences(plan_id);
ALTER TABLE roadmap_conferences ADD COLUMN IF NOT EXISTS source_conference_id INTEGER;
CREATE TABLE IF NOT EXISTS roadmap_milestones (
    id SERIAL PRIMARY KEY,
    plan_id INTEGER NOT NULL REFERENCES roadmap_plans(id) ON DELETE CASCADE,
    phase_key VARCHAR(30) NOT NULL,
    due_date DATE,
    is_done BOOLEAN DEFAULT FALSE,
    UNIQUE(plan_id, phase_key)
);

-- ── blueprints.saved._ensure_schema ───────────────────────────────────────
CREATE TABLE IF NOT EXISTS user_bookmarks (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL,
    dissertation_id INTEGER NOT NULL REFERENCES dissertations(id) ON DELETE CASCADE,
    created_at TIMESTAMP DEFAULT NOW(),
    UNIQUE(user_id, dissertation_id)
);
ALTER TABLE user_bookmarks ADD COLUMN IF NOT EXISTS notes TEXT;
CREATE INDEX IF NOT EXISTS idx_user_bookmarks_user ON user_bookmarks(user_id, created_at DESC);

-- ── blueprints.subscriptions._ensure_schema ───────────────────────────────
CREATE TABLE IF NOT EXISTS specialty_subscriptions (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    ixtisoslik VARCHAR(30) NOT NULL,
    ixtisoslik_nomi VARCHAR(300),
    notify_site BOOLEAN DEFAULT TRUE,
    notify_telegram BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT NOW(),
    UNIQUE(user_id, ixtisoslik)
);
CREATE INDEX IF NOT EXISTS idx_spec_subs_user ON specialty_subscriptions(user_id);
CREATE TABLE IF NOT EXISTS specialty_notifications_log (
    id SERIAL PRIMARY KEY,
    subscription_id INTEGER REFERENCES specialty_subscriptions(id) ON DELETE CASCADE,
    dissertation_id INTEGER REFERENCES dissertations(id),
    sent_via VARCHAR(20) DEFAULT 'site',
    sent_at TIMESTAMP DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_spec_notif_log_sub ON specialty_notifications_log(subscription_id, dissertation_id);
ALTER TABLE users ADD COLUMN IF NOT EXISTS telegram_chat_id BIGINT;

-- ── blueprints.topic_analysis._ensure_schema ──────────────────────────────
CREATE TABLE IF NOT EXISTS topic_analysis_log (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL,
    topic TEXT NOT NULL,
    result_summary TEXT,
    similar_count INTEGER DEFAULT 0,
    created_at TIMESTAMP DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_topic_log_user ON topic_analysis_log(user_id);
CREATE INDEX IF NOT EXISTS idx_topic_log_time ON topic_analysis_log(created_at);

-- ── blueprints.univer._ensure_schema ──────────────────────────────────────
CREATE TABLE IF NOT EXISTS university_staff (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    canonical_institution VARCHAR(500) NOT NULL,
    role VARCHAR(30) NOT NULL DEFAULT 'staff'
        CHECK (role IN ('owner', 'staff', 'viewer')),
    title VARCHAR(200),
    invited_by INTEGER REFERENCES users(id),
    status VARCHAR(20) DEFAULT 'active'
        CHECK (status IN ('active', 'suspended')),
    created_at TIMESTAMP DEFAULT NOW(),
    UNIQUE(user_id, canonical_institution)
);
CREATE INDEX IF NOT EXISTS idx_university_staff_user ON university_staff(user_id) WHERE status = 'active';
CREATE INDEX IF NOT EXISTS idx_university_staff_inst ON university_staff(canonical_institution);
CREATE TABLE IF NOT EXISTS university_licenses (
    id SERIAL PRIMARY KEY,
    canonical_institution VARCHAR(500) UNIQUE NOT NULL,
    plan VARCHAR(20) DEFAULT 'pilot'
        CHECK (plan IN ('pilot', 'standard', 'premium')),
    valid_until DATE,
    max_staff INTEGER DEFAULT 5,
    created_at TIMESTAMP DEFAULT NOW(),
    notes TEXT
);
CREATE TABLE IF NOT EXISTS university_invite_tokens (
    id SERIAL PRIMARY KEY,
    token VARCHAR(64) UNIQUE NOT NULL,
    license_id INTEGER NOT NULL
        REFERENCES university_licenses(id) ON DELETE CASCADE,
    created_by INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at TIMESTAMP DEFAULT (NOW() + INTERVAL '7 days'),
    used_by INTEGER REFERENCES users(id),
    used_at TIMESTAMP,
    created_at TIMESTAMP DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_university_invite_token ON university_invite_tokens(token);
ALTER TABLE users ADD COLUMN IF NOT EXISTS hide_from_university BOOLEAN DEFAULT FALSE;
ALTER TABLE journals ADD COLUMN IF NOT EXISTS canonical_institution VARCHAR(500);
ALTER TABLE journals ADD COLUMN IF NOT EXISTS submitted_by INTEGER;
ALTER TABLE journals ADD COLUMN IF NOT EXISTS moderation_status VARCHAR(20) DEFAULT 'approved';
ALTER TABLE university_invite_tokens ADD COLUMN IF NOT EXISTS role VARCHAR(30) DEFAULT 'staff';
ALTER TABLE university_invite_tokens ADD COLUMN IF NOT EXISTS email VARCHAR(255);
CREATE TABLE IF NOT EXISTS university_doctorant_links (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    canonical_institution VARCHAR(500) NOT NULL,
    invited_by INTEGER REFERENCES users(id),
    created_at TIMESTAMP DEFAULT NOW(),
    UNIQUE(user_id, canonical_institution)
);
ALTER TABLE university_staff ADD COLUMN IF NOT EXISTS digest_enabled BOOLEAN DEFAULT TRUE;
CREATE TABLE IF NOT EXISTS university_digest_log (
    id SERIAL PRIMARY KEY,
    canonical_institution VARCHAR(500) NOT NULL,
    digest_date DATE NOT NULL DEFAULT CURRENT_DATE,
    events_count INTEGER DEFAULT 0,
    sent_at TIMESTAMP DEFAULT NOW(),
    UNIQUE(canonical_institution, digest_date)
);
CREATE TABLE IF NOT EXISTS university_public_profiles (
    id SERIAL PRIMARY KEY,
    canonical_institution VARCHAR(500) UNIQUE NOT NULL,
    description TEXT,
    website VARCHAR(500),
    logo_url VARCHAR(500),
    contact_email VARCHAR(255),
    updated_by INTEGER REFERENCES users(id),
    updated_at TIMESTAMP DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS university_audit_log (
    id SERIAL PRIMARY KEY,
    canonical_institution VARCHAR(500) NOT NULL,
    user_id INTEGER REFERENCES users(id),
    action VARCHAR(200) NOT NULL,
    created_at TIMESTAMP DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_univ_audit ON university_audit_log(canonical_institution, created_at DESC);

-- ── blueprints.xarita._ensure_schema ──────────────────────────────────────
ALTER TABLE olim_profiles ADD COLUMN IF NOT EXISTS supervisor_preference VARCHAR(200);

-- ── cabinet._ensure_user_type_column ──────────────────────────────────────
ALTER TABLE cabinet_users ADD COLUMN IF NOT EXISTS user_type VARCHAR(20) DEFAULT 'unknown';
CREATE INDEX IF NOT EXISTS idx_cabinet_users_type ON cabinet_users(user_type);

-- ── data._ensure_dashboard_schema ─────────────────────────────────────────
CREATE INDEX IF NOT EXISTS idx_dissertations_fan_tarmoqi ON dissertations(fan_tarmoqi);

-- ── services.article_discovery.saved_queries.ensure_schema ────────────────
CREATE TABLE IF NOT EXISTS article_discovery_saved_queries (
    id              SERIAL PRIMARY KEY,
    name            VARCHAR(120) NOT NULL,
    created_by      INTEGER      NOT NULL,
    keyword         VARCHAR(300) NOT NULL,
    from_date       DATE         NOT NULL,
    to_date         DATE         NOT NULL,
    oak_field_id    INTEGER      REFERENCES scientific_fields(id) ON DELETE SET NULL,
    providers       JSONB        NOT NULL DEFAULT '["openalex", "crossref"]'::jsonb,
    result_limit    INTEGER      NOT NULL DEFAULT 50,
    is_active       BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMP    NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMP    NOT NULL DEFAULT NOW(),
    last_used_at    TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_article_discovery_saved_queries_created_by ON article_discovery_saved_queries (created_by, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_article_discovery_saved_queries_active ON article_discovery_saved_queries (is_active, created_at DESC) WHERE is_active;
CREATE INDEX IF NOT EXISTS idx_article_discovery_saved_queries_oak_field ON article_discovery_saved_queries (oak_field_id) WHERE oak_field_id IS NOT NULL;
ALTER TABLE article_discovery_saved_queries
ADD COLUMN IF NOT EXISTS schedule_enabled        BOOLEAN   NOT NULL DEFAULT FALSE,
ADD COLUMN IF NOT EXISTS schedule_frequency       VARCHAR(16),
ADD COLUMN IF NOT EXISTS next_run_at              TIMESTAMP,
ADD COLUMN IF NOT EXISTS last_scheduled_run_at     TIMESTAMP,
ADD COLUMN IF NOT EXISTS last_run_status           VARCHAR(24),
ADD COLUMN IF NOT EXISTS last_run_error            TEXT,
ADD COLUMN IF NOT EXISTS scheduled_updated_at      TIMESTAMP;
CREATE INDEX IF NOT EXISTS idx_article_discovery_saved_queries_due ON article_discovery_saved_queries (next_run_at) WHERE schedule_enabled AND is_active;

-- ── services.article_import.persistence.ensure_schema ─────────────────────
CREATE TABLE IF NOT EXISTS article_import_batches (
    id                  SERIAL PRIMARY KEY,
    created_by          INTEGER      NOT NULL,
    source_type         VARCHAR(16)  NOT NULL DEFAULT 'doi_list',
    original_filename   TEXT,
    status              VARCHAR(24)  NOT NULL DEFAULT 'draft',
    total_items         INTEGER      NOT NULL DEFAULT 0,
    pending_count       INTEGER      NOT NULL DEFAULT 0,
    processing_count    INTEGER      NOT NULL DEFAULT 0,
    review_count        INTEGER      NOT NULL DEFAULT 0,
    approved_count      INTEGER      NOT NULL DEFAULT 0,
    rejected_count      INTEGER      NOT NULL DEFAULT 0,
    failed_count        INTEGER      NOT NULL DEFAULT 0,
    duplicate_count     INTEGER      NOT NULL DEFAULT 0,
    skipped_count       INTEGER      NOT NULL DEFAULT 0,
    cancel_requested    BOOLEAN      NOT NULL DEFAULT FALSE,
    created_at          TIMESTAMP    NOT NULL DEFAULT NOW(),
    started_at          TIMESTAMP,
    completed_at        TIMESTAMP,
    updated_at          TIMESTAMP    NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_article_import_batches_created_by ON article_import_batches (created_by, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_article_import_batches_status ON article_import_batches (status);
CREATE INDEX IF NOT EXISTS idx_article_import_batches_created_at ON article_import_batches (created_at DESC);
CREATE TABLE IF NOT EXISTS article_import_items (
    id                     SERIAL PRIMARY KEY,
    batch_id               INTEGER      NOT NULL REFERENCES article_import_batches(id) ON DELETE CASCADE,
    row_number             INTEGER      NOT NULL,
    raw_input               TEXT         NOT NULL,
    normalized_doi          VARCHAR(255),
    status                  VARCHAR(24)  NOT NULL DEFAULT 'pending',
    duplicate_of_item_id    INTEGER      REFERENCES article_import_items(id) ON DELETE SET NULL,
    existing_article_id     INTEGER      REFERENCES scientific_articles(id) ON DELETE SET NULL,
    created_article_id      INTEGER      REFERENCES scientific_articles(id) ON DELETE SET NULL,
    metadata_candidate      JSONB,
    provider_status_summary JSONB,
    conflicts                JSONB,
    warnings                 JSONB,
    is_retracted             BOOLEAN      NOT NULL DEFAULT FALSE,
    oa_status                VARCHAR(24),
    candidate_pdf_url        TEXT,
    attempt_count            INTEGER      NOT NULL DEFAULT 0,
    last_error_code          VARCHAR(64),
    last_error_message       TEXT,
    created_at               TIMESTAMP    NOT NULL DEFAULT NOW(),
    started_at               TIMESTAMP,
    processed_at             TIMESTAMP,
    reviewed_at              TIMESTAMP,
    reviewed_by              INTEGER
);
CREATE INDEX IF NOT EXISTS idx_article_import_items_batch ON article_import_items (batch_id, row_number);
CREATE INDEX IF NOT EXISTS idx_article_import_items_doi ON article_import_items (normalized_doi);
CREATE INDEX IF NOT EXISTS idx_article_import_items_status ON article_import_items (status);
CREATE INDEX IF NOT EXISTS idx_article_import_items_created_at ON article_import_items (created_at DESC);
CREATE INDEX IF NOT EXISTS idx_article_import_items_existing_article ON article_import_items (existing_article_id) WHERE existing_article_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_article_import_items_created_article ON article_import_items (created_article_id) WHERE created_article_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_article_import_items_batch_status ON article_import_items (batch_id, status, row_number);
ALTER TABLE article_import_batches
ADD COLUMN IF NOT EXISTS source_provider      VARCHAR(24),
ADD COLUMN IF NOT EXISTS source_query         JSONB,
ADD COLUMN IF NOT EXISTS source_oak_field_id  INTEGER
    REFERENCES scientific_fields(id) ON DELETE SET NULL,
ADD COLUMN IF NOT EXISTS source_result_count  INTEGER,
ADD COLUMN IF NOT EXISTS excluded_no_doi_count INTEGER;
CREATE INDEX IF NOT EXISTS idx_article_import_batches_source_oak_field ON article_import_batches (source_oak_field_id) WHERE source_oak_field_id IS NOT NULL;
ALTER TABLE article_import_items ADD COLUMN IF NOT EXISTS external_source_id VARCHAR(64);
CREATE INDEX IF NOT EXISTS idx_article_import_items_external_source ON article_import_items (external_source_id) WHERE external_source_id IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS uq_article_import_items_active_doi
ON article_import_items (normalized_doi)
WHERE normalized_doi IS NOT NULL AND status IN (
    'pending', 'processing', 'ready_for_review', 'partial_metadata',
    'retracted', 'provider_failed', 'failed', 'metadata_not_found'
);
ALTER TABLE article_import_batches ADD COLUMN IF NOT EXISTS source_request_id VARCHAR(64);
CREATE UNIQUE INDEX IF NOT EXISTS uq_article_import_batches_discovery_request
ON article_import_batches (source_request_id)
WHERE source_type = 'discovery' AND source_request_id IS NOT NULL;

-- ── services.article_sync.persistence.ensure_schema ───────────────────────
CREATE TABLE IF NOT EXISTS article_metadata_syncs (
    id                          SERIAL PRIMARY KEY,
    article_id                  INTEGER      NOT NULL REFERENCES scientific_articles(id) ON DELETE CASCADE,
    status                      VARCHAR(24)  NOT NULL DEFAULT 'checked',
    checked_at                  TIMESTAMP    NOT NULL DEFAULT NOW(),
    checked_by                  INTEGER,
    provider_summary            JSONB,
    diff_summary                JSONB,
    change_count                INTEGER      NOT NULL DEFAULT 0,
    safe_change_count           INTEGER      NOT NULL DEFAULT 0,
    review_change_count         INTEGER      NOT NULL DEFAULT 0,
    critical_change_count       INTEGER      NOT NULL DEFAULT 0,
    article_updated_at_snapshot TIMESTAMP,
    applied_at                  TIMESTAMP,
    applied_by                  INTEGER,
    applied_fields               JSONB,
    actor_type                  VARCHAR(16)  NOT NULL DEFAULT 'admin',
    dismissed_at                TIMESTAMP,
    dismissed_by                INTEGER,
    dismissed_reason            TEXT,
    has_retraction_change       BOOLEAN      NOT NULL DEFAULT FALSE,
    has_citation_change         BOOLEAN      NOT NULL DEFAULT FALSE,
    has_author_change           BOOLEAN      NOT NULL DEFAULT FALSE,
    has_provider_issue          BOOLEAN      NOT NULL DEFAULT FALSE,
    created_at                  TIMESTAMP    NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_article_metadata_syncs_article ON article_metadata_syncs (article_id, checked_at DESC);
CREATE INDEX IF NOT EXISTS idx_article_metadata_syncs_status ON article_metadata_syncs (status);
CREATE INDEX IF NOT EXISTS idx_article_metadata_syncs_checked_by ON article_metadata_syncs (checked_by);
CREATE INDEX IF NOT EXISTS idx_article_metadata_syncs_actor_type ON article_metadata_syncs (actor_type);
CREATE INDEX IF NOT EXISTS idx_article_metadata_syncs_critical ON article_metadata_syncs (checked_at DESC) WHERE critical_change_count > 0;

-- ── services.article_sync.scheduler_persistence.ensure_schema ─────────────
CREATE TABLE IF NOT EXISTS article_metadata_sync_runs (
    id                  SERIAL PRIMARY KEY,
    started_at          TIMESTAMP    NOT NULL DEFAULT NOW(),
    finished_at         TIMESTAMP,
    status              VARCHAR(24)  NOT NULL DEFAULT 'running',
    trigger_type        VARCHAR(16)  NOT NULL DEFAULT 'manual_cli',
    total_selected      INTEGER      NOT NULL DEFAULT 0,
    processed_count     INTEGER      NOT NULL DEFAULT 0,
    success_count       INTEGER      NOT NULL DEFAULT 0,
    partial_count       INTEGER      NOT NULL DEFAULT 0,
    failed_count        INTEGER      NOT NULL DEFAULT 0,
    skipped_count       INTEGER      NOT NULL DEFAULT 0,
    created_at          TIMESTAMP    NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_article_metadata_sync_runs_started ON article_metadata_sync_runs (started_at DESC);
CREATE INDEX IF NOT EXISTS idx_article_metadata_sync_runs_status ON article_metadata_sync_runs (status);

-- ── upload._ensure_extra_columns ──────────────────────────────────────────
ALTER TABLE dissertations ADD COLUMN IF NOT EXISTS oak_id TEXT UNIQUE;

-- ── app._run_startup_migrations ───────────────────────────────────────────
CREATE INDEX IF NOT EXISTS idx_dissertations_oak_id ON dissertations(oak_id);

-- ── blueprints.conferences._ensure_schema ─────────────────────────────────
CREATE TABLE IF NOT EXISTS conference_notifications_log (
    id SERIAL PRIMARY KEY,
    subscription_id INTEGER REFERENCES specialty_subscriptions(id) ON DELETE CASCADE,
    conference_id INTEGER REFERENCES conferences(id) ON DELETE CASCADE,
    sent_via VARCHAR(20) DEFAULT 'site',
    sent_at TIMESTAMP DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_conf_notif_log ON conference_notifications_log(subscription_id, conference_id);

-- ── services.article_discovery.scheduler_persistence.ensure_schema ────────
CREATE TABLE IF NOT EXISTS article_discovery_runs (
    id                SERIAL PRIMARY KEY,
    saved_query_id    INTEGER      NOT NULL
        REFERENCES article_discovery_saved_queries(id) ON DELETE CASCADE,
    trigger_type      VARCHAR(16)  NOT NULL DEFAULT 'manual',
    status            VARCHAR(24)  NOT NULL DEFAULT 'running',
    started_at        TIMESTAMP    NOT NULL DEFAULT NOW(),
    finished_at       TIMESTAMP,
    providers         JSONB,
    found_count       INTEGER      NOT NULL DEFAULT 0,
    new_count         INTEGER      NOT NULL DEFAULT 0,
    queued_count      INTEGER      NOT NULL DEFAULT 0,
    duplicate_count   INTEGER      NOT NULL DEFAULT 0,
    no_doi_count      INTEGER      NOT NULL DEFAULT 0,
    error_summary     TEXT,
    import_batch_id   INTEGER
        REFERENCES article_import_batches(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_article_discovery_runs_saved_query ON article_discovery_runs (saved_query_id, started_at DESC);
CREATE INDEX IF NOT EXISTS idx_article_discovery_runs_started ON article_discovery_runs (started_at DESC);
CREATE INDEX IF NOT EXISTS idx_article_discovery_runs_status ON article_discovery_runs (status);
