CREATE TABLE shops (
  id UUID PRIMARY KEY,
  name TEXT NOT NULL,
  language TEXT NOT NULL DEFAULT 'hi-Latn' CHECK (language IN ('hi-Latn', 'hi', 'en')),
  call_time TIME NOT NULL DEFAULT '21:00',
  keep_aside_paise BIGINT NOT NULL DEFAULT 0 CHECK (keep_aside_paise >= 0),
  is_demo BOOLEAN NOT NULL DEFAULT FALSE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE users (
  id UUID PRIMARY KEY,
  shop_id UUID NOT NULL REFERENCES shops (id),
  name TEXT NOT NULL,
  phone_e164 TEXT UNIQUE,
  pin_hash TEXT,
  wrong_pins INTEGER NOT NULL DEFAULT 0,
  locked_until TIMESTAMPTZ,
  UNIQUE (shop_id, id)
);

CREATE TABLE sessions (
  token_hash BYTEA PRIMARY KEY,
  shop_id UUID NOT NULL REFERENCES shops (id),
  user_id UUID NOT NULL,
  expires_at TIMESTAMPTZ NOT NULL,
  FOREIGN KEY (shop_id, user_id) REFERENCES users (shop_id, id)
);

CREATE TABLE consents (
  id UUID PRIMARY KEY,
  shop_id UUID NOT NULL REFERENCES shops (id),
  user_id UUID NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('data_use', 'voice_recording')),
  text_version TEXT NOT NULL,
  given_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  withdrawn_at TIMESTAMPTZ,
  FOREIGN KEY (shop_id, user_id) REFERENCES users (shop_id, id)
);

CREATE TABLE parties (
  id UUID PRIMARY KEY,
  shop_id UUID NOT NULL REFERENCES shops (id),
  name TEXT NOT NULL CHECK (name <> ''),
  detail TEXT,
  roles TEXT[] NOT NULL DEFAULT '{}',
  dont_remind BOOLEAN NOT NULL DEFAULT FALSE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (shop_id, id)
);

CREATE TABLE utterances (
  id UUID PRIMARY KEY,
  shop_id UUID NOT NULL REFERENCES shops (id),
  client_id TEXT NOT NULL,
  channel TEXT NOT NULL CHECK (channel IN ('app_voice', 'app_text', 'browser_call')),
  spoken_at TIMESTAMPTZ NOT NULL,
  words TEXT NOT NULL,
  model_output JSONB,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (shop_id, client_id),
  UNIQUE (shop_id, id)
);

CREATE TABLE drafts (
  id UUID PRIMARY KEY,
  shop_id UUID NOT NULL REFERENCES shops (id),
  utterance_id UUID NOT NULL,
  position INTEGER NOT NULL,
  payload JSONB NOT NULL,
  status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'confirmed', 'rejected')),
  version INTEGER NOT NULL DEFAULT 1,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (shop_id, id),
  FOREIGN KEY (shop_id, utterance_id) REFERENCES utterances (shop_id, id)
);
CREATE INDEX drafts_open ON drafts (shop_id, created_at) WHERE status = 'open';

CREATE TABLE entries (
  id UUID PRIMARY KEY,
  shop_id UUID NOT NULL REFERENCES shops (id),
  draft_id UUID,
  line_no INTEGER NOT NULL DEFAULT 1,
  type TEXT NOT NULL,
  party_id UUID,
  amount_paise BIGINT NOT NULL CHECK (amount_paise > 0),
  cash_change_paise BIGINT NOT NULL DEFAULT 0,
  bank_change_paise BIGINT NOT NULL DEFAULT 0,
  balance_change_paise BIGINT NOT NULL DEFAULT 0,
  happened_at TIMESTAMPTZ NOT NULL,
  shop_day DATE NOT NULL,
  reverses_entry_id UUID UNIQUE,
  confirmed_by UUID NOT NULL,
  confirmed_via TEXT NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
  CHECK (balance_change_paise = 0 OR party_id IS NOT NULL),
  UNIQUE (shop_id, id),
  FOREIGN KEY (shop_id, party_id) REFERENCES parties (shop_id, id),
  FOREIGN KEY (shop_id, draft_id) REFERENCES drafts (shop_id, id),
  FOREIGN KEY (shop_id, reverses_entry_id) REFERENCES entries (shop_id, id),
  FOREIGN KEY (shop_id, confirmed_by) REFERENCES users (shop_id, id)
);
CREATE UNIQUE INDEX one_entry_per_draft_line ON entries (draft_id, line_no);
CREATE INDEX entries_by_party ON entries (shop_id, party_id, happened_at);
CREATE INDEX entries_by_time ON entries (shop_id, happened_at);

CREATE TABLE dues (
  id UUID PRIMARY KEY,
  shop_id UUID NOT NULL REFERENCES shops (id),
  party_id UUID NOT NULL,
  entry_id UUID,
  to_pay BOOLEAN NOT NULL,
  amount_paise BIGINT NOT NULL CHECK (amount_paise > 0),
  due_day DATE,
  spoken_date TEXT,
  in_khata BOOLEAN NOT NULL DEFAULT TRUE,
  status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'done', 'broken', 'moved', 'cancelled')),
  moved_from UUID,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (shop_id, id),
  FOREIGN KEY (shop_id, party_id) REFERENCES parties (shop_id, id),
  FOREIGN KEY (shop_id, entry_id) REFERENCES entries (shop_id, id),
  FOREIGN KEY (shop_id, moved_from) REFERENCES dues (shop_id, id)
);
CREATE INDEX dues_by_party ON dues (shop_id, party_id);

CREATE TABLE asks (
  id UUID PRIMARY KEY,
  shop_id UUID NOT NULL REFERENCES shops (id),
  party_id UUID NOT NULL,
  asked_on DATE NOT NULL,
  UNIQUE (shop_id, party_id, asked_on),
  FOREIGN KEY (shop_id, party_id) REFERENCES parties (shop_id, id)
);

CREATE TABLE cash_counts (
  id UUID PRIMARY KEY,
  shop_id UUID NOT NULL REFERENCES shops (id),
  draft_id UUID UNIQUE,
  cash_paise BIGINT NOT NULL CHECK (cash_paise >= 0),
  bank_paise BIGINT CHECK (bank_paise >= 0),
  expected_cash_paise BIGINT,
  counted_at TIMESTAMPTZ NOT NULL,
  shop_day DATE NOT NULL,
  FOREIGN KEY (shop_id, draft_id) REFERENCES drafts (shop_id, id)
);
CREATE INDEX cash_counts_latest ON cash_counts (shop_id, counted_at DESC);

CREATE TABLE items (
  id UUID PRIMARY KEY,
  shop_id UUID NOT NULL REFERENCES shops (id),
  name TEXT NOT NULL,
  match_key TEXT NOT NULL,
  UNIQUE (shop_id, match_key),
  UNIQUE (shop_id, id)
);

CREATE TABLE stock_events (
  id UUID PRIMARY KEY,
  shop_id UUID NOT NULL REFERENCES shops (id),
  item_id UUID NOT NULL,
  draft_id UUID,
  type TEXT NOT NULL CHECK (type IN ('arrived', 'ran_out', 'running_low', 'asked_for', 'expired', 'still_there')),
  quantity TEXT,
  happened_at TIMESTAMPTZ NOT NULL,
  FOREIGN KEY (shop_id, item_id) REFERENCES items (shop_id, id),
  FOREIGN KEY (shop_id, draft_id) REFERENCES drafts (shop_id, id)
);
CREATE INDEX stock_events_by_item ON stock_events (shop_id, item_id, happened_at);

CREATE TABLE order_items (
  id UUID PRIMARY KEY,
  shop_id UUID NOT NULL REFERENCES shops (id),
  item_id UUID NOT NULL,
  quantity TEXT,
  status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'ordered', 'removed')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  FOREIGN KEY (shop_id, item_id) REFERENCES items (shop_id, id)
);
CREATE UNIQUE INDEX one_open_order_per_item ON order_items (shop_id, item_id) WHERE status = 'open';

CREATE TABLE calls (
  id UUID PRIMARY KEY,
  shop_id UUID NOT NULL REFERENCES shops (id),
  state JSONB NOT NULL,
  turns JSONB NOT NULL DEFAULT '[]',
  started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  ended_at TIMESTAMPTZ
);
CREATE INDEX calls_by_time ON calls (shop_id, started_at DESC);

CREATE TABLE unanswered_questions (
  id UUID PRIMARY KEY,
  shop_id UUID NOT NULL REFERENCES shops (id),
  words TEXT NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE api_spend (
  day DATE PRIMARY KEY,
  paise BIGINT NOT NULL
);

-- Saved entries are never edited. They are deleted only when a shop asks for all its data to be erased,
-- and then only for the one shop named in this transaction.
CREATE FUNCTION protect_entries() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'DELETE' AND current_setting('galla.erase_shop', true) = OLD.shop_id::text THEN
    RETURN OLD;
  END IF;
  RAISE EXCEPTION 'entries are never edited or deleted';
END $$;
CREATE TRIGGER protect_entries BEFORE UPDATE OR DELETE ON entries
  FOR EACH ROW EXECUTE FUNCTION protect_entries();
CREATE FUNCTION protect_all_entries() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'entries are never truncated';
END $$;
CREATE TRIGGER protect_all_entries BEFORE TRUNCATE ON entries
  FOR EACH STATEMENT EXECUTE FUNCTION protect_all_entries();
