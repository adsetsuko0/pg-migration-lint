CREATE TABLE users (
    id bigserial PRIMARY KEY,
    email text NOT NULL,
    name text
);
INSERT INTO users (email, name)
SELECT 'user' || g || '@example.com', 'name' || g
FROM generate_series(1, 2000000) g;
ANALYZE users;