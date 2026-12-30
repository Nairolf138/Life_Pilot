BEGIN;

DO $$
DECLARE
    api_role pg_roles%ROWTYPE;
BEGIN
    SELECT * INTO api_role FROM pg_roles WHERE rolname = 'lifepilot_api';
    IF NOT FOUND THEN
        CREATE ROLE lifepilot_api LOGIN NOINHERIT;
        SELECT * INTO STRICT api_role FROM pg_roles WHERE rolname = 'lifepilot_api';
    END IF;

    IF NOT api_role.rolcanlogin OR api_role.rolsuper OR api_role.rolcreaterole
        OR api_role.rolcreatedb OR api_role.rolreplication OR api_role.rolbypassrls
        OR EXISTS (SELECT FROM pg_auth_members WHERE member = api_role.oid)
    THEN
        RAISE EXCEPTION 'lifepilot_api doit être un rôle de connexion sans privilèges administratifs ni rôle parent';
    END IF;

    IF EXISTS (SELECT FROM pg_database WHERE datname = current_database() AND datdba = api_role.oid)
        OR EXISTS (SELECT FROM pg_namespace WHERE nspname = 'public' AND nspowner = api_role.oid)
        OR EXISTS (
            SELECT FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relowner = api_role.oid
        )
    THEN
        RAISE EXCEPTION 'Les objets LifePilot doivent appartenir au rôle de migration';
    END IF;
END
$$;

REVOKE CREATE ON SCHEMA public FROM PUBLIC;
REVOKE ALL ON SCHEMA public FROM lifepilot_api;
GRANT USAGE ON SCHEMA public TO lifepilot_api;

REVOKE ALL ON ALL TABLES IN SCHEMA public FROM lifepilot_api;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO lifepilot_api;
REVOKE DELETE, TRUNCATE ON public.users FROM lifepilot_api, PUBLIC;
REVOKE ALL ON public.audit_logs, public.lifepilot_migrations FROM lifepilot_api, PUBLIC;
GRANT INSERT (user_id, actor, action, entity_type, entity_id, before_json, after_json,
              reason, result, correlation_id) ON public.audit_logs TO lifepilot_api;

COMMIT;
