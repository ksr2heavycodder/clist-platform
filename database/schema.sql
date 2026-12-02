-- ============================================================
-- CList – MySQL Database Schema (DDL)
-- ============================================================
-- File: database/schema.sql
-- Purpose: Reference schema for manual setup or review.
--          In production, use Alembic migrations instead.
--
-- Run with:
--   mysql -u root -p < database/schema.sql
-- ============================================================

-- Create database if not exists
CREATE DATABASE IF NOT EXISTS clist_db
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE clist_db;

-- ============================================================
-- TABLE: users
-- ============================================================
-- Stores registered CList users.
-- password_hash: bcrypt hashed. NEVER store plain text passwords.
-- ============================================================
CREATE TABLE IF NOT EXISTS users (
    id              INT          NOT NULL AUTO_INCREMENT,
    username        VARCHAR(50)  NOT NULL,
    email           VARCHAR(255) NOT NULL,
    password_hash   VARCHAR(255) NOT NULL,
    full_name       VARCHAR(100) NULL,
    avatar_url      TEXT         NULL,
    bio             TEXT         NULL,
    is_active       TINYINT(1)   NOT NULL DEFAULT 1,
    is_verified     TINYINT(1)   NOT NULL DEFAULT 0,
    created_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP
                                 ON UPDATE CURRENT_TIMESTAMP,

    PRIMARY KEY (id),
    UNIQUE KEY uq_users_username (username),
    UNIQUE KEY uq_users_email    (email),
    KEY idx_users_created_at     (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='Registered CList user accounts';


-- ============================================================
-- TABLE: platforms
-- ============================================================
-- Supported coding platforms (Codeforces, LeetCode, CodeChef).
-- New platform = new row, no code change needed.
-- ============================================================
CREATE TABLE IF NOT EXISTS platforms (
    id              INT          NOT NULL AUTO_INCREMENT,
    name            VARCHAR(50)  NOT NULL,
    slug            VARCHAR(30)  NOT NULL,
    base_url        VARCHAR(255) NOT NULL,
    api_base_url    VARCHAR(255) NULL,
    logo_url        TEXT         NULL,
    is_active       TINYINT(1)   NOT NULL DEFAULT 1,
    supports_api    TINYINT(1)   NOT NULL DEFAULT 0,
    api_notes       TEXT         NULL,
    created_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,

    PRIMARY KEY (id),
    UNIQUE KEY uq_platforms_name (name),
    UNIQUE KEY uq_platforms_slug (slug)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='Supported coding platforms';


-- ============================================================
-- TABLE: coding_profiles
-- ============================================================
-- Links a CList user to their account on a coding platform.
-- Composite unique: (user_id, platform_id) – one profile per platform.
-- ============================================================
CREATE TABLE IF NOT EXISTS coding_profiles (
    id                      INT           NOT NULL AUTO_INCREMENT,
    user_id                 INT           NOT NULL,
    platform_id             INT           NOT NULL,
    platform_username       VARCHAR(100)  NOT NULL,
    profile_url             TEXT          NULL,
    current_rating          INT           NULL,
    max_rating              INT           NULL,
    rating_title            VARCHAR(50)   NULL,
    global_rank             BIGINT        NULL,
    country_rank            BIGINT        NULL,
    problems_solved         INT           NOT NULL DEFAULT 0,
    total_submissions       INT           NOT NULL DEFAULT 0,
    acceptance_rate         VARCHAR(10)   NULL     COMMENT 'e.g. 72.5%',
    contests_participated   INT           NOT NULL DEFAULT 0,
    is_verified             TINYINT(1)    NOT NULL DEFAULT 0,
    last_synced_at          DATETIME      NULL,
    sync_status             VARCHAR(20)   NOT NULL DEFAULT 'pending',
    sync_error              TEXT          NULL,
    created_at              DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at              DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP
                                          ON UPDATE CURRENT_TIMESTAMP,

    PRIMARY KEY (id),
    UNIQUE KEY uq_user_platform  (user_id, platform_id),
    KEY idx_cp_user_id           (user_id),
    KEY idx_cp_platform_id       (platform_id),
    KEY idx_cp_sync_status       (sync_status),

    CONSTRAINT fk_cp_user     FOREIGN KEY (user_id)     REFERENCES users(id)     ON DELETE CASCADE,
    CONSTRAINT fk_cp_platform FOREIGN KEY (platform_id) REFERENCES platforms(id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='User platform profile links with cached stats';


-- ============================================================
-- TABLE: tags
-- ============================================================
-- Problem topic tags: Arrays, DP, Graphs, etc.
-- ============================================================
CREATE TABLE IF NOT EXISTS tags (
    id          INT          NOT NULL AUTO_INCREMENT,
    name        VARCHAR(100) NOT NULL,
    slug        VARCHAR(100) NOT NULL,
    category    VARCHAR(50)  NULL     COMMENT 'data_structure | algorithm | math | misc',
    description TEXT         NULL,
    created_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,

    PRIMARY KEY (id),
    UNIQUE KEY uq_tags_name (name),
    UNIQUE KEY uq_tags_slug (slug)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='Problem topic tags for skill analysis';


-- ============================================================
-- TABLE: problems
-- ============================================================
-- Coding problem catalog. Platform-agnostic where possible.
-- ============================================================
CREATE TABLE IF NOT EXISTS problems (
    id                      INT          NOT NULL AUTO_INCREMENT,
    title                   VARCHAR(255) NOT NULL,
    slug                    VARCHAR(255) NULL,
    platform_id             INT          NULL,
    platform_problem_id     VARCHAR(50)  NULL     COMMENT 'e.g. 1 for LeetCode Two Sum',
    url                     TEXT         NULL,
    difficulty              ENUM('easy','medium','hard','very_hard','unknown')
                                         NOT NULL DEFAULT 'unknown',
    difficulty_rating       INT          NULL     COMMENT 'Numeric e.g. CF rating 1800',
    description             TEXT         NULL,
    constraints             TEXT         NULL,
    time_limit_ms           INT          NULL,
    memory_limit_mb         INT          NULL,
    total_accepted          INT          NULL,
    total_submissions       INT          NULL,
    acceptance_rate_pct     VARCHAR(10)  NULL,
    is_active               TINYINT(1)   NOT NULL DEFAULT 1,
    created_at              DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at              DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP
                                         ON UPDATE CURRENT_TIMESTAMP,

    PRIMARY KEY (id),
    UNIQUE KEY uq_platform_problem (platform_id, platform_problem_id),
    KEY idx_problems_slug           (slug),
    KEY idx_problems_difficulty     (difficulty),
    KEY idx_problems_platform       (platform_id),

    CONSTRAINT fk_problems_platform FOREIGN KEY (platform_id)
        REFERENCES platforms(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='Coding problem catalog';


-- ============================================================
-- TABLE: problem_tags
-- ============================================================
-- Junction table: Many-to-Many between problems and tags.
-- ============================================================
CREATE TABLE IF NOT EXISTS problem_tags (
    id          INT NOT NULL AUTO_INCREMENT,
    problem_id  INT NOT NULL,
    tag_id      INT NOT NULL,

    PRIMARY KEY (id),
    UNIQUE KEY uq_problem_tag (problem_id, tag_id),
    KEY idx_pt_tag_id         (tag_id),

    CONSTRAINT fk_pt_problem FOREIGN KEY (problem_id) REFERENCES problems(id) ON DELETE CASCADE,
    CONSTRAINT fk_pt_tag     FOREIGN KEY (tag_id)     REFERENCES tags(id)     ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='Problem to tag mapping (many-to-many)';


-- ============================================================
-- TABLE: contests
-- ============================================================
-- Catalog of coding contests across platforms.
-- ============================================================
CREATE TABLE IF NOT EXISTS contests (
    id                      INT          NOT NULL AUTO_INCREMENT,
    name                    VARCHAR(255) NOT NULL,
    platform_id             INT          NOT NULL,
    platform_contest_id     VARCHAR(100) NULL,
    contest_url             TEXT         NULL,
    contest_type            ENUM('icpc','ioi','cf_rated','cf_unrated',
                                 'lc_weekly','lc_biweekly','cc_long',
                                 'cc_short','other')
                                         NOT NULL DEFAULT 'other',
    is_rated                TINYINT(1)   NOT NULL DEFAULT 1,
    start_time              DATETIME     NULL,
    end_time                DATETIME     NULL,
    duration_seconds        INT          NULL,
    status                  VARCHAR(20)  NOT NULL DEFAULT 'upcoming'
                                         COMMENT 'upcoming | running | finished',
    total_participants      INT          NULL,
    created_at              DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at              DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP
                                         ON UPDATE CURRENT_TIMESTAMP,

    PRIMARY KEY (id),
    UNIQUE KEY uq_platform_contest  (platform_id, platform_contest_id),
    KEY idx_contests_start_time     (start_time),
    KEY idx_contests_status         (status),
    KEY idx_contests_platform       (platform_id),

    CONSTRAINT fk_contests_platform FOREIGN KEY (platform_id)
        REFERENCES platforms(id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='Contest catalog from all platforms';


-- ============================================================
-- TABLE: submissions
-- ============================================================
-- Individual submission records per user per problem.
-- platform_submission_id used for deduplication.
-- ============================================================
CREATE TABLE IF NOT EXISTS submissions (
    id                      INT          NOT NULL AUTO_INCREMENT,
    coding_profile_id       INT          NOT NULL,
    problem_id              INT          NULL,
    platform_submission_id  VARCHAR(100) NULL,
    verdict                 ENUM('AC','WA','TLE','MLE','RE','CE',
                                 'PE','PARTIAL','SK','UNKNOWN')
                                         NOT NULL DEFAULT 'UNKNOWN',
    language                VARCHAR(50)  NULL,
    runtime_ms              INT          NULL,
    memory_kb               INT          NULL,
    points                  FLOAT        NULL,
    is_in_contest           TINYINT(1)   NOT NULL DEFAULT 0,
    contest_id              INT          NULL,
    submitted_at            DATETIME     NOT NULL,
    fetched_at              DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,

    PRIMARY KEY (id),
    KEY idx_sub_profile_id          (coding_profile_id),
    KEY idx_sub_problem_id          (problem_id),
    KEY idx_sub_submitted_at        (submitted_at),
    KEY idx_sub_verdict             (verdict),
    KEY idx_sub_platform_sub_id     (platform_submission_id),

    CONSTRAINT fk_sub_profile  FOREIGN KEY (coding_profile_id)
        REFERENCES coding_profiles(id) ON DELETE CASCADE,
    CONSTRAINT fk_sub_problem  FOREIGN KEY (problem_id)
        REFERENCES problems(id) ON DELETE SET NULL,
    CONSTRAINT fk_sub_contest  FOREIGN KEY (contest_id)
        REFERENCES contests(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='Individual code submission records';


-- ============================================================
-- TABLE: contest_participations
-- ============================================================
-- User's participation and performance in a specific contest.
-- ============================================================
CREATE TABLE IF NOT EXISTS contest_participations (
    id                          INT        NOT NULL AUTO_INCREMENT,
    coding_profile_id           INT        NOT NULL,
    contest_id                  INT        NOT NULL,
    rank                        BIGINT     NULL,
    problems_solved             INT        NULL,
    total_problems              INT        NULL,
    penalty_time                INT        NULL     COMMENT 'Minutes',
    rating_before               INT        NULL,
    rating_after                INT        NULL,
    rating_change               INT        NULL,
    is_rated_participation      TINYINT(1) NOT NULL DEFAULT 1,
    participated_at             DATETIME   NULL,
    created_at                  DATETIME   NOT NULL DEFAULT CURRENT_TIMESTAMP,

    PRIMARY KEY (id),
    UNIQUE KEY uq_profile_contest   (coding_profile_id, contest_id),
    KEY idx_cp_profile_id           (coding_profile_id),
    KEY idx_cp_contest_id           (contest_id),

    CONSTRAINT fk_cpart_profile  FOREIGN KEY (coding_profile_id)
        REFERENCES coding_profiles(id) ON DELETE CASCADE,
    CONSTRAINT fk_cpart_contest  FOREIGN KEY (contest_id)
        REFERENCES contests(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='User contest participation and performance records';


-- ============================================================
-- TABLE: rating_history
-- ============================================================
-- Rating data points over time per coding profile.
-- Used for rendering rating graphs.
-- ============================================================
CREATE TABLE IF NOT EXISTS rating_history (
    id                          INT          NOT NULL AUTO_INCREMENT,
    coding_profile_id           INT          NOT NULL,
    contest_participation_id    INT          NULL,
    rating                      INT          NOT NULL,
    rating_change               INT          NULL,
    rank                        INT          NULL,
    contest_name                VARCHAR(255) NULL,
    recorded_at                 DATETIME     NOT NULL,
    created_at                  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,

    PRIMARY KEY (id),
    KEY idx_rh_profile_id      (coding_profile_id),
    KEY idx_rh_recorded_at     (recorded_at),

    CONSTRAINT fk_rh_profile FOREIGN KEY (coding_profile_id)
        REFERENCES coding_profiles(id) ON DELETE CASCADE,
    CONSTRAINT fk_rh_cpart   FOREIGN KEY (contest_participation_id)
        REFERENCES contest_participations(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='Rating history time-series for graph rendering';


-- ============================================================
-- TABLE: sync_logs
-- ============================================================
-- Audit trail for data synchronization attempts.
-- ============================================================
CREATE TABLE IF NOT EXISTS sync_logs (
    id                      INT          NOT NULL AUTO_INCREMENT,
    user_id                 INT          NOT NULL,
    coding_profile_id       INT          NULL,
    platform_slug           VARCHAR(30)  NOT NULL,
    sync_type               VARCHAR(30)  NOT NULL DEFAULT 'auto',
    status                  VARCHAR(20)  NOT NULL DEFAULT 'started',
    is_success              TINYINT(1)   NOT NULL DEFAULT 0,
    submissions_fetched     INT          NOT NULL DEFAULT 0,
    contests_fetched        INT          NOT NULL DEFAULT 0,
    ratings_fetched         INT          NOT NULL DEFAULT 0,
    error_message           TEXT         NULL,
    response_summary        TEXT         NULL,
    started_at              DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    completed_at            DATETIME     NULL,
    duration_ms             INT          NULL,

    PRIMARY KEY (id),
    KEY idx_sl_user_id      (user_id),
    KEY idx_sl_started_at   (started_at),
    KEY idx_sl_status       (status),

    CONSTRAINT fk_sl_user    FOREIGN KEY (user_id)
        REFERENCES users(id) ON DELETE CASCADE,
    CONSTRAINT fk_sl_profile FOREIGN KEY (coding_profile_id)
        REFERENCES coding_profiles(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='Sync audit trail for debugging and monitoring';


-- ============================================================
-- SEED DATA: Platforms
-- ============================================================
INSERT IGNORE INTO platforms
    (name, slug, base_url, api_base_url, supports_api, api_notes)
VALUES
    (
        'Codeforces',
        'codeforces',
        'https://codeforces.com',
        'https://codeforces.com/api',
        1,
        'Official REST API available. No auth required for public data. Rate limit: ~1 req/sec.'
    ),
    (
        'LeetCode',
        'leetcode',
        'https://leetcode.com',
        'https://leetcode.com/graphql',
        1,
        'Unofficial GraphQL endpoint. No official API. May change. Rate-limited. Use with caution.'
    ),
    (
        'CodeChef',
        'codechef',
        'https://www.codechef.com',
        NULL,
        0,
        'No stable public API. Manual entry or CSV import recommended.'
    );


-- ============================================================
-- SEED DATA: Tags
-- ============================================================
INSERT IGNORE INTO tags (name, slug, category) VALUES
    ('Arrays',              'arrays',               'data_structure'),
    ('Strings',             'strings',              'data_structure'),
    ('Linked Lists',        'linked-lists',         'data_structure'),
    ('Trees',               'trees',                'data_structure'),
    ('Graphs',              'graphs',               'data_structure'),
    ('Dynamic Programming', 'dynamic-programming',  'algorithm'),
    ('Greedy Algorithms',   'greedy-algorithms',    'algorithm'),
    ('Binary Search',       'binary-search',        'algorithm'),
    ('Sorting',             'sorting',              'algorithm'),
    ('Recursion',           'recursion',            'algorithm'),
    ('Backtracking',        'backtracking',         'algorithm'),
    ('Bit Manipulation',    'bit-manipulation',     'algorithm'),
    ('Math',                'math',                 'math'),
    ('Number Theory',       'number-theory',        'math'),
    ('Hash Maps',           'hash-maps',            'data_structure'),
    ('Stacks',              'stacks',               'data_structure'),
    ('Queues',              'queues',               'data_structure'),
    ('Heaps',               'heaps',                'data_structure'),
    ('Tries',               'tries',                'data_structure'),
    ('Segment Trees',       'segment-trees',        'data_structure'),
    ('Two Pointers',        'two-pointers',         'algorithm'),
    ('Sliding Window',      'sliding-window',       'algorithm'),
    ('Divide and Conquer',  'divide-and-conquer',   'algorithm'),
    ('Matrix',              'matrix',               'data_structure'),
    ('Geometry',            'geometry',             'math');

