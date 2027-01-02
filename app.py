import streamlit as st
from google import genai
from google.genai import types
import requests
import uuid
import tempfile
import os

# 1. API 키 불러오기
GEMINI_API_KEY = st.secrets["GEMINI_API_KEY"]
PUBLIC_DATA_API_KEY = st.secrets["PUBLIC_DATA_API_KEY"]
LAW_OC_ID = st.secrets["LAW_OC_ID"]

# 2. 공공데이터 및 법제처 API 함수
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
    response = requests.get(url, params=params)
    return response.text

def search_moef_interpretation(keyword: str) -> str:
    """키워드를 입력받아 재정경제부(기획재정부) 소관 법령해석 사례 목록을 조회합니다."""
    domain = "www.law.go.kr"
    url = "http://" + domain + "/DRF/lawSearch.do"
    params = {
        "OC": LAW_OC_ID,
        "target": "moefCgmExpc",
        "type": "JSON",
        "query": keyword,
        "display": "5",
        "page": "1"
    }
    response = requests.get(url, params=params)
    return response.text

# 3. 대화 세션(질문방) 상태 초기화
if "chat_sessions" not in st.session_state:
    first_id = str(uuid.uuid4())
    st.session_state.chat_sessions = {
        first_id: {"title": "새 법령 검색", "messages": []}
    }
    st.session_state.current_session_id = first_id

# 4. 웹 화면(UI) 구성
st.title("⚖️ 나만의 법령 검색 제미나이")
st.caption("공공데이터포털 국가법령정보센터와 실시간으로 연결되어 있습니다.")

# 왼쪽 사이드바
with st.sidebar:
    if st.button("➕ 새 질문 시작하기", use_container_width=True):
        new_id = str(uuid.uuid4())
        st.session_state.chat_sessions[new_id] = {
            "title": "새 법령 검색",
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
                    st.session_state.chat_sessions[new_id] = {"title": "새 법령 검색", "messages": []}
                    st.session_state.current_session_id = new_id
                elif is_current:
                    st.session_state.current_session_id = list(st.session_state.chat_sessions.keys())[-1]
                st.rerun()

    st.divider()
    st.header("📎 문서/이미지 첨부")
    uploaded_file = st.file_uploader(
        "분석할 파일을 올려주세요 (PDF, 이미지, TXT)", 
        type=["pdf", "png", "jpg", "jpeg", "txt"]
    )
    if uploaded_file is not None:
        st.success(f"첨부됨: {uploaded_file.name}")

# 현재 선택된 질문방 불러오기
current_session = st.session_state.chat_sessions[st.session_state.current_session_id]

# 이전 대화 화면에 표시
for msg in current_session["messages"]:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# 사용자 질문 입력창
if prompt := st.chat_input("궁금한 법령이나 첨부한 문서에 대해 물어보세요"):
    if len(current_session["messages"]) == 0:
        current_session["title"] = prompt[:14] + ("..." if len(prompt) > 14 else "")

    user_display = f"📎 [{uploaded_file.name}]\n\n{prompt}" if uploaded_file else prompt
    current_session["messages"].append({"role": "user", "content": user_display})
    with st.chat_message("user"):
        st.markdown(user_display)

    # 제미나이 답변 생성 및 표시
    with st.chat_message("assistant"):
        with st.spinner("문서와 국가법령정보센터 데이터를 분석하는 중..."):
            try:
                client = genai.Client(api_key=GEMINI_API_KEY)
                
                # 이전 대화 기록 구성
                history_contents = []
                for m in current_session["messages"][:-1]:
                    role = "user" if m["role"] == "user" else "model"
                    history_contents.append(
                        types.Content(role=role, parts=[types.Part.from_text(text=m["content"])])
                    )
                
                # 현재 질문 및 첨부파일 구성
                current_parts = [types.Part.from_text(text=prompt)]
                uploaded_gemini_file = None
                
                if uploaded_file is not None:
                    suffix = os.path.splitext(uploaded_file.name)[1]
                    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                        tmp.write(uploaded_file.getvalue())
                        tmp_path = tmp.name
                    
                    uploaded_gemini_file = client.files.upload(file=tmp_path)
                    os.remove(tmp_path)
                    
                    # 핵심 수정: Part.from_uri로 파일 URI와 MIME 타입을 명시적으로 전달
                    current_parts.append(
                        types.Part.from_uri(
                            file_uri=uploaded_gemini_file.uri,
                            mime_type=uploaded_file.type,
                        )
                    )

                history_contents.append(types.Content(role="user", parts=current_parts))

                response = client.models.generate_content(
                    model="gemini-3.5-flash-lite",
                    contents=history_contents,
                    config=types.GenerateContentConfig(
                        tools=[search_law, search_moef_interpretation],
                        temperature=0.2,
                    ),
                )
                
                # 업로드된 임시 파일 정리
                if uploaded_gemini_file:
                    client.files.delete(name=uploaded_gemini_file.name)

                st.markdown(response.text)
                current_session["messages"].append({"role": "assistant", "content": response.text})
                st.rerun()

            except Exception as e:
                st.error(f"상세 오류 내용: {repr(e)}")
