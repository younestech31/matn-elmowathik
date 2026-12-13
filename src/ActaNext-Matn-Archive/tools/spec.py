#!/usr/bin/env python3
"""Generate the five-operation, OpenAPI 3.1 archive overlay. Does not include inherited Flow routes."""

from pathlib import Path
import sys, json


def obj(**fields):
    return {
        "type": "object",
        "additionalProperties": False,
        "required": list(fields),
        "properties": fields,
    }


def ref(k):
    return {"$ref": "#/components/schemas/" + k}


def pat(p):
    return {"type": "string", "pattern": p}


def one(*args):
    return {"oneOf": list(args)}


def values(s):
    return {"type": "string", "enum": s.split()}


def text(m, n):
    return {"type": "string", "minLength": m, "maxLength": n}


def num(a=0, b=None):
    return {"type": "integer", "minimum": a, **({"maximum": b} if b is not None else {})}


def arr(item, m=0, n=None):
    return {"type": "array", "items": item, "minItems": m, **({"maxItems": n} if n is not None else {})}


def fixed(v):
    return {"const": v}


def action(op, fields):
    return obj(op=values(op), data=fields)


def answer(schema):
    return {"application/json": {"schema": schema}}


def hdr(s):
    return {"required": True, "schema": s}


def spec():
    key = pat("^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$")
    sha = pat("^[a-f0-9]{64}$")
    tag = pat('^"axr1\\.[a-f0-9]{64}"$')
    no = {"type": "null"}
    boolean = {"type": "boolean"}
    s = {"type": "string"}
    info = {}
    staff = values("writer reviewer")
    office = values("oran tlemcen")
    kind = values("property deposit money notice other")
    state = values("queued draft review approved returned failed held")
    cfg = ref("Settings")
    why = {**text(6, 180), "description": "حرف واحد على الأقل؛ دون محددات وسوم أو محارف تحكم."}
    title = {**text(3, 90), "description": "عنوان وصفي في سطر واحد دون < أو >، يتضمن حرفاً أو رقماً."}
    info["Settings"] = obj(
        lang=values("ara+fra ara fra"),
        layout=values("auto block"),
        turn={"enum": [0, 90, 180, 270]},
        deskew=boolean,
    )
    info["Query"] = obj(
        term={**text(0, 110), "description": "حتى 12 كلمة بعد التطبيع، أو سلسلة فارغة. لا يُقبل سطر ثانٍ."},
        phrase=boolean,
    )

    def source(k, v):
        return obj(**{"from": values(k), "source": v}, title=title, kind=kind, settings=cfg)

    info["Intake"] = one(
        source("sample evidence", key),
        source("refs work", sha),
        source(
            "scan",
            {
                **text(56, 5333336),
                "contentEncoding": "base64",
                "description": "Base64 قياسي، من 40 إلى 4000000 بايت بعد الفك، في المختبر الخاص فقط.",
            },
        ),
    )
    submitted = obj(checked=fixed(True), pages=arr(text(2, 14000), 1, 5))
    ack = obj(checked=fixed(True))
    reason = obj(reason=why)
    retry = obj(settings=cfg, reason=why)
    info["Edit"] = one(
        action("submit", submitted),
        action("approve", ack),
        action("cancel return hold restore reopen", reason),
        action("retry", retry),
    )
    info["Receipt"] = obj(id=key, n=num(1, 52), state=state, tag=tag)
    info["Problem"] = obj(code=s, message=s, trace=s, fields=one({"type": "array"}, {"type": "object"}))
    info["Source"] = obj(type=values("sample scan evidence refs work"), key=key, pin=one(sha, no))
    common = dict(
        id=key,
        folder=key,
        ref=pat("^ACT-[0-9]{4}-[0-9]{4,10}$"),
        office=office,
        title=title,
        kind=kind,
        type=values("png jpg pdf"),
        bytes=num(40, 4000000),
        sha=sha,
        source=ref("Source"),
    )
    info["Metadata"] = obj(schema=fixed("AXR-DOC/1"), **common)
    at = pat("^20[0-9]{2}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\\.[0-9]{3}Z$")
    stats = obj(words=num(), low=num(), empty=num(), quality=one(num(0, 100), no))
    info["Hit"] = obj(
        **common,
        n=num(1, 52),
        tag=tag,
        at=at,
        state=state,
        settings=cfg,
        count=num(0, 5),
        tries=num(1, 4),
        problem=one(s, no),
        stats=stats,
        corrected=boolean,
        stale=boolean,
        rank=num(),
        snippet=s,
        page={**num(0, 4), "description": "صفر لأول صفحة؛ قد تكون المطابقة في العنوان فقط."},
    )
    flow = obj(last=sha, seq=num(1), kinds=arr(values("refs work"), 1, 2))
    evidence = obj(folder=key, id=key, name=s, sha=sha)
    info["Folder"] = obj(
        required=arr(s),
        missing=arr(s),
        id=key,
        ref=s,
        address=s,
        archived=boolean,
        evidence=arr(evidence),
        flow=one(flow, no),
    )
    info["Board"] = obj(
        items=arr(ref("Hit"), 0, 32),
        folders=arr(ref("Folder"), 0, 100),
        reminders=arr(obj(folder=key, kind=key, due=s, late=boolean)),
        scannerConfigured=boolean,
        allowFiles=boolean,
        office=office,
        actor=key,
        duty=staff,
    )
    info["Word"] = {
        "type": "array",
        "minItems": 6,
        "maxItems": 6,
        "prefixItems": [
            text(1, 240),
            num(0, 1969),
            num(0, 1969),
            num(1, 1970),
            num(1, 1970),
            num(0, 100),
        ],
        "items": False,
        "description": "[texte, x, y, largeur, hauteur, confiance] — image redressée, origine en haut à gauche.",
    }
    info["Reading"] = obj(
        engine=s,
        sha=sha,
        pages=arr(
            obj(
                w=num(64, 1970),
                h=num(64, 1970),
                angle=num(-500, 500),
                image=sha,
                lines=arr(arr(ref("Word"), 1, 1600), 0, 1600),
            ),
            1,
            5,
        ),
    )

    def event(ops, who, role, body):
        return obj(
            meta=sha,
            seq=num(1, 52),
            prev=one(sha, no),
            op=values(ops),
            at=at,
            by=values(who),
            role=fixed(role),
            command=key,
            data=body,
            sha=sha,
        )

    info["Event"] = one(
        event("add", "writer writer2", "writer", obj(settings=cfg)),
        event("retry", "writer writer2", "writer", retry),
        event("cancel", "writer writer2", "writer", reason),
        event("submit", "writer writer2", "writer", submitted),
        event("approve", "reviewer", "reviewer", ack),
        event("return hold restore reopen", "reviewer", "reviewer", reason),
        event("read", "engine", "worker", ref("Reading")),
        event("fail", "engine", "worker", obj(code=s)),
    )
    info["Record"] = obj(meta=ref("Metadata"), events=arr(ref("Event"), 1, 52))
    info["Open"] = obj(
        record=ref("Record"),
        photos=arr({**s, "contentEncoding": "base64", "contentMediaType": "image/jpeg"}, 0, 5),
        stale=boolean,
        tag=tag,
    )
    paths = {}
    base = "/dossiers/{dossier}/scans"
    item = base + "/{paper}"
    comments = {
        400: "مفتاح أو وسم أو ترميز مرفوض",
        401: "الجلسة غير متاحة",
        403: "الدور أو إدخال الملفات غير مسموح",
        404: "غير موجود في نطاق التكليف",
        409: "تعارض الحالة أو تكرار أو مصدر سابق أو إحلال نية",
        412: "تغيّر آخر قيد",
        413: "حجم الطلب",
        415: "نوع الطلب",
        422: "حقول أو ملف غير صالح",
        428: "شرط المراجعة مفقود",
        503: "الخدمة المحلية غير متاحة",
    }
    for path, method, op, summary, inp, out, code in [
        (
            "/archive/search",
            "post",
            "arFind",
            "بحث في الوثائق المكلّف بها المستخدم؛ لا يصنع إيصالًا",
            "Query",
            "Board",
            200,
        ),
        (base, "post", "arAdd", "أصل واحد وطابور قراءة. القبول ليس اعتمادًا.", "Intake", "Receipt", 202),
        (
            item,
            "get",
            "arOpen",
            "القيود والمعاينات الحالية. تحقّق من stale قبل أي تصرّف.",
            None,
            "Open",
            200,
        ),
        (item + "/original", "get", "arBytes", "بايتات الأصل المسموح به دون تحويل", None, None, 200),
        (item + "/events", "post", "arEdit", "إضافة قيد بشري مشروط بآخر وسم", "Edit", "Receipt", 200),
    ]:
        params = [
            {"in": "path", "name": k, **hdr(key)} for k in ("dossier", "paper") if "{" + k + "}" in path
        ]
        headers = {}
        write = op in ("arEdit", "arAdd")
        if write:
            params.append(
                {
                    "in": "header",
                    "name": "Idempotency-Key",
                    **hdr(key),
                    "description": "مفتاح فريد للأمر. يعيد التكرار الدقيق الإيصال الأصلي، لا الحالة الحالية.",
                }
            )
            headers["X-Command-Id"] = hdr(key)
        if op == "arEdit":
            params.append({"in": "header", "name": "If-Match", **hdr(tag)})
        if out in ("Receipt", "Open"):
            headers["ETag"] = hdr(tag)
        if not out:
            headers.update({"X-Bytes-SHA256": hdr(sha), "Content-Disposition": hdr(s)})
        content = (
            answer(ref(out)) if out else {t: {} for t in ["application/pdf", "image/jpeg", "image/png"]}
        )
        responses = {
            str(code): {
                "description": summary,
                "content": content,
                **({"headers": headers} if headers else {}),
            }
        }
        for z, whymsg in comments.items():
            if z in (412, 428) and op != "arEdit" or (z in (413, 415, 422) and not inp):
                continue
            responses[str(z)] = {"description": whymsg, "content": answer(ref("Problem"))}
        entry = {"operationId": op, "summary": summary, "parameters": params, "responses": responses}
        if inp:
            entry["requestBody"] = {"required": True, "content": answer(ref(inp))}
        paths[path] = {method: entry}
    return {
        "openapi": "3.1.0",
        "info": {
            "title": "مَتْن × ActaNext · الأرشيف التدريبي",
            "version": "1.0.0",
            "description": "امتداد لواجهة المختبر لا خدمة رسمية. النطاق من الجلسة. UTF-8، لا مفاتيح مكررة، ولا كسور. القواعد الدلالية والتجزئة في core/ledger.mjs. قيود السلاسل في التنفيذ بوحدات UTF-16.",
        },
        "servers": [{"url": "/api/v1"}],
        "security": [{"training": []}],
        "paths": paths,
        "components": {
            "securitySchemes": {
                "training": {
                    "type": "http",
                    "scheme": "bearer",
                    "description": "جلسة المكتب الموروثة. لا تضع رمزًا في العنوان.",
                }
            },
            "schemas": info,
        },
    }


if __name__ == "__main__":
    p = Path(sys.argv[1])
    body = json.dumps(spec(), ensure_ascii=False, indent=2) + "\n"
    if "--compare" in sys.argv:
        if p.read_text("utf8") != body:
            sys.exit("Specification changed")
    else:
        with p.open("x", encoding="utf8") as f:
            f.write(body)
    print("OK", len(spec()["paths"]), "paths,", len(spec()["components"]["schemas"]), "schemas")
