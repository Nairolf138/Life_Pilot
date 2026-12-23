ALTER TABLE audit_logs
    DROP CONSTRAINT audit_logs_action_check,
    ADD CONSTRAINT audit_logs_action_check CHECK (
        action IN ('creation', 'modification', 'logical_deletion', 'import',
                   'categorization', 'matching', 'login', 'document_download')
    ),
    ADD CONSTRAINT audit_logs_document_download_result_check
        CHECK (action <> 'document_download' OR result IS NOT NULL);
