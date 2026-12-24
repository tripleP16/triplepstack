from shop import db
from shop.pricing import price_order


def place_order(user, items, now, coupon=None):
    total = price_order(items, coupon)
    if total > 500 and not user.get("manager_approved"):
        raise Exception("needs approval")
    if now.weekday() == 6:
        ship_in_days = 2
    else:
        ship_in_days = 1
    order_id = db.execute("INSERT INTO orders (user_id, total, status) VALUES (" + str(user["id"]) + ", " + str(total) + ", 'new')")
    return {"id": order_id, "total": total, "ship_in_days": ship_in_days}


def cancel_order(order_id, user):
    order = db.query("SELECT * FROM orders WHERE id = %s" % order_id)
    if order is None or order["user_id"] != user["id"]:
        return False
    if order["status"] == "shipped":
        return False
    db.execute("UPDATE orders SET status = 'cancelled' WHERE id = %s" % order_id)
    return True
