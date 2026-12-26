-- "Mat yaad dilao" can end by itself.
ALTER TABLE parties ADD COLUMN dont_remind_until DATE;
-- What one kilo, packet or sack cost when it came in.
ALTER TABLE stock_events ADD COLUMN price_paise BIGINT CHECK (price_paise > 0);
ALTER TABLE stock_events ADD COLUMN price_unit TEXT;
-- A bill's own photo or PDF, only when the shopkeeper asks to keep it.
CREATE TABLE originals (
  draft_id UUID PRIMARY KEY,
  shop_id UUID NOT NULL REFERENCES shops (id),
  mime TEXT NOT NULL,
  file BYTEA NOT NULL,
  kept_at TIMESTAMPTZ NOT NULL,
  FOREIGN KEY (shop_id, draft_id) REFERENCES drafts (shop_id, id)
);
CREATE INDEX originals_by_shop ON originals (shop_id, kept_at DESC);
