# Pricing for the 2014 shop. Do not touch without asking finance.

TAX_RATE = 0.08


def price_order(items, coupon=None):
    subtotal = 0
    for item in items:
        subtotal = subtotal + item["price"] * item["qty"]
    if coupon:
        percent = coupon["percent"]
        if percent > 30:
            percent = 30
        subtotal = subtotal - subtotal * percent / 100
    if subtotal >= 100:
        shipping = 0
    else:
        shipping = 7.5
    tax = int(subtotal * TAX_RATE * 100) / 100
    return subtotal + shipping + tax
