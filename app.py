import streamlit as st
from google import genai
from google.genai import types
import requests
import uuid
import tempfile
import os
import time

# 1. API 키 불러오기
GEMINI_API_KEY = st.secrets["GEMINI_API_KEY"]
PUBLIC_DATA_API_KEY = st.secrets["PUBLIC_DATA_API_KEY"]
LAW_OC_ID = st.secrets["LAW_OC_ID"]

# 2. 공공데이터 및 법제처 API 함수 (법령 + 기획재정부 예규/해석례 + 조세심판원 결정례 + 판례)
def search_law(keyword: str) -> str:
    """법령 이름이나 검색어를 입력받아 국가법령정보센터에서 관련 법령 목록을 조회합니다."""
    domain = "apis.data.go.kr"
    url = "http://" + domain + "/1170000/law/lawSearchList.do"
    params = {
        "serviceKey": PUBLIC_DATA_API_KEY,
        "target": "law",
        "query": keyword,
        "numOfRows": "5",
        "pageNo": "1",
        "type": "JSON"
    }
    return requests.get(url, params=params).text

def search_moef_interpretation(keyword: str) -> str:
    """키워드를 입력받아 재정경제부(기획재정부) 소관 법령해석 사례(예규/질의회신) 목록을 조회합니다."""
    domain = "www.law.go.kr"
    url = "http://" + domain + "/DRF/lawSearch.do"
    params = {
        "OC": LAW_OC_ID,
        "target": "moefCgmExpc",
        "type": "JSON",
        "search": "2",
        "query": keyword,
        "display": "5",
        "page": "1"
    }
    return requests.get(url, params=params).text

def get_moef_interpretation_detail(expc_id: str) -> str:
    """기획재정부 법령해석 일련번호(ID)를 입력받아 질의요지, 회답, 이유 본문을 조회합니다."""
    domain = "www.law.go.kr"
    url = "http://" + domain + "/DRF/lawService.do"
    params = {
        "OC": LAW_OC_ID,
        "target": "moefCgmExpc",
        "type": "JSON",
        "ID": expc_id
    }
    return requests.get(url, params=params).text

def search_tax_tribunal_decisions(keyword: str) -> str:
    """키워드를 입력받아 조세심판원 특별행정심판재결례(결정례) 목록을 최신순으로 조회합니다."""
    domain = "www.law.go.kr"
    url = "http://" + domain + "/DRF/lawSearch.do"
    params = {
        "OC": LAW_OC_ID,
        "target": "ttSpecialDecc",
        "type": "JSON",
        "search": "2",
        "query": keyword,
        "display": "5",
        "page": "1",
        "sort": "ddes"
    }
    return requests.get(url, params=params).text

def get_tax_tribunal_detail(decision_id: str) -> str:
    """조세심판원 재결례 일련번호(ID)를 입력받아 주문, 청구취지, 판단 이유 본문을 조회합니다."""
    domain = "www.law.go.kr"
    url = "http://" + domain + "/DRF/lawService.do"
    params = {
        "OC": LAW_OC_ID,
        "target": "ttSpecialDecc",
        "type": "JSON",
        "ID": decision_id
    }
    return requests.get(url, params=params).text

def search_precedents(keyword: str) -> str:
    """키워드를 입력받아 대법원 및 각급 법원의 판례 목록을 최신순으로 조회합니다."""
    domain = "www.law.go.kr"
    url = "http://" + domain + "/DRF/lawSearch.do"
    params = {
        "OC": LAW_OC_ID,
        "target": "prec",
        "type": "JSON",
        "search": "2",
        "query": keyword,
        "display": "5",
        "page": "1",
        "sort": "ddes"
    }
    return requests.get(url, params=params).text

def get_precedent_detail(prec_id: str) -> str:
    """판례 일련번호(ID)를 입력받아 판시사항, 판결요지, 참조조문, 판례내용 본문을 조회합니다."""
    domain = "www.law.go.kr"
    url = "http://" + domain + "/DRF/lawService.do"
    params = {
        "OC": LAW_OC_ID,
        "target": "prec",
        "type": "JSON",
        "ID": prec_id
    }
    return requests.get(url, params=params).text

# 3. 제미나이 역할 지침 (법령 + 예규 + 조세심판원 결정례 + 판례가 반드시 같이 나오도록 유도)
SYSTEM_INSTRUCTION = """
당신은 대한민국 세법·행정법 및 조세불복 실무에 정통한 법률·조세 전문 AI 어시스턴트입니다.
사용자의 질문이나 첨부 문서에 답변할 때 다음 원칙을 반드시 따르세요:

1. 입체적 근거 조회: 질문의 핵심 쟁점 키워드를 도출하여 반드시 아래 도구들을 함께 호출해 관련 근거를 모두 확인하세요.
   - 관련 법령 (`search_law`)
   - 기획재정부 법령해석/예규 (`search_moef_interpretation` 및 상세 본문)
   - 조세심판원 결정례 (`search_tax_tribunal_decisions` 및 상세 본문)
   - 법원 판례 (`search_precedents` 및 상세 본문)
2. 구조화된 답변 출력: 답변은 가독성 있게 아래 항목별로 구분하여 정리하세요.
   - **[핵심 검토 요약]**
   - **[관련 법령]** (조문 및 핵심 내용)
   - **[기획재정부 예규·법령해석]** (문서번호/일자 및 요지)
   - **[조세심판원 결정례]** (청구번호/의결일자 및 판단 요지)
   - **[법원 판례]** (사건번호/선고일자 및 판시사항·판결요지)
   - **[실무 시사점 및 보완 방향]** (첨부 문서가 있는 경우 문서 내용과 대조하여 구체적 대응 방안 제시)
3. 특정 카테고리에서 검색 결과가 없는 경우 임의로 지어내지 말고 "해당 키워드로 조회된 최신 사례가 없습니다"라고 명확히 밝히세요.
"""

# 4. 대화 세션 및 누적 파일 상태 초기화
if "chat_sessions" not in st.session_state:
    first_id = str(uuid.uuid4())
    st.session_state.chat_sessions = {
        first_id: {"title": "새 법령·판례 검색", "messages": []}
    }
    st.session_state.current_session_id = first_id

if "stored_files" not in st.session_state:
    st.session_state.stored_files = {}

if "uploader_key" not in st.session_state:
    st.session_state.uploader_key = 0

# 5. 웹 화면(UI) 구성
st.title("⚖️ 나만의 법령·예규·심판례·판례 제미나이")
st.caption("국가법령정보센터(법령·기획재정부 해석례·조세심판원 결정례·판례) 실시간 연동")

# 왼쪽 사이드바
with st.sidebar:
    if st.button("➕ 새 질문 시작하기", use_container_width=True):
        new_id = str(uuid.uuid4())
        st.session_state.chat_sessions[new_id] = {
            "title": "새 법령·판례 검색",
            "messages": []
        }
        st.session_state.current_session_id = new_id
        st.rerun()

    st.divider()
    st.subheader("💬 이전 질문 목록")
    
    session_items = reversed(list(st.session_state.chat_sessions.items()))
    for session_id, session_data in session_items:
        col1, col2 = st.columns([0.82, 0.18])
        is_current = (session_id == st.session_state.current_session_id)
        btn_type = "primary" if is_current else "secondary"
        
        with col1:
            if st.button(session_data["title"], key=f"btn_{session_id}", type=btn_type, use_container_width=True):
                st.session_state.current_session_id = session_id
                st.rerun()
        with col2:
            if st.button("🗑️", key=f"del_{session_id}", help="대화 삭제"):
                del st.session_state.chat_sessions[session_id]
                if not st.session_state.chat_sessions:
                    new_id = str(uuid.uuid4())
                    st.session_state.chat_sessions[new_id] = {"title": "새 법령·판례 검색", "messages": []}
                    st.session_state.current_session_id = new_id
                elif is_current:
                    st.session_state.current_session_id = list(st.session_state.chat_sessions.keys())[-1]
                st.rerun()

    st.divider()
    st.header("📎 문서/이미지 누적 첨부")
    new_files = st.file_uploader(
        "파일을 선택하세요 (여러 번 추가 가능)", 
        type=["pdf", "png", "jpg", "jpeg", "txt"],
        accept_multiple_files=True,
        key=f"uploader_{st.session_state.uploader_key}"
    )
    
    if new_files:
        for f in new_files:
            st.session_state.stored_files[f.name] = {
                "bytes": f.getvalue(),
                "type": f.type
            }
        st.session_state.uploader_key += 1
        st.rerun()

    if st.session_state.stored_files:
        st.success(f"현재 첨부된 파일: 총 {len(st.session_state.stored_files)}개")
        for fname in list(st.session_state.stored_files.keys()):
            fcol1, fcol2 = st.columns([0.82, 0.18])
            with fcol1:
                st.caption(f"📄 {fname}")
            with fcol2:
                if st.button("❌", key=f"rm_file_{fname}", help="파일 제거"):
                    del st.session_state.stored_files[fname]
                    st.rerun()
        
        if st.button("첨부파일 전체 비우기", use_container_width=True):
            st.session_state.stored_files = {}
            st.rerun()

# 현재 선택된 질문방 불러오기
current_session = st.session_state.chat_sessions[st.session_state.current_session_id]

# 이전 대화 화면에 표시
for msg in current_session["messages"]:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# 사용자 질문 입력창
if prompt := st.chat_input("궁금한 세법·법령 쟁점이나 첨부 문서에 대해 물어보세요"):
    if len(current_session["messages"]) == 0:
        current_session["title"] = prompt[:14] + ("..." if len(prompt) > 14 else "")

    active_files = st.session_state.stored_files
    if active_files:
        file_names = ", ".join(active_files.keys())
        user_display = f"📎 **[{len(active_files)}개 파일 첨부]** ({file_names})\n\n{prompt}"
    else:
        user_display = prompt

    current_session["messages"].append({"role": "user", "content": user_display})
    with st.chat_message("user"):
        st.markdown(user_display)

    # 제미나이 답변 생성 및 표시
    with st.chat_message("assistant"):
        with st.spinner("법령·예규·조세심판원 결정례·판례를 동시 조회하여 분석 중..."):
            uploaded_gemini_files = []
            try:
                client = genai.Client(api_key=GEMINI_API_KEY)
                
                history_contents = []
                for m in current_session["messages"][:-1]:
                    role = "user" if m["role"] == "user" else "model"
                    history_contents.append(
                        types.Content(role=role, parts=[types.Part.from_text(text=m["content"])])
                    )
                
                current_parts = [types.Part.from_text(text=prompt)]
                
                if active_files:
                    for fname, fdata in active_files.items():
                        suffix = os.path.splitext(fname)[1]
                        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                            tmp.write(fdata["bytes"])
                            tmp_path = tmp.name
                        
                        g_file = client.files.upload(file=tmp_path)
                        os.remove(tmp_path)
                        uploaded_gemini_files.append(g_file)
                        
                        current_parts.append(
                            types.Part.from_uri(
                                file_uri=g_file.uri,
                                mime_type=fdata["type"],
                            )
                        )

                history_contents.append(types.Content(role="user", parts=current_parts))

                all_tools = [
                    search_law,
                    search_moef_interpretation,
                    get_moef_interpretation_detail,
                    search_tax_tribunal_decisions,
                    get_tax_tribunal_detail,
                    search_precedents,
