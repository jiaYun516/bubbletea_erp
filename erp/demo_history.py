"""
歷史示範資料（給月報表用）。由 `python manage.py seed` 呼叫，只在空資料庫執行。

範圍：往前 HISTORY_MONTHS 個完整月份 + 本月 1 號到昨天。今天留給現場示範。

資料之間的連動（跟實際操作系統的結果一致）：
  訂單   → 同額「銷售收入」
  原料用量 → 低於安全庫存就叫貨 → 「進貨成本」
  打卡   → 月底依工時結算 → Payroll + 「薪資支出」（本月不結算，留給現場按）

為什麼不直接呼叫 services.place_order？
  它會扣「目前」庫存，日期也固定是現在。這裡改用一份只存在記憶體的
  模擬庫存推算叫貨時機，資料庫裡的目前庫存完全不動。
"""
import random
from calendar import monthrange
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.utils import timezone

from erp.models import (
    Attendance, Employee, Ingredient, Order, OrderItem, Payroll, Product,
    Recipe, Transaction,
)
from erp.services import hours_by_employee, month_pay

# ---------- 想調整資料量，改這裡就好 ----------
HISTORY_MONTHS = 3          # 本月之前要補幾個完整月份
ORDERS_PER_DAY = (42, 55)   # 平日每天訂單數範圍
WEEKEND_BONUS = 10          # 週末每天多幾張
RANDOM_SEED = 2026          # 固定亂數種子：同一天重建會得到同一份資料


def _months_back(day, n):
    """回傳 day 往前 n 個月的那個月 1 號。"""
    index = day.year * 12 + day.month - 1 - n
    return date(index // 12, index % 12 + 1, 1)


def _aware(day, hour, minute):
    return timezone.make_aware(datetime.combine(day, time(hour, minute)))


def _attendance(rng, days, employees):
    """每天每人依出勤機率產生 0 或 1 個班次（正職較常出勤、班較長）。"""
    shifts = []
    for day in days:
        for e in employees:
            full_time = e.pay_type == Employee.MONTHLY
            if rng.random() > (0.8 if full_time else 0.5):
                continue
            start = _aware(day, rng.randint(9, 14), rng.choice([0, 15, 30, 45]))
            length = timedelta(
                hours=rng.randint(7, 8) if full_time else rng.randint(3, 6),
                minutes=rng.choice([0, 30]),
            )
            shifts.append(Attendance(employee=e, clock_in=start, clock_out=start + length))
    Attendance.objects.bulk_create(shifts)


def _orders(rng, days, user, weights):
    """
    產生歷史訂單與明細。
    weights = {飲品名稱: 熱門程度}；每個月再隨機浮動，讓各月排行榜不完全一樣。
    回傳訂單 list（依時間排序）與每天的原料用量 {日期: {原料id: 用量}}。
    """
    products = list(Product.objects.order_by("id"))
    recipes = defaultdict(list)
    for r in Recipe.objects.all():
        recipes[r.product_id].append((r.ingredient_id, r.quantity))

    orders, lines = [], []                       # lines[i] = 第 i 張單的 {飲品: 杯數}
    usage = defaultdict(lambda: defaultdict(Decimal))
    month_weights = {}

    for day in days:
        month = (day.year, day.month)
        if month not in month_weights:
            month_weights[month] = [
                weights.get(p.name, 1) * rng.uniform(0.6, 1.4) for p in products
            ]
        count = rng.randint(*ORDERS_PER_DAY) + (WEEKEND_BONUS if day.weekday() >= 5 else 0)
        times = sorted(_aware(day, rng.randint(10, 20), rng.randint(0, 59)) for _ in range(count))
        for when in times:
            items = defaultdict(int)
            for p in rng.choices(products, weights=month_weights[month], k=rng.randint(1, 2)):
                items[p] += rng.randint(1, 2)
            total = sum(p.price * qty for p, qty in items.items())
            order = Order(created_by=user, total=total)
            order.history_time = when            # 暫存，建立後回填
            orders.append(order)
            lines.append(items)
            for p, qty in items.items():
                for ingredient_id, per_cup in recipes[p.id]:
                    usage[day][ingredient_id] += per_cup * qty

    Order.objects.bulk_create(orders, batch_size=500)
    # created_at 是 auto_now_add，建立當下一定是「現在」，只能事後更新
    for order in orders:
        order.created_at = order.history_time
    Order.objects.bulk_update(orders, ["created_at"], batch_size=500)

    OrderItem.objects.bulk_create(
        [
            OrderItem(order=order, product=p, quantity=qty, unit_price=p.price)
            for order, items in zip(orders, lines)
            for p, qty in items.items()
        ],
        batch_size=500,
    )
    return orders, usage


def _settle_salary(month_start):
    """結算某個已結束月份的薪資，日期記在該月最後一天（月報表才會歸到該月）。"""
    y, m = month_start.year, month_start.month
    ym = f"{y:04d}-{m:02d}"
    last_day = date(y, m, monthrange(y, m)[1])
    hours = hours_by_employee(ym)
    transactions = []
    for e in Employee.objects.order_by("id"):
        amount = month_pay(e, hours.get(e.id, Decimal("0")))
        payroll = Payroll.objects.create(employee=e, month=ym, amount=amount)
        # paid_at 也是 auto_now_add，用 update() 回填
        Payroll.objects.filter(pk=payroll.pk).update(paid_at=_aware(last_day, 22, 0))
        transactions.append(Transaction(
            date=last_day, kind=Transaction.EXPENSE, category=Transaction.SALARY,
            amount=amount, note=f"{ym} 薪資 {e.name}",
        ))
    return transactions


def build_history(user, weights):
    """
    建立歷史資料。呼叫前需已建好原物料、飲品、配方、員工。
    user = 歷史訂單的經手人；weights = {飲品名稱: 熱門程度}。
    """
    rng = random.Random(RANDOM_SEED)
    today = timezone.localdate()
    start = _months_back(today, HISTORY_MONTHS)
    days = [start + timedelta(days=i) for i in range((today - start).days)]

    _attendance(rng, days, list(Employee.objects.order_by("id")))
    orders, usage = _orders(rng, days, user, weights)

    orders_by_day = defaultdict(list)
    for order in orders:
        orders_by_day[timezone.localtime(order.history_time).date()].append(order)

    # 依日期順序組收支，讓財會頁「最近 20 筆」顯示的是最新日期
    ingredients = list(Ingredient.objects.order_by("id"))
    virtual_stock = {i.id: i.stock for i in ingredients}
    transactions = []
    for day in days:
        transactions += [
            Transaction(
                date=day, kind=Transaction.INCOME, category=Transaction.SALES,
                amount=o.total, note=f"訂單 #{o.id}",
            )
            for o in orders_by_day[day]
        ]
        for i in ingredients:
            virtual_stock[i.id] -= usage[day][i.id]
            while virtual_stock[i.id] <= i.safety_stock:
                virtual_stock[i.id] += i.reorder_qty
                transactions.append(Transaction(
                    date=day, kind=Transaction.EXPENSE, category=Transaction.PURCHASE,
                    amount=int(round(i.reorder_qty * i.unit_cost)),
                    note=f"叫貨 {i.name} {i.reorder_qty:.0f}{i.unit}",
                ))
        # 月底結薪；本月尚未結束所以不會進到這裡（除非昨天剛好是月底 = 上個月）
        if (day + timedelta(days=1)).month != day.month:
            transactions += _settle_salary(day.replace(day=1))

    Transaction.objects.bulk_create(transactions, batch_size=500)
