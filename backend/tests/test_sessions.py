from app.sessions import SessionStore


def test_session_roundtrip(tmp_path):
    s = SessionStore(str(tmp_path / "t.db"))
    sid = s.ensure_session(None)
    assert sid
    # 幂等
    assert s.ensure_session(sid) == sid
    s.add_message(sid, "user", "你好")
    s.add_message(sid, "assistant", "你好！有什么可以帮你？", citations='[]', trace_url="http://x")
    msgs = s.get_messages(sid)
    assert [m["role"] for m in msgs] == ["user", "assistant"]
    assert msgs[1]["trace_url"] == "http://x"
    # 标题取首条消息
    s.set_title_if_default(sid, "帮我写一个爬虫脚本")
    assert any(x["id"] == sid and x["title"] == "帮我写一个爬虫脚本" for x in s.list_sessions())
    # 删除
    s.delete_session(sid)
    assert s.get_messages(sid) == []
    assert all(x["id"] != sid for x in s.list_sessions())
