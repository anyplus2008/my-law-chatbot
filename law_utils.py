import requests, zipfile, re
from io import BytesIO
from xml.sax.saxutils import escape

def _call_law_api(endpoint: str, params: dict) -> str:
    base = "http://" + "www.law.go.kr/DRF/"
    return requests.get(base + endpoint, params=params).text

def create_law_tools(public_key: str, oc_id: str):
    def search_law(keyword: str) -> str:
        """관련 법령 목록 조회"""
        url = "http://" + "apis.data.go.kr/1170000/law/lawSearchList.do"
        params = {"serviceKey": public_key, "target": "law", "query": keyword, "numOfRows": "5", "pageNo": "1", "type": "JSON"}
        return requests.get(url, params=params).text

    def search_moef_interpretation(keyword: str) -> str:
        """기획재정부 예규/법령해석 목록 조회"""
        return _call_law_api("lawSearch.do", {"OC": oc_id, "target": "moefCgmExpc", "type": "JSON", "search": "2", "query": keyword, "display": "5", "page": "1"})

    def get_moef_interpretation_detail(expc_id: str) -> str:
        """기획재정부 법령해석 본문 조회"""
        return _call_law_api("lawService.do", {"OC": oc_id, "target": "moefCgmExpc", "type": "JSON", "ID": expc_id})

    def search_tax_tribunal_decisions(keyword: str) -> str:
        """조세심판원 결정례 목록 조회"""
        return _call_law_api("lawSearch.do", {"OC": oc_id, "target": "ttSpecialDecc", "type": "JSON", "search": "2", "query": keyword, "display": "5", "page": "1", "sort": "ddes"})

    def get_tax_tribunal_detail(decision_id: str) -> str:
        """조세심판원 결정례 본문 조회"""
        return _call_law_api("lawService.do", {"OC": oc_id, "target": "ttSpecialDecc", "type": "JSON", "ID": decision_id})

    def search_precedents(keyword: str) -> str:
        """법원 판례 목록 조회"""
        return _call_law_api("lawSearch.do", {"OC": oc_id, "target": "prec", "type": "JSON", "search": "2", "query": keyword, "display": "5", "page": "1", "sort": "ddes"})

    def get_precedent_detail(prec_id: str) -> str:
        """법원 판례 본문 조회"""
        return _call_law_api("lawService.do", {"OC": oc_id, "target": "prec", "type": "JSON", "ID": prec_id})

    return [search_law, search_moef_interpretation, get_moef_interpretation_detail, search_tax_tribunal_decisions, get_tax_tribunal_detail, search_precedents, get_precedent_detail]

def make_clean_docx(title: str, messages: list) -> bytes:
    def line_to_xml(line: str, is_title: bool = False) -> str:
        clean = line.strip()
        if not clean or clean == "---":
            return "<w:p/>"
        bold_line, sz = is_title, ("32" if is_title else "21")
        if clean.startswith("### "):
            clean, bold_line, sz = clean[4:], True, "25"
        elif clean.startswith("## "):
            clean, bold_line, sz = clean[3:], True, "28"
        elif clean.startswith("# "):
            clean, bold_line, sz = clean[2:], True, "30"
        elif clean.startswith("- "):
            clean = "• " + clean[2:]

        runs = []
        for p in re.split(r"(\*\*.*?\*\*)", clean):
            if not p:
                continue
            is_b, txt = bold_line, p
            if p.startswith("**") and p.endswith("**") and len(p) > 4:
                is_b, txt = True, p[2:-2]
            b_tag = "<w:b/>" if is_b else ""
            runs.append(f'<w:r><w:rPr><w:rFonts w:ascii="맑은 고딕" w:eastAsia="맑은 고딕" w:hAnsi="맑은 고딕"/>{b_tag}<w:sz w:val="{sz}"/><w:szCs w:val="{sz}"/></w:rPr><w:t xml:space="preserve">{escape(txt)}</w:t></w:r>')
        return f'<w:p><w:pPr><w:spacing w:after="120" w:line="276" w:lineRule="auto"/></w:pPr>{"".join(runs)}</w:p>'

    body_xml = [line_to_xml(f"법령·예규·심판례·판례 검토 보고서: {title}", is_title=True), "<w:p/>"]
    for m in messages:
        header = "■ 질문 내용" if m["role"] == "user" else "■ AI 법률·조세 검토 답변"
        body_xml.append(line_to_xml(header, is_title=True))
        for ln in m["content"].splitlines():
            body_xml.append(line_to_xml(ln))
        body_xml.append("<w:p/>")

    s = "http://" + "schemas.openxmlformats.org/"
    w_ns = s + "wordprocessingml/2006/main"
    ct_ns = s + "package/2006/content-types"
    rel_ns = s + "package/2006/relationships"
    doc_rel = s + "officeDocument/2006/relationships/officeDocument"

    doc_xml = f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document xmlns:w="{w_ns}"><w:body>{"".join(body_xml)}</w:body></w:document>'
    content_types = f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="{ct_ns}"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>'
    rels = f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="{rel_ns}"><Relationship Id="rId1" Type="{doc_rel}" Target="word/document.xml"/></Relationships>'

    buf = BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types.encode("utf-8"))
        zf.writestr("_rels/.rels", rels.encode("utf-8"))
        zf.writestr("word/document.xml", doc_xml.encode("utf-8"))
    return buf.getvalue()

def make_txt(title: str, messages: list) -> str:
    lines = [f"=== 법령·예규·심판례·판례 검토 보고서: {title} ===\n"]
    for m in messages:
        tag = "[질문]" if m["role"] == "user" else "[AI 검토 답변]"
        lines.append(f"{tag}\n{m['content']}\n" + "-" * 40 + "\n")
    return "\n".join(lines)
