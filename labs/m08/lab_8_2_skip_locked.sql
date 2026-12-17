-- Lab 8.2: two psql terminals. Use a scratch database, never a real one.
CREATE TABLE q (id serial PRIMARY KEY, status text NOT NULL DEFAULT 'new', worker text);
INSERT INTO q (status) SELECT 'new' FROM generate_series(1, 10);

-- terminal A
BEGIN;
SELECT id FROM q WHERE status = 'new' ORDER BY id LIMIT 3 FOR UPDATE SKIP LOCKED;   -- 1,2,3
-- leave the transaction open and switch to terminal B

-- terminal B
BEGIN;
SELECT id FROM q WHERE status = 'new' ORDER BY id LIMIT 3 FOR UPDATE SKIP LOCKED;   -- 4,5,6, not blocked

-- Repeat without SKIP LOCKED and watch terminal B hang until A commits or rolls back.
-- Cleanup: ROLLBACK in both terminals, then DROP TABLE q;
