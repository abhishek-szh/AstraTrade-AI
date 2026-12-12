class PaperExecution:
    """Immediate simulated fills, within the caller's SQLite transaction."""

    def fill(self, db, order_id, quantity, raw, costs):
        price, fee = costs.terms(raw, abs(quantity), quantity > 0)
        cursor = db.execute(
            "INSERT INTO fills VALUES (?, ?, ?, ?) ON CONFLICT(id) DO NOTHING",
            (order_id, quantity, price, fee),
        )
        if not cursor.rowcount:
            raise RuntimeError("Duplicate order")
        db.execute("UPDATE account SET cash=cash-?, qty=qty+?",
                   (price * quantity + fee, quantity))

