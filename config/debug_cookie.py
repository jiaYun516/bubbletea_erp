# config/debug_cookie.py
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