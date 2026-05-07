import streamlit as st
import pandas as pd
import google.generativeai as genai
from google.api_core import exceptions
import os
import io
from datetime import datetime

# --- 1. 페이지 설정 및 초기화 ---
st.set_page_config(page_title="고객센터 AI 챗봇", page_icon="🎧")
st.title("🎧 고객 센터 친절 상담 챗봇")

# 대화 기록 및 로그 초기화
if "messages" not in st.session_state:
    st.session_state.messages = []
if "logs" not in st.session_state:
    st.session_state.logs = []

# --- 2. 사이드바 설정 (모델 선택 및 API 키) ---
with st.sidebar:
    st.header("⚙️ 설정")
    
    # 모델 선택 (기본값: gemini-2.5-flash-lite)
    selected_model = st.selectbox(
        "사용할 모델을 선택하세요:",
        ["gemini-2.5-flash-lite", "gemini-2.5-flash", "gemini-2.0-flash"],
        index=0
    )
    st.info(f"현재 활성화된 모델: **{selected_model}**")

    # API 키 확인 (Secrets -> 사용자 입력 순)
    api_key = st.secrets.get("GEMINI_API_KEY") or st.sidebar.text_input("Gemini API Key를 입력하세요:", type="password")
    
    if not api_key:
        st.warning("API 키가 필요합니다. st.secrets에 등록하거나 위 칸에 입력해 주세요.")
        st.stop()
    
    genai.configure(api_key=api_key)

    # 대화 초기화 버튼
    if st.button("대화 기록 초기화"):
        st.session_state.messages = []
        st.session_state.logs = []
        st.rerun()

    # --- 3. 대화 내역 CSV 다운로드 기능 ---
    if st.session_state.logs:
        log_df = pd.DataFrame(st.session_state.logs)
        csv_buffer = io.StringIO()
        log_df.to_csv(csv_buffer, index=False, encoding='utf-8-sig')
        st.download_button(
            label="전체 대화 내역 다운로드(CSV)",
            data=csv_buffer.getvalue(),
            file_name=f"chat_log_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
            mime="text/csv"
        )

# --- 4. CSV 데이터 로드 및 시스템 프롬프트 구성 ---
csv_path = "faq_data.csv"
context_data = ""

if os.path.exists(csv_path):
    try:
        df = pd.read_csv(csv_path)
        context_data = f"\n\n[CSV 참조 데이터]\n{df.to_markdown(index=False)}"
    except Exception as e:
        st.error(f"CSV 파일을 읽는 중 오류가 발생했습니다: {e}")

# 시스템 인스트럭션 정의
system_instruction = f"""
당신은 쇼핑몰의 전문 고객 상담사입니다. 사용자의 불편/불만에 대해 정중하고 공감 어린 말투로 응답하세요.

{f"답변을 할 때는 제공된 [CSV 참조 데이터]를 우선적으로 확인하여 안내하고, 데이터에 없는 내용이라면 임의로 지어내지 말고 '담당 부서 확인 후 안내해 드리겠습니다'라고 답변하세요.{context_data}" if context_data else ""}

사용자의 불편 사항을 구체적(무엇이/언제/어디서/어떻게)으로 정리하여 수집하고, 이를 사내 고객 응대 담당자에게 전달한다는 취지를 안내하세요.
대화의 마지막 단계에서는 담당자가 확인 후 회신할 수 있도록 사용자의 이메일 주소를 요청하세요. 
만약 사용자가 연락처 제공을 거부하면: "죄송하지만, 연락처 정보를 받지 못하여 담당자의 검토 내용을 직접 안내해 드리기 어렵습니다."라고 정중히 마무리하세요.
"""

# --- 5. 대화 인터페이스 구현 ---

# 기존 대화 표시
for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

# 사용자 입력창
if prompt := st.chat_input("불편하신 점을 말씀해 주시면 정성껏 도와드리겠습니다."):
    # 사용자 메시지 저장 및 표시
    st.session_state.messages.append({"role": "user", "content": prompt})
    st.session_state.logs.append({"timestamp": datetime.now(), "role": "user", "content": prompt})
    
    with st.chat_message("user"):
        st.markdown(prompt)

    # API 호출 및 응답 생성
    with st.chat_message("assistant"):
        try:
            # 모델 설정
            model = genai.GenerativeModel(
                model_name=selected_model,
                system_instruction=system_instruction
            )
            
            # 메모리 관리: 최근 6턴(12개 메시지)만 전달
            chat_history = []
            for msg in st.session_state.messages[-12:]:
                chat_history.append({"role": "user" if msg["role"] == "user" else "model", "parts": [msg["content"]]})
            
            # 마지막 사용자 입력을 제외한 이전 히스토리로 채팅 세션 시작
            chat_session = model.start_chat(history=chat_history[:-1])
            response = chat_session.send_message(prompt)
            
            full_response = response.text
            st.markdown(full_response)
            
            # 어시스턴트 메시지 저장
            st.session_state.messages.append({"role": "assistant", "content": full_response})
            st.session_state.logs.append({"timestamp": datetime.now(), "role": "assistant", "content": full_response})

        except exceptions.ResourceExhausted:
            st.error("현재 사용량이 많아 응답이 지연되고 있습니다. 1분 뒤에 다시 시도해 주세요.")
        except Exception as e:
            st.error(f"오류가 발생했습니다: {str(e)}")
