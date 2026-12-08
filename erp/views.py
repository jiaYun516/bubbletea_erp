from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import F, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .models import Employee, Ingredient, Order, OrderItem, Payroll, Product, Transaction
from .permissions import ACCT, BOSS, STAFF, role_required
from .services import (
    clock_in, clock_out, current_month, hours_by_employee, month_attendances,
    month_options, month_pay, monthly_report, place_order,
)


# ---------- 行銷：POS 點單 + 熱銷統計 ----------
@login_required
def pos(request):
    products = Product.objects.order_by("id")

    if request.method == "POST":
        items = {}
        for p in products:
            raw = request.POST.get(f"qty_{p.id}", "").strip()
            if raw.isdigit() and int(raw) > 0:
                items[p.id] = int(raw)
        if not items:
            messages.error(request, "請至少選一杯飲品")
        else:
            try:
                order = place_order(request.user, items)
                messages.success(
                    request, f"訂單 #{order.id} 已送出：共 {sum(items.values())} 杯，合計 ${order.total}"
                )
            except ValueError as e:
                messages.error(request, str(e))
        return redirect("pos")

    rank = list(
        OrderItem.objects.values(name=F("product__name"))
        .annotate(cups=Sum("quantity")).order_by("-cups")[:10]
    )
    top = rank[0]["cups"] if rank else 0
    for r in rank:
        r["pct"] = int(r["cups"] * 100 / top)

    return render(request, "erp/pos.html", {
        "products": products,
        "rank": rank,
        "recent": Order.objects.prefetch_related("items__product").order_by("-id")[:5],
        "low_count": Ingredient.objects.filter(stock__lte=F("safety_stock")).count(),
    })


# ---------- 生產製造：庫存 ----------
@role_required(BOSS, STAFF)
def inventory(request):
    ingredients = Ingredient.objects.order_by("id")
    return render(request, "erp/inventory.html", {
        "ingredients": ingredients,
        "low_count": sum(1 for i in ingredients if i.is_low),
    })


@role_required(BOSS)
@require_POST
def restock(request, pk):
    """叫貨：補庫存，同時寫入財會「進貨成本」。"""
    ing = get_object_or_404(Ingredient, pk=pk)
    cost = int(round(ing.reorder_qty * ing.unit_cost))
    with transaction.atomic():
        ing.stock += ing.reorder_qty
        ing.save(update_fields=["stock"])
        Transaction.objects.create(
            kind=Transaction.EXPENSE, category=Transaction.PURCHASE, amount=cost,
            note=f"叫貨 {ing.name} {ing.reorder_qty:.0f}{ing.unit}",
        )
    messages.success(request, f"已叫貨 {ing.name}，進貨成本 ${cost} 已記入財會")
    return redirect("inventory")


# ---------- 財會：累計總覽 ----------
def _sum(qs):
    return qs.aggregate(s=Sum("amount"))["s"] or 0


@role_required(BOSS, ACCT)
def finance(request):
    income = _sum(Transaction.objects.filter(kind=Transaction.INCOME))
    purchase = _sum(Transaction.objects.filter(category=Transaction.PURCHASE))
    salary = _sum(Transaction.objects.filter(category=Transaction.SALARY))
    gross = income - purchase          # 毛利 = 營收 - 進貨成本
    net = gross - salary               # 淨利 = 毛利 - 薪資
    return render(request, "erp/finance.html", {
        "income": income, "purchase": purchase, "salary": salary,
        "gross": gross, "net": net,
        "recent": Transaction.objects.order_by("-id")[:20],
    })


# ---------- 財會 + 行銷 + 人資：月度總表 ----------
@role_required(BOSS, ACCT)
def report(request):
    """可用下拉選單切換月份；資料彙整的邏輯在 services.monthly_report。"""
    data = monthly_report(request.GET.get("month", ""))
    months = sorted(set(month_options()) | {data["month"]}, reverse=True)
    return render(request, "erp/report.html", {"r": data, "months": months})


# ---------- 人資：打卡（所有登入者，只能打自己的卡） ----------
@login_required
def clock(request):
    # 用登入帳號找對應的員工；沒綁定員工的帳號（例如會計、超管）不能打卡
    emp = Employee.objects.filter(user=request.user).first()
    if emp is None:
        return render(request, "erp/clock.html", {"emp": None})

    if request.method == "POST":
        try:
            if request.POST.get("action") == "in":
                shift = clock_in(emp)
                t = timezone.localtime(shift.clock_in).strftime("%H:%M")
                messages.success(request, f"上班打卡成功：{t}")
            elif request.POST.get("action") == "out":
                shift = clock_out(emp)
                messages.success(request, f"下班打卡成功，本班工時 {shift.hours} 小時")
        except ValueError as e:
            messages.error(request, str(e))
        return redirect("clock")

    ym = current_month()
    return render(request, "erp/clock.html", {
        "emp": emp,
        "open_shift": emp.attendances.filter(clock_out__isnull=True).first(),
        "recent": emp.attendances.all()[:10],
        "month": ym,
        "hours": hours_by_employee(ym).get(emp.id, Decimal("0")),
    })


# ---------- 人資：工時總覽與薪資結算（店長） ----------
@role_required(BOSS)
def hr(request):
    ym = current_month()
    open_shifts = month_attendances(ym).filter(clock_out__isnull=True).select_related("employee")

    if request.method == "POST":
        # 邊界檢查：有人還沒打下班卡，工時算不準，不能結算
        if open_shifts:
            names = "、".join(sorted({a.employee.name for a in open_shifts}))
            messages.error(request, f"尚有未下班打卡：{names}。請先下班打卡，或到後台補正後再結算")
            return redirect("hr")

        hours = hours_by_employee(ym)
        done = set(Payroll.objects.filter(month=ym).values_list("employee_id", flat=True))
        count = total = 0
        with transaction.atomic():
            for e in Employee.objects.exclude(id__in=done):
                amt = month_pay(e, hours.get(e.id, Decimal("0")))
                Payroll.objects.create(employee=e, month=ym, amount=amt)
                Transaction.objects.create(
                    kind=Transaction.EXPENSE, category=Transaction.SALARY,
                    amount=amt, note=f"{ym} 薪資 {e.name}",
                )
                count += 1
                total += amt
        if count:
            messages.success(request, f"已結算 {count} 位員工，共 ${total}，已記入財會")
        else:
            messages.error(request, f"{ym} 薪資已全部結算過")
        return redirect("hr")

    hours = hours_by_employee(ym)
    done = set(Payroll.objects.filter(month=ym).values_list("employee_id", flat=True))
    rows = []
    for e in Employee.objects.order_by("id"):
        h = hours.get(e.id, Decimal("0"))
        rows.append({"e": e, "hours": h, "pay": month_pay(e, h), "settled": e.id in done})
    return render(request, "erp/hr.html", {
        "month": ym, "rows": rows,
        "all_settled": all(r["settled"] for r in rows) if rows else True,
        "total": sum(r["pay"] for r in rows),
        "open_names": sorted({a.employee.name for a in open_shifts}),
    })
