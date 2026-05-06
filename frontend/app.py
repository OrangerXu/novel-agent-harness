import streamlit as st
import requests
import json

API_BASE = "http://localhost:8000"

st.set_page_config(page_title="Novel Agent Harness", layout="wide")

st.title("📚 架空历史角色 Agent Harness")

page = st.sidebar.radio("导航", ["文档解析", "知识图谱", "角色对话", "系统状态"])

if page == "文档解析":
    st.header("Stage 1: 文档解析与结构化")

    uploaded_file = st.file_uploader("上传世界观文档", type=["pdf", "docx", "txt", "md"])

    if uploaded_file and st.button("开始解析"):
        with st.spinner("解析中..."):
            files = {"file": (uploaded_file.name, uploaded_file.getvalue(), uploaded_file.type)}
            response = requests.post(f"{API_BASE}/pipeline/parse-upload", files=files)

            if response.status_code == 200:
                result = response.json()
                st.success(f"✅ {result['message']}")
                st.json(result)
            else:
                st.error(f"❌ 解析失败: {response.text}")

elif page == "知识图谱":
    st.header("知识图谱浏览")

    # 获取角色列表
    try:
        resp = requests.get(f"{API_BASE}/characters")
        if resp.status_code == 200:
            characters = resp.json().get("characters", [])
            if characters:
                char_names = {c["name"]: c["id"] for c in characters}
                selected_name = st.selectbox("选择角色", list(char_names.keys()))
                char_id = char_names[selected_name]

                if st.button("查看详情"):
                    profile_resp = requests.get(f"{API_BASE}/characters/{char_id}/profile")
                    if profile_resp.status_code == 200:
                        profile = profile_resp.json()

                        col1, col2 = st.columns(2)
                        with col1:
                            st.subheader("基本信息")
                            st.write(f"**姓名**: {profile['name']}")
                            st.write(f"**别名**: {', '.join(profile['aliases']) or '无'}")
                            st.write(f"**势力**: {profile['faction'] or '未知'}")
                            st.write(f"**外貌**: {profile['appearance'] or '未描述'}")
                            st.write(f"**性格**: {', '.join(profile['personality_keywords']) or '未知'}")

                        with col2:
                            st.subheader("关系网络")
                            for rel in profile.get("relations", []):
                                if rel.get("target"):
                                    st.write(f"• **{rel['target']}** — {rel['type']} (强度: {rel['strength']})")

                        st.subheader("参与事件")
                        for evt in profile.get("events", []):
                            if evt.get("event"):
                                st.write(f"• **{evt['event']}** — 角色: {evt['role'] or '未知'}")
                    else:
                        st.error("获取角色详情失败")
            else:
                st.info("暂无角色数据，请先解析文档")
    except Exception as e:
        st.error(f"连接后端失败: {e}")

elif page == "角色对话":
    st.header("Stage 3: 角色交互")

    try:
        resp = requests.get(f"{API_BASE}/characters")
        if resp.status_code == 200:
            characters = resp.json().get("characters", [])
            if characters:
                char_names = {c["name"]: c["id"] for c in characters}
                selected_name = st.selectbox("选择角色", list(char_names.keys()))
                char_id = char_names[selected_name]

                # 对话历史
                if "chat_history" not in st.session_state:
                    st.session_state.chat_history = {}

                session_key = f"chat_{char_id}"
                if session_key not in st.session_state.chat_history:
                    st.session_state.chat_history[session_key] = []

                # 显示历史消息
                for msg in st.session_state.chat_history[session_key]:
                    with st.chat_message(msg["role"]):
                        st.write(msg["content"])

                # 输入框
                if prompt := st.chat_input("输入消息..."):
                    st.session_state.chat_history[session_key].append({"role": "user", "content": prompt})
                    with st.chat_message("user"):
                        st.write(prompt)

                    with st.spinner("角色思考中..."):
                        response = requests.post(
                            f"{API_BASE}/characters/chat",
                            json={"character_id": char_id, "message": prompt, "session_id": "session_001"}
                        )

                    if response.status_code == 200:
                        result = response.json()
                        reply = result["response"]
                        st.session_state.chat_history[session_key].append({"role": "assistant", "content": reply})
                        with st.chat_message("assistant"):
                            st.write(reply)
                            with st.expander("查看决策路径"):
                                st.write(" -> ".join(result.get("execution_path", [])))
                    else:
                        st.error(f"对话失败: {response.text}")
            else:
                st.info("暂无角色数据，请先解析文档")
    except Exception as e:
        st.error(f"连接后端失败: {e}")

elif page == "系统状态":
    st.header("系统状态监控")

    try:
        resp = requests.get(f"{API_BASE}/health")
        if resp.status_code == 200:
            health = resp.json()
            st.success(f"🟢 系统状态: {health['status']}")
            st.write("**运行服务**:")
            for svc in health.get("services", []):
                st.write(f"- ✅ {svc}")
        else:
            st.error("❌ 后端服务异常")
    except Exception as e:
        st.error(f"❌ 无法连接到后端: {e}")

    st.divider()
    st.subheader("快速测试")
    if st.button("测试后端连接"):
        try:
            resp = requests.get(f"{API_BASE}/health", timeout=5)
            if resp.status_code == 200:
                st.success("连接正常！")
            else:
                st.error(f"状态码: {resp.status_code}")
        except Exception as e:
            st.error(f"连接失败: {e}")
