from contextvars import ContextVar

SUPPORTED = ("ru", "kk", "en")
_current = ContextVar("kezek_lang", default="ru")


def current_lang():
    return _current.get()


def pick(obj, field):
    base = getattr(obj, field)
    lang = _current.get()
    if lang == "ru":
        return base
    value = (obj.translations or {}).get(lang, {}).get(field)
    return value or base


class LanguageMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        raw = request.GET.get("lang") or request.headers.get("Accept-Language", "")
        code = raw.split(",")[0].split("-")[0].strip().lower()
        token = _current.set(code if code in SUPPORTED else "ru")
        try:
            return self.get_response(request)
        finally:
            _current.reset(token)
