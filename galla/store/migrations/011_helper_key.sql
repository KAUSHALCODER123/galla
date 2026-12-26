-- One private key for one shop, so a helper such as Sarvam Cowork can send messages. Only its hash is kept.
ALTER TABLE shops ADD COLUMN helper_key_hash BYTEA UNIQUE;
