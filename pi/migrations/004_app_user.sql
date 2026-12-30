-- User accounts for the closed UI (decision D24). The admin of D21 stays in the environment as the first account.
CREATE TABLE app_user (
    username      text PRIMARY KEY CHECK (char_length(username) BETWEEN 3 AND 64),
    password_hash text NOT NULL,
    role          text NOT NULL CHECK (role IN ('user', 'admin')),
    created_at    timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX app_user_username_lower ON app_user (lower(username));
