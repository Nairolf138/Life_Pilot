CREATE TABLE auth_rate_limits (
    route TEXT NOT NULL CHECK (route IN ('login', 'refresh')),
    client_key BYTEA NOT NULL CHECK (octet_length(client_key) = 32),
    attempts INTEGER NOT NULL CHECK (attempts > 0),
    expires_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (route, client_key)
);

CREATE INDEX idx_auth_rate_limits_expires_at ON auth_rate_limits(expires_at);
