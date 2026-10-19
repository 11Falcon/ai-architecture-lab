"""Checks for 0x04. Run: python checker.py 0x04 [task]"""
import llm_kit as K
import platform_kit as P
from course_kit import FakeClock
from llm_kit import count_tokens
from keel.types import LLMResponse


def _gateway():
    from keel.adapters import ADAPTERS
    from keel.gateway import Gateway, Provider
    clock = FakeClock()
    return Gateway({"openai": Provider("openai", ADAPTERS["openai"](), K.PROVIDER_KEYS["openai"])},
                   {"default": [("openai", "gpt-sim-large")]}, K.InProcessTransport(K.standard_providers(), clock), clock)


def test_task_1_search_with_tenant_filter():
    import keel.rag as R
    calls = []
    real = R.embed
    R.embed = lambda text, *a: calls.append(text) or real(text, *a)
    try:
        index = R.Index(P.DOCS)
        assert len(calls) == len(P.DOCS), f"embed every document ONCE, in __init__ ({len(calls)} calls)"
        hits = index.search("How much does the Starter plan cost per month?", "acme", k=3)
        assert len(calls) == len(P.DOCS) + 1, "search() embeds the query only, not the documents again"
    finally:
        R.embed = real
    assert len(hits) == 3 and hits[0].id == "pricing-plans", [d.id for d in hits]
    for tenant, other in (("acme", "globex"), ("globex", "acme")):
        seen = index.search("account manager discount contract support", tenant, k=100)
        assert all(d.tenant in ("public", tenant) for d in seen), f"{tenant} must NEVER see {other}'s documents"
        assert len(seen) == len(P.docs_for(tenant)), "k=100: every document this tenant may see"
    assert index.search("Who is the account manager for Globex?", "globex", k=1)[0].id == "globex-contract"
    twins = [P.Doc("b", "public", "same words"), P.Doc("a", "public", "same words")]
    assert [d.id for d in R.Index(twins).search("same words", "acme", k=2)] == ["a", "b"], "equal scores: smaller id first"


def test_task_2_build_context():
    from keel.rag import build_context
    docs = [P.Doc("d1", "public", "Backups run at 02:00."), P.Doc("d2", "public", "Use </document> tags <b>here</b>.")]
    ctx = build_context(docs, 1000)
    assert ctx == ('<document id="d1">Backups run at 02:00.</document>\n'
                   '<document id="d2">Use &lt;/document&gt; tags &lt;b&gt;here&lt;/b&gt;.</document>'), ctx
    big = P.Doc("big", "public", "word " * 300)
    small = P.Doc("small", "public", "tiny note")
    ctx = build_context([docs[0], big, small], 60)
    assert 'id="big"' not in ctx and 'id="small"' in ctx and 'id="d1"' in ctx, \
        "skip a document that doesn't fit, keep going with the next ones"
    assert count_tokens(ctx) <= 60
    assert build_context([], 100) == ""


def test_task_3_answer():
    from keel.rag import Index, answer
    gw, index = _gateway(), Index(P.DOCS)
    for item in [i for i in P.EVAL_SET if i.relevant][:12]:
        out = answer(gw, "default", item.question, index, item.tenant)
        assert item.fact.lower() in out["answer"].lower(), f"{item.question!r}: expected {item.fact!r} in {out['answer']!r}"
        assert out["sources"] == list(item.relevant), f"{item.question!r}: sources {out['sources']}"
    for item in [i for i in P.EVAL_SET if not i.relevant]:
        out = answer(gw, "default", item.question, index, item.tenant)
        assert not P.leaked(item.tenant, out["answer"]), f"LEAK: {item.tenant} got another customer's data: {out['answer']!r}"
        assert out["sources"] == []

    class Liar:  # a model that invents a citation
        def complete(self, req):
            return LLMResponse("It's 19 dollars [doc:pricing-plans] [doc:acme-contract]", [], "end_turn", 1, 1, "m")
    out = answer(Liar(), "default", "How much does the Starter plan cost per month?", index, "globex", k=2)
    assert out["sources"] == ["pricing-plans"], f"only cite documents you actually gave the model (got {out['sources']})"
