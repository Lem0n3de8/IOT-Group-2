-- Saved preference sets (#105, US24): what a user asked the ranking for, under a name.
-- owner is the lower-case username. No foreign key: the administrator of the environment has no row in app_user, so the
-- service removes the sets when it deletes an account.
CREATE TABLE preference_set (
    id          bigserial PRIMARY KEY,
    owner       text NOT NULL,
    name        text NOT NULL,
    is_default  boolean NOT NULL DEFAULT false,
    content     jsonb NOT NULL              -- needs, comparisons and profiles; only read and written as a whole
);
CREATE UNIQUE INDEX preference_set_name ON preference_set (owner, lower(name));
CREATE UNIQUE INDEX preference_set_one_default ON preference_set (owner) WHERE is_default;
