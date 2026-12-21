"""Deterministic, offline organization for explicitly supplied public sources."""
from datetime import date
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode
import ipaddress
import re

MAX_RECORDS = 100
TEXT_LIMIT = 2000
DOI = re.compile(r"10\.\d{4,9}/[^\s]+", re.I)
TRACKING = {"fbclid","gclid","mc_cid","mc_eid"}
KINDS = {"primary","secondary","tertiary","unknown"}

def clean(value: str, name: str, limit: int = TEXT_LIMIT) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{name} must be text")
    if any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise ValueError(f"{name} contains control characters")
    value = " ".join(value.split())
    if len(value) > limit:
        raise ValueError(f"{name} exceeds {limit} characters")
    return value

def normalize_url(value: str) -> str:
    """Identity normalization only; does not resolve or visit a location."""
    if not isinstance(value, str):
        raise ValueError("URL must be text")
    if re.search(r"%(?![0-9a-fA-F]{2})", value):
        raise ValueError("Malformed percent escape")
    if len(value) > 2048 or any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in value) or "\\" in value:
        raise ValueError("Invalid URL whitespace, size, or control characters")
    try:
        p = urlsplit(value)
        if p.scheme.lower() not in ("http","https") or p.username is not None or p.password is not None or not p.hostname:
            raise ValueError("URL must be HTTP(S), public hostname, and contain no credentials")
        host = p.hostname.encode("idna").decode("ascii").lower().rstrip(".")
        try:
            ipaddress.ip_address(host)
        except ValueError:
            pass
        else:
            raise ValueError("Numeric hosts are not supported")
        if "." not in host or host.endswith((".local",".localhost",".internal",".test",".invalid",".example")) or not all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", x) for x in host.split(".")):
            raise ValueError("A public-style domain name is required")
        port = p.port
        if port not in (None, 80 if p.scheme.lower() == "http" else 443):
            raise ValueError("Nonstandard ports are not supported")
        query = urlencode([(k,v) for k,v in parse_qsl(p.query, keep_blank_values=True, max_num_fields=100, errors="strict") if not k.casefold().startswith("utm_") and k.casefold() not in TRACKING])
        return urlunsplit((p.scheme.lower(),host,p.path or "/",query,""))
    except (UnicodeError, ValueError) as e:
        raise ValueError(str(e)) from None

def normalize_doi(value: str) -> str:
    value = clean(value,"doi",512)
    if value.lower().startswith("doi:"):
        value = value[4:].strip()
    elif value.lower().startswith("https://doi.org/"):
        value = value[16:]
    if not DOI.fullmatch(value):
        raise ValueError("Invalid DOI syntax")
    return value.lower()

def parse_date(value: str) -> date:
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError("Use a calendar date YYYY-MM-DD")
    return date.fromisoformat(value)

def normalize_record(record: dict) -> dict:
    if not isinstance(record,dict):
        raise ValueError("Each record must be an object")
    unknown = set(record) - {"title","url","doi","publisher","published","kind","summary","claim"}
    if unknown:
        raise ValueError("Unknown fields: " + ", ".join(sorted(unknown)))
    result = {key:clean(record.get(key,""),key,512 if key in ("title","publisher","claim") else TEXT_LIMIT) for key in ("title","publisher","summary","claim")}
    if not result["title"]:
        raise ValueError("Source title required")
    result["url"] = normalize_url(record["url"]) if record.get("url") not in (None, "") else ""
    result["doi"] = normalize_doi(record["doi"]) if record.get("doi") not in (None, "") else ""
    if not (result["url"] or result["doi"]):
        raise ValueError("URL or DOI required")
    if result["url"].startswith("https://doi.org/"):
        implied = normalize_doi(result["url"])
        if result["doi"] and result["doi"] != implied:
            raise ValueError("DOI conflicts with the DOI URL")
        result["doi"] = implied
    result["published"] = parse_date(record["published"]).isoformat() if record.get("published") not in (None, "") else ""
    result["kind"] = clean(record.get("kind","unknown"),"kind",32).lower()
    if result["kind"] not in KINDS:
        raise ValueError("kind must be primary, secondary, tertiary, or unknown")
    return result

def organize(records: list[dict]) -> dict:
    if not isinstance(records,list) or not 1 <= len(records) <= MAX_RECORDS:
        raise ValueError("Provide 1–100 source records")
    normalized = [normalize_record(r) for r in records]
    # Connected components capture bridging records sharing a DOI or URL.
    roots = list(range(len(normalized)))
    def root(i):
        while roots[i] != i:
            i=roots[i]
        return i
    ids={}
    for i,r in enumerate(normalized):
        for key in ("doi","url"):
            if not r[key]: continue
            t=(key,r[key])
            if t in ids:
                a,b=root(i),root(ids[t])
                roots[max(a,b)]=min(a,b)
            ids[t]=i
    groups={}
    for i,r in enumerate(normalized):
        groups.setdefault(root(i),[]).append((i,r))
    output=[]
    for members in groups.values():
        fields = {}
        conflicts={}
        for field in normalized[0]:
            values=list(dict.fromkeys(r[field] for _,r in members if r[field] and (field!="kind" or r[field]!="unknown")))
            fields[field]=values[0] if values else ("unknown" if field=="kind" else "")
            if len(values)>1: conflicts[field]=values
        output.append({"record":fields,"member_indexes":[i for i,_ in members],"conflicts":conflicts})
    return {"input_count":len(records),"unique_count":len(output),"duplicate_count":len(records)-len(output),"groups":output,"verification":"Metadata supplied by caller; no source was retrieved or fact-checked."}

def citation(record: dict) -> str:
    r=normalize_record(record)
    return f"{r['title']}. {r['publisher'] or 'Publisher not supplied'}. {r['published'] or 'Date not supplied'}. {('https://doi.org/'+r['doi']) if r['doi'] else r['url']}"

def recency(records: list[dict], as_of: str, max_age_days: int=365) -> dict:
    if not isinstance(max_age_days,int) or isinstance(max_age_days,bool) or not 1 <= max_age_days <= 36500:
        raise ValueError("max_age_days must be 1–36500")
    today=parse_date(as_of)
    result=organize(records)
    items=[]
    for group in result["groups"]:
        r=group["record"]
        date_conflict = "published" in group["conflicts"]
        age=(today-parse_date(r["published"])).days if r["published"] and not date_conflict else None
        status="conflicting" if date_conflict else "missing" if age is None else "future" if age<0 else "stale" if age>max_age_days else "recent"
        gaps=[key for key in ("publisher","published","summary","claim") if not r[key]]
        if r["kind"]=="unknown": gaps.append("kind")
        items.append({"title":r["title"],"member_indexes":group["member_indexes"],"age_days":age,"recency":status,"missing_metadata":gaps,"metadata_conflicts":list(group["conflicts"])})
    return {"as_of":as_of,"max_age_days":max_age_days,"items":items,"note":"Recency and completeness do not establish credibility or prove claims."}

def md(value: str) -> str:
    # Prevent caller-supplied text from becoming Markdown or HTML.
    return "".join("&#"+str(ord(c))+";" if c in "&<>|[]()*_`!#\\~" else c for c in value)

def evidence_table(records: list[dict]) -> str:
    result=organize(records)
    lines=["# Evidence inventory","","Caller-supplied metadata only; sources were not retrieved or verified.","","| Source | Publisher | Date | Type | Claim | Summary | Identifier | Conflicts |","| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for group in result["groups"]:
        r=group["record"]
        values=[r["title"],r["publisher"],r["published"],r["kind"],r["claim"],r["summary"],r["doi"] or r["url"],", ".join(group["conflicts"])]
        lines.append("| "+" | ".join(md(v) if v else "Not supplied" for v in values)+" |")
    return "\n".join(lines)+"\n"
