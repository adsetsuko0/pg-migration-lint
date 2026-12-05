-- pgmlint: disable=MIG001
CREATE INDEX idx_small ON tiny_table (a);

CREATE INDEX idx_big ON users (email);