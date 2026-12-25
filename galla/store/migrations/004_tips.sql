-- Tips the shopkeeper put away. Two of one kind keep that kind quiet for 30 days.
CREATE TABLE tips_put_away (
  shop_id UUID NOT NULL REFERENCES shops (id),
  kind TEXT NOT NULL,
  day DATE NOT NULL,
  PRIMARY KEY (shop_id, day)
);
