ALTER TABLE audit_logs
    DROP CONSTRAINT audit_logs_action_check,
    ADD CONSTRAINT audit_logs_action_check CHECK (
        action IN ('creation', 'modification', 'logical_deletion', 'import',
                   'categorization', 'matching', 'login', 'document_download',
                   'document_read', 'document_extraction_read')
    ),
    ADD CONSTRAINT audit_logs_document_read_result_check
        CHECK (action NOT IN ('document_read', 'document_extraction_read') OR result IS NOT NULL);
