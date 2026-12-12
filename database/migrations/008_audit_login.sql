ALTER TABLE audit_logs
    DROP CONSTRAINT audit_logs_action_check,
    ADD CONSTRAINT audit_logs_action_check CHECK (
        action IN ('creation', 'modification', 'logical_deletion', 'import',
                   'categorization', 'matching', 'login')
    ),
    ADD COLUMN result TEXT CHECK (result IN ('success', 'failure')),
    ADD COLUMN correlation_id UUID,
    ADD CONSTRAINT audit_logs_login_result_check CHECK (action <> 'login' OR result IS NOT NULL);
