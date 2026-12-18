"""Fill a static text field in an isolated, non-submitting browser session."""
from urllib.parse import urlsplit
from .core import OperatorError
from .desktop import sha


def fill_form(page, url, label, value, checkpoint):
    checkpoint()
    reply=page.goto(url,wait_until="domcontentloaded",timeout=12000)
    checkpoint()
    if not reply or not reply.ok or page.url!=url:
        raise OperatorError("Form URL redirected or failed; review exact destination.")
    # Prevent any network request after navigation, in addition to disabled JS.
    page.route("**/*",lambda route:route.abort())
    field=page.get_by_label(label,exact=True)
    if field.count()!=1 or not field.is_visible() or not field.is_editable():
        raise OperatorError("Expected exactly one editable visible field.")
    field=field.and_(page.locator('input:not([type]), input[type="text" i], textarea'))
    if field.count()!=1:
        raise OperatorError("Only ordinary text inputs and textareas are supported.")
    checkpoint()
    field.fill(value,timeout=3000)
    checkpoint()
    if field.input_value(timeout=3000)!=value or page.url!=url:
        raise OperatorError("Filled value could not be verified.")
    return "verified", {"url_sha256":sha(url),"label_sha256":sha(label),
                        "value_sha256":sha(value),"submitted":False,"session":"temporary"}


def fill_fields(page, url, values, checkpoint):
    checkpoint()
    reply=page.goto(url,wait_until="domcontentloaded",timeout=12000)
    checkpoint()
    if not reply or not reply.ok or page.url!=url:
        raise OperatorError("Form URL redirected or failed; review exact destination.")
    page.route("**/*",lambda route:route.abort())
    fields=[]
    for label,value in values.items():
        checkpoint()
        field=page.get_by_label(label,exact=True)
        if field.count()!=1 or not field.is_visible() or not field.is_editable():
            raise OperatorError("A form label is missing, ambiguous or not editable.")
        field=field.and_(page.locator('input:not([type]), input[type="text" i], textarea'))
        if field.count()!=1:
            raise OperatorError("Only ordinary text inputs and textareas are supported.")
        fields.append((label,value,field))
    for _,value,field in fields:
        checkpoint()
        field.fill(value,timeout=3000)
    proofs=[]
    for label,value,field in fields:
        checkpoint()
        if field.input_value(timeout=3000)!=value or page.url!=url:
            raise OperatorError("Form value could not be verified.")
        proofs.append({"label_sha256":sha(label),"value_sha256":sha(value)})
    return "verified",{"url_sha256":sha(url),"fields":proofs,"submitted":False,"session":"temporary"}
