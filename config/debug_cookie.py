# config/debug_cookie.py
from django.conf import settings
from django.http import HttpResponseForbidden
from django.middleware.csrf import _unmask_cipher_token  # Django 私有函式，僅除錯用

class CookieDebugMiddleware:
    """
    除錯用：印出每個請求帶了哪些 cookie、是誰、結果如何。
    只印前 6 碼。問題解決後請整個移除。
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        sid = request.COOKIES.get("sessionid", "")[:6] or "無"
        token = request.COOKIES.get("csrftoken", "")[:6] or "無"
        before = str(request.user)  # 進入 view 之前的身分

        response = self.get_response(request)

        print(
            f"[DEBUG] {request.method} {request.path} -> {response.status_code} | "
            f"user={before} | sessionid={sid} csrftoken={token} | "
            f"回寫 cookie={list(response.cookies.keys())} | "
            f"origin={request.headers.get('Origin')}"
        )
        return response

def csrf_failure(request, reason=""):
    """CSRF 失敗時印出原因與收到的資料。問題解決後請移除。"""
    cookie = request.COOKIES.get(settings.CSRF_COOKIE_NAME, "")
    token = request.POST.get("csrfmiddlewaretoken", "")

    # 表單 token 是「遮罩後」的 64 碼，每次長得不同，要還原才能和 cookie 比對
    match = len(token) == 64 and _unmask_cipher_token(token) == cookie

    print(
        f"[CSRF] 原因={reason}\n"
        f"       表單 token 長度={len(token)} 與 cookie 相符={match}\n"
        f"       收到的欄位={list(request.POST.keys())} "
        f"CONTENT_LENGTH={request.META.get('CONTENT_LENGTH')}\n"
        f"       host={request.get_host()} referer={request.headers.get('Referer')}"
    )
    return HttpResponseForbidden(f"CSRF 失敗：{reason}")