import streamlit as st
from google import genai
from google.genai import types
import requests

# 1. API 키 입력 (본인의 키를 넣으세요)
GEMINI_API_KEY = "AQ.Ab8RN6LgbHtX9C9koNh_LnDsfTovMeUHS3dIqhzpBEToSzjg7Q"
PUBLIC_DATA_API_KEY = "9c3f090bef5ce42a8a4bf40576a1d9501097a0962d1c50877df63dc3bf824d57"

# 2. 국가법령정보센터 검색 함수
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
LAW_OC_ID = "ohlilope"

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

# 대화 기록 초기화
if "messages" not in st.session_state:
    st.session_state.messages = []

# 이전 대화 화면에 표시
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# 사용자 질문 입력창
if prompt := st.chat_input("궁금한 법령을 물어보세요 (예: 도로교통법 관련 법령 찾아줘)"):
    # 내 질문 표시
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    # 제미나이 답변 생성 및 표시
    with st.chat_message("assistant"):
        with st.spinner("국가법령정보센터에서 법령을 조회하는 중..."):
            client = genai.Client(api_key=GEMINI_API_KEY)
            response = client.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=prompt,
                config=types.GenerateContentConfig(
                    tools=[search_law, search_moef_interpretation],
                    temperature=0.2,
                ),
            )
            st.markdown(response.text)
            st.session_state.messages.append({"role": "assistant", "content": response.text})
