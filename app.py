import streamlit as st
from google import genai
from google.genai import types
import uuid, tempfile, os, time
from law_utils import create_law_tools, make_clean_docx, make_txt, load_chats_from_github, save_chats_to_github

# ▼ 바로 이 위치에 비밀번호 로그인 잠금 코드를 넣으세요 ▼
APP_PASSWORD = st.secrets.get("APP_PASSWORD", "")
if APP_PASSWORD:
    if "authenticated" not in st.session_state:
        st.session_state.authenticated = False

    if not st.session_state.authenticated:
        st.title("🔒 나만의 법령·예규·심판례·판례 제미나이")
        st.caption("허가된 사용자만 열람할 수 있습니다.")
        with st.form("login_form"):
            pw_input = st.text_input("비밀번호를 입력하세요", type="password")
            submitted = st.form_submit_button("로그인", use_container_width=True)
            if submitted:
                if pw_input == APP_PASSWORD:
                    st.session_state.authenticated = True
                    st.rerun()
                else:
                    st.error("비밀번호가 올바르지 않습니다.")
        st.stop()
# ▲ 여기까지 비밀번호 코드 ▲

GEMINI_API_KEY = st.secrets["GEMINI_API_KEY"]
PUBLIC_DATA_API_KEY = st.secrets["PUBLIC_DATA_API_KEY"]
LAW_OC_ID = st.secrets["LAW_OC_ID"]
GITHUB_TOKEN = st.secrets.get("GITHUB_TOKEN", "")
GITHUB_REPO = st.secrets.get("GITHUB_REPO", "")

SYSTEM_INSTRUCTION = """당신은 조세·법률 전문 AI입니다.
[매우 중요: API 검색어 규칙]
국가법령정보센터 API는 긴 문장으로 검색하면 결과가 나오지 않습니다. 도구를 호출할 때 `keyword`에는 반드시 **핵심 명사 1~2단어**만 넣으세요!

질문에 답할 때 반드시 아래 도구를 모두 호출해 근거를 확인하세요:
1. 관련 법령 (`search_law`)
2. 국세청 예규 및 기획재정부 해석 (`search_tax_rulings` 및 상세 본문)
3. 조세심판원 결정례 (`search_tax_tribunal_decisions` 및 상세 본문)
4. 법원 판례 (`search_precedents` 및 상세 본문)

답변은 반드시 아래 목차로 구분해 정리하세요:
- **[핵심 검토 요약]**
- **[관련 법령]**
- **[국세청 예규·기획재정부 법령해석]** (문서번호/일자 및 요지)
- **[조세심판원 결정례]** (청구번호/의결일자 및 판단 요지)
- **[법원 판례]** (사건번호/선고일자 및 판결요지)
- **[실무 시사점 및 보완 방향]**"""

def sync_save():
    if GITHUB_TOKEN and GITHUB_REPO:
        save_chats_to_github(GITHUB_TOKEN, GITHUB_REPO, st.session_state.chat_sessions)

if "chat_sessions" not in st.session_state:
    saved = load_chats_from_github(GITHUB_TOKEN, GITHUB_REPO) if (GITHUB_TOKEN and GITHUB_REPO) else {}
    if saved:
        st.session_state.chat_sessions = saved
        st.session_state.current_session_id = list(saved.keys())[-1]
    else:
        fid = str(uuid.uuid4())
        st.session_state.chat_sessions = {fid: {"title": "새 법령·판례 검색", "messages": []}}
        st.session_state.current_session_id = fid

if "stored_files" not in st.session_state:
    st.session_state.stored_files = {}
if "uploader_key" not in st.session_state:
    st.session_state.uploader_key = 0

st.title("⚖️ 나만의 법령·예규·심판례·판례 제미나이")
st.caption("국가법령정보센터 실시간 연동 (대화 내역 자동 영구 저장)")

with st.sidebar:
    if st.button("➕ 새 질문 시작하기", use_container_width=True):
        nid = str(uuid.uuid4())
        st.session_state.chat_sessions[nid] = {"title": "새 법령·판례 검색", "messages": []}
        st.session_state.current_session_id = nid
        st.session_state.stored_files = {}
        st.session_state.uploader_key += 1
        sync_save()
        st.rerun()

    st.divider()
    st.subheader("💬 이전 질문 목록")
    for sid, sdata in reversed(list(st.session_state.chat_sessions.items())):
        c1, c2 = st.columns([0.82, 0.18])
        is_cur = (sid == st.session_state.current_session_id)
        if c1.button(sdata["title"], key=f"b_{sid}", type="primary" if is_cur else "secondary", use_container_width=True):
            st.session_state.current_session_id = sid
            st.rerun()
        if c2.button("🗑️", key=f"d_{sid}"):
            del st.session_state.chat_sessions[sid]
            if not st.session_state.chat_sessions:
                nid = str(uuid.uuid4())
                st.session_state.chat_sessions[nid] = {"title": "새 법령·판례 검색", "messages": []}
                st.session_state.current_session_id = nid
                st.session_state.stored_files = {}
            elif is_cur:
                st.session_state.current_session_id = list(st.session_state.chat_sessions.keys())[-1]
            sync_save()
            st.rerun()

    st.divider()
    st.header("📎 문서/이미지 누적 첨부")
    new_files = st.file_uploader("파일 선택 (여러 번 추가 가능)", type=["pdf", "png", "jpg", "jpeg", "txt"], accept_multiple_files=True, key=f"up_{st.session_state.uploader_key}")
    if new_files:
        for f in new_files:
            st.session_state.stored_files[f.name] = {"bytes": f.getvalue(), "type": f.type}
        st.session_state.uploader_key += 1
        st.rerun()
    if st.session_state.stored_files:
        st.success(f"첨부됨: 총 {len(st.session_state.stored_files)}개")
        for fn in list(st.session_state.stored_files.keys()):
            fc1, fc2 = st.columns([0.82, 0.18])
            fc1.caption(f"📄 {fn}")
            if fc2.button("❌", key=f"rm_{fn}"):
                del st.session_state.stored_files[fn]
                st.rerun()
        if st.button("첨부파일 전체 비우기", use_container_width=True):
            st.session_state.stored_files = {}
            st.rerun()

cur_sess = st.session_state.chat_sessions[st.session_state.current_session_id]

if cur_sess["messages"]:
    dc1, dc2 = st.columns(2)
    dc1.download_button("📥 전체 대화 워드(.docx)", data=make_clean_docx(cur_sess["title"], cur_sess["messages"]), file_name="검토보고서_전체.docx", mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document", use_container_width=True)
    dc2.download_button("📄 전체 대화 텍스트(.txt)", data=make_txt(cur_sess["title"], cur_sess["messages"]).encode("utf-8-sig"), file_name="검토보고서_전체.txt", mime="text/plain", use_container_width=True)
    st.divider()

for idx, msg in enumerate(cur_sess["messages"]):
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg["role"] == "assistant":
            bc1, bc2, _ = st.columns([0.25, 0.25, 0.5])
            bc1.download_button("워드(.docx)", data=make_clean_docx(f"검토답변_{idx}", [msg]), file_name=f"검토답변_{idx}.docx", mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document", key=f"dx_{st.session_state.current_session_id}_{idx}")
            bc2.download_button("텍스트(.txt)", data=msg["content"].encode("utf-8-sig"), file_name=f"검토답변_{idx}.txt", mime="text/plain", key=f"tx_{st.session_state.current_session_id}_{idx}")

if prompt := st.chat_input("궁금한 세법·법령 쟁점이나 첨부 문서에 대해 물어보세요"):
    if not cur_sess["messages"]:
        cur_sess["title"] = prompt[:14] + ("..." if len(prompt) > 14 else "")
    afiles = st.session_state.stored_files
    user_disp = f"📎 **[{len(afiles)}개 파일 첨부]** ({', '.join(afiles.keys())})\n\n{prompt}" if afiles else prompt
    cur_sess["messages"].append({"role": "user", "content": user_disp})
    with st.chat_message("user"):
        st.markdown(user_disp)

    with st.chat_message("assistant"):
        with st.spinner("법령·국세청 예규·조세심판원 결정례·판례를 동시 조회 중..."):
            g_files = []
            try:
                client = genai.Client(api_key=GEMINI_API_KEY)
                hist = [types.Content(role="user" if m["role"] == "user" else "model", parts=[types.Part.from_text(text=m["content"])]) for m in cur_sess["messages"][:-1]]
                c_parts = [types.Part.from_text(text=prompt)]
                for fn, fd in afiles.items():
                    with tempfile.NamedTemporaryFile(delete=False, suffix=os.path.splitext(fn)[1]) as tmp:
                        tmp.write(fd["bytes"])
                        tpath = tmp.name
                    gf = client.files.upload(file=tpath)
                    os.remove(tpath)
                    g_files.append(gf)
                    c_parts.append(types.Part.from_uri(file_uri=gf.uri, mime_type=fd["type"]))
                hist.append(types.Content(role="user", parts=c_parts))

                tools_list = create_law_tools(PUBLIC_DATA_API_KEY, LAW_OC_ID)
                res, last_err = None, None
                for m_name in ["gemini-3.5-flash-lite", "gemini-3.5-flash"]:
                    for _ in range(2):
                        try:
                            res = client.models.generate_content(model=m_name, contents=hist, config=types.GenerateContentConfig(system_instruction=SYSTEM_INSTRUCTION, tools=tools_list, temperature=0.2))
                            break
                        except Exception as err:
                            last_err = err
                            if "503" in str(err) or "UNAVAILABLE" in str(err):
                                time.sleep(2)
                                continue
                            raise err
                    if res is not None:
                        break
                if res is None:
                    raise last_err
                st.markdown(res.text)
                cur_sess["messages"].append({"role": "assistant", "content": res.text})
                sync_save()
                st.rerun()
            except Exception as e:
                st.error(f"상세 오류 내용: {repr(e)}")
            finally:
                for gf in g_files:
                    try:
                        client.files.delete(name=gf.name)
                    except Exception:
                        pass
