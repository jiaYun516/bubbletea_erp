"""
服務層（業務邏輯）。

views.py 只負責「收請求、回頁面」，真正的業務規則集中放在這個檔案：
規則只有一份，組員想知道「某個動作到底做了什麼」只要看這裡。

內容：
  1. place_order            下單：扣庫存 + 寫財會收入
  2. clock_in / clock_out   上下班打卡
  3. hours_by_employee / month_pay   月工時與薪資計算
  4. monthly_report         月度總表資料
"""
from collections import defaultdict
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.db.models import F, Sum
from django.utils import timezone

from .models import (
    Attendance,
    Employee,
    Ingredient,
    Order,
    OrderItem,
    Product,
    Recipe,
    Transaction,
)


# =====================================================================
# 1. 下單
# =====================================================================
@transaction.atomic
def place_order(user, items):
    """
    送出訂單。items = {product_id: 杯數}
    一次完成：建立訂單 → 依配方扣原物料庫存 → 寫入財會「銷售收入」。
    庫存不足會丟 ValueError，整筆不成立（atomic：中途失敗全部復原）。
    """
    products = {p.id: p for p in Product.objects.filter(id__in=items.keys())}

    # 1. 算出這張單總共需要多少原物料
    need = defaultdict(Decimal)
    for r in Recipe.objects.filter(product_id__in=items.keys()):
        need[r.ingredient_id] += r.quantity * items[r.product_id]

    # 2. 檢查庫存
    ingredients = {i.id: i for i in Ingredient.objects.filter(id__in=need.keys())}
    short = [ingredients[i].name for i, n in need.items() if ingredients[i].stock < n]
    if short:
        raise ValueError("庫存不足，無法出單：" + "、".join(short))

    # 3. 建立訂單與明細
    order = Order.objects.create(created_by=user)
    total = 0
    for pid, qty in items.items():
        p = products[pid]
        OrderItem.objects.create(order=order, product=p, quantity=qty, unit_price=p.price)
        total += p.price * qty
    order.total = total
    order.save(update_fields=["total"])

    # 4. 扣庫存
    for iid, n in need.items():
        ing = ingredients[iid]
        ing.stock -= n
        ing.save(update_fields=["stock"])

    # 5. 財會：銷售收入
    Transaction.objects.create(
        kind=Transaction.INCOME, category=Transaction.SALES,
        amount=total, note=f"訂單 #{order.id}",
    )
    return order


# =====================================================================
# 2. 打卡
# =====================================================================
def clock_in(employee):
    """上班打卡。已經有「未下班」的紀錄就拒絕（防重複打卡）。"""
    if Attendance.objects.filter(employee=employee, clock_out__isnull=True).exists():
        raise ValueError("你已經打過上班卡了，請先下班打卡")
    try:
        return Attendance.objects.create(employee=employee, clock_in=timezone.now())
    except IntegrityError:
        # 兩次請求同時進來時，資料庫的唯一限制會擋下第二筆
        raise ValueError("你已經打過上班卡了，請先下班打卡")


def clock_out(employee):
    """下班打卡。必須有一筆「未下班」的紀錄，否則拒絕。"""
    shift = Attendance.objects.filter(employee=employee, clock_out__isnull=True).first()
    if shift is None:
        raise ValueError("目前沒有上班中的紀錄，請先上班打卡")
    shift.clock_out = timezone.now()
    shift.save(update_fields=["clock_out"])
    return shift


# =====================================================================
# 3. 月份工具、工時與薪資
# =====================================================================
def current_month():
    """本月，格式 'YYYY-MM'（以本地時區為準）。"""
    return timezone.localdate().strftime("%Y-%m")


def parse_month(ym):
    """
    把 'YYYY-MM' 轉成 (年, 月)。格式不對就退回本月，
    這樣使用者亂改網址 ?month=xxx 也不會造成錯誤頁面。
    """
    try:
        y, m = (int(x) for x in ym.split("-"))
        if 2000 <= y <= 2100 and 1 <= m <= 12:
            return y, m
    except (ValueError, AttributeError):
        pass
    today = timezone.localdate()
    return today.year, today.month


def month_attendances(ym):
    """某月份的打卡紀錄。班次歸屬以「上班時間」所在月份為準（跨午夜、跨月都算上班那天）。"""
    y, m = parse_month(ym)
    return Attendance.objects.filter(clock_in__year=y, clock_in__month=m)


def hours_by_employee(ym):
    """
    回傳 {員工id: 該月總工時(Decimal, 小時)}。
    只計算「已下班」的班次；沒下班的不算（結算薪資前會先檢查並擋下）。
    """
    seconds = defaultdict(float)
    for a in month_attendances(ym).filter(clock_out__isnull=False):
        seconds[a.employee_id] += (a.clock_out - a.clock_in).total_seconds()
    return {
        eid: (Decimal(str(s)) / 3600).quantize(Decimal("0.01"))
        for eid, s in seconds.items()
    }


def month_pay(employee, hours):
    """月薪制：固定月薪；時薪制：時薪 × 當月工時（四捨五入到整數元）。"""
    if employee.pay_type == Employee.MONTHLY:
        return employee.monthly_salary
    return round(employee.hourly_wage * hours, 0)


# =====================================================================
# 4. 月度總表
# =====================================================================
def month_options():
    """月報表下拉選單：有資料的月份 + 本月，新到舊。"""
    months = {current_month()}
    for d in Transaction.objects.dates("date", "month"):
        months.add(d.strftime("%Y-%m"))
    for d in Attendance.objects.datetimes("clock_in", "month"):
        months.add(d.strftime("%Y-%m"))
    return sorted(months, reverse=True)


def monthly_report(ym):
    """
    組出某月份的總表資料（給 report.html 用）：
      - 財會：營收、進貨成本、毛利、薪資支出、淨利（來自 Transaction）
      - 銷量：每種飲品的杯數與營收（來自 OrderItem）
      - 人資：每位員工的工時與應發薪資（來自 Attendance）
    注意：「薪資支出」是已結算並寫入財會的金額；「應發」是依工時算出的金額，
    兩者在結算前會不同。
    """
    y, m = parse_month(ym)
    ym = f"{y:04d}-{m:02d}"

    # --- 財會 ---
    tx = Transaction.objects.filter(date__year=y, date__month=m)

    def total(qs):
        return qs.aggregate(s=Sum("amount"))["s"] or 0

    income = total(tx.filter(kind=Transaction.INCOME))
    purchase = total(tx.filter(category=Transaction.PURCHASE))
    salary = total(tx.filter(category=Transaction.SALARY))

    # --- 銷量（依杯數由高到低） ---
    products = list(
        OrderItem.objects.filter(order__created_at__year=y, order__created_at__month=m)
        .values(name=F("product__name"))
        .annotate(cups=Sum("quantity"), revenue=Sum(F("quantity") * F("unit_price")))
        .order_by("-cups")
    )
    top_cups = products[0]["cups"] if products else 0
    for p in products:
        p["pct"] = int(p["cups"] * 100 / top_cups)  # 長條圖寬度（%）

    # --- 人資 ---
    hours = hours_by_employee(ym)
    employees = []
    for e in Employee.objects.order_by("id"):
        h = hours.get(e.id, Decimal(0))
        employees.append({"e": e, "hours": h, "due": month_pay(e, h)})

    return {
        "month": ym,
        "income": income, "purchase": purchase, "gross": income - purchase,
        "salary": salary, "net": income - purchase - salary,
        "orders": Order.objects.filter(created_at__year=y, created_at__month=m).count(),
        "cups": sum(p["cups"] for p in products),
        "products": products,
        "top": products[0] if products else None,
        "employees": employees,
        "total_hours": sum((r["hours"] for r in employees), Decimal(0)),
        "total_due": sum(r["due"] for r in employees),
    }
