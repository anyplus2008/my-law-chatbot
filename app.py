import streamlit as st
from google import genai
from google.genai import types
import requests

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

# 3. 웹 화면(UI) 구성
st.title("⚖️ 나만의 법령 검색 제미나이")
st.caption("공공데이터포털 국가법령정보센터와 실시간으로 연결되어 있습니다.")

# 왼쪽 사이드바에 파일 첨부 창 추가
with st.sidebar:
    st.header("📎 문서/이미지 첨부")
    uploaded_file = st.file_uploader(
        "분석할 파일을 올려주세요 (PDF, 이미지, TXT)", 
        type=["pdf", "png", "jpg", "jpeg", "txt"]
    )
    if uploaded_file is not None:
        st.success(f"첨부됨: {uploaded_file.name}")

# 대화 기록 초기화
if "messages" not in st.session_state:
    st.session_state.messages = []

# 이전 대화 화면에 표시
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# 사용자 질문 입력창
if prompt := st.chat_input("궁금한 법령이나 첨부한 문서에 대해 물어보세요"):
    # 내 질문 표시
    user_display = f"📎 [{uploaded_file.name}]\n\n{prompt}" if uploaded_file else prompt
    st.session_state.messages.append({"role": "user", "content": user_display})
    with st.chat_message("user"):
        st.markdown(user_display)

    # 제미나이 답변 생성 및 표시
    with st.chat_message("assistant"):
        with st.spinner("문서와 국가법령정보센터 데이터를 분석하는 중..."):
            client = genai.Client(api_key=GEMINI_API_KEY)
            
            # 질문 내용 구성 (파일이 있으면 파일 데이터도 함께 전달)
            request_contents = [prompt]
            if uploaded_file is not None:
                file_bytes = uploaded_file.getvalue()
                file_part = types.Part.from_bytes(
                    data=file_bytes,
                    mime_type=uploaded_file.type,
                )
                request_contents.append(file_part)

            response = client.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=request_contents,
                config=types.GenerateContentConfig(
                    tools=[search_law, search_moef_interpretation],
                    temperature=0.2,
                ),
            )
            st.markdown(response.text)
            st.session_state.messages.append({"role": "assistant", "content": response.text})
