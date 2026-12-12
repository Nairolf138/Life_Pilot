CREATE TABLE assistant_action_previews (
    token_hash BYTEA PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    action_hash BYTEA NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL DEFAULT (statement_timestamp() + INTERVAL '5 minutes')
);

CREATE INDEX idx_assistant_action_previews_expires_at ON assistant_action_previews(expires_at);
