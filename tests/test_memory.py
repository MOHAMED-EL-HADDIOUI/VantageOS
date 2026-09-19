"""Memory backends, retrieval, TTL, and provenance tests."""

from datetime import timedelta

import pytest

from src.core.contracts import MemoryRecord, utcnow


def _record(session_id="s1", user_id="u1", **kw):
    args: dict = {
        "session_id": session_id,
        "user_id": user_id,
        "type": "episodic",
        "content": {"text": "hello pump"},
        "provenance": "test",
    }
    args.update(kw)
    return MemoryRecord(**args)


async def test_legacy_memory_api(runtime):
    store = runtime.memory_store
    entry_id = store.save_interaction("u1", "voice", "hi", "hello")
    assert store.get_memory(entry_id).entry_type == "interaction"
    assert store.search_memories({"entry_type": "interaction"}) != []
    assert store.get_user_preferences("nobody") == {}
    stats = store.get_stats()
    assert stats["short_term_count"] >= 1
    assert stats["backend_count"] >= 1


async def test_record_crud_isolated(runtime, session):
    store = runtime.memory_store
    rid = store.save_record(_record(session_id=session.session_id))
    fetched = store.get_record(rid)
    assert fetched is not None and fetched.session_id == session.session_id
    assert store.list_session_memories("other") == []
    assert len(store.list_session_memories(session.session_id)) >= 1


async def test_retrieval_keyword(runtime, session):
    store = runtime.memory_store
    store.save_record(
        _record(session_id=session.session_id, content={"text": "valve replacement guide"})
    )
    store.save_record(
        _record(session_id=session.session_id, content={"text": "unrelated lunch menu"})
    )
    hits = store.retriever.retrieve("valve replacement", session_id=session.session_id)
    assert hits and "valve" in str(hits[0].record.content).lower()
    assert store.retriever.retrieve("zzz-no-match", session_id=session.session_id) == []


async def test_ttl_purge(runtime):
    store = runtime.memory_store
    expired = _record(expires_at=utcnow() - timedelta(seconds=1))
    store._backend.save(expired)
    assert store.purge_expired() >= 1
    assert store.get_record(expired.id) is None


async def test_sqlite_backend_roundtrip(sqlite_runtime):
    store = sqlite_runtime.memory_store
    session = await sqlite_runtime.start_session("u9", "sales")
    rid = store.save_record(_record(session_id=session.session_id, type="task"))
    assert store.get_record(rid).type == "task"
    assert len(store.list_session_memories(session.session_id)) == 1
    hits = store.retriever.retrieve("hello", session_id=session.session_id)
    assert len(hits) == 1
    # Persistence across instances pointing at the same file.
    db_path = sqlite_runtime.settings.db_path
    from multimodal_os import MultimodalOS

    second = MultimodalOS({"storage": "sqlite", "db_path": db_path})
    await second.initialize()
    try:
        assert second.memory_store.get_record(rid) is not None
    finally:
        await second.shutdown()


async def test_sqlite_rejects_bad_backend():
    from src.context.memory_store import MemoryStore
    from src.core.errors import PersistenceError

    with pytest.raises(PersistenceError):
        MemoryStore({"storage": "cassandra"})
