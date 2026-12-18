item_catalog = [
    {"item_id": "I01", "name": "海洋之泪", "price": 500},
    {"item_id": "I02", "name": "非洲之心", "price": 1200},
    {"item_id": "I03", "name": "咖啡豆", "price": 100},
    {"item_id": "I04", "name": "医疗箱", "price": 200},
]

# 购物车里只有商品编号，简单粗暴
cart = ["I01", "I03", "I99", "I01"]

# 要求：
# 1. 先遍历 catalog，造一个价格速查字典 price_map，长这样：
#    {"I01": 500, "I02": 1200, "I03": 100, "I04": 200}
# 2. 再遍历 cart，如果编号在 price_map 里，就把对应价格累加到 total（不在的比如 "I99" 直接跳过）
# 3. 返回 total
def calc_cart_total(catalog, cart_ids):
    price_map = {}
    for ic in catalog:
        price_map[ic["item_id"]] = ic["price"]
        total = 0
        for ci in cart_ids:
            if ci in price_map:
                total += price_map[ci]
    return total




print("购物车总价:", calc_cart_total(item_catalog, cart))