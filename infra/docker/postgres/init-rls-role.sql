-- ============================================================================
-- CLOUDGUARD PostgreSQL RLS Runtime Role Bootstrap
-- Creates a restricted non-superuser application role so PostgreSQL
-- Row-Level Security (RLS) policies cannot be bypassed accidentally.
-- Replace CHANGE_ME_APP_PASSWORD before running outside local dev.
-- ============================================================================

DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'cloudguard_app') THEN
        CREATE ROLE cloudguard_app WITH
            LOGIN
            NOSUPERUSER
            NOCREATEDB
            NOCREATEROLE
            NOREPLICATION
            NOBYPASSRLS
            PASSWORD 'CHANGE_ME_APP_PASSWORD';
    END IF;
END
$$;

GRANT CONNECT ON DATABASE cloudguard TO cloudguard_app;
GRANT USAGE ON SCHEMA public TO cloudguard_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO cloudguard_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO cloudguard_app;

ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO cloudguard_app;

ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO cloudguard_app;
