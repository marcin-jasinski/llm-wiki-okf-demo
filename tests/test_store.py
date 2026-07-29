"""Smoke tests for the xWiki Wiki Store and backend switching (ticket 09).

The XWikiStore logic (OKF↔page mapping, ADR 0012) is tested against an
in-memory fake PageClient — the injectable seam store.PageClient defines — so
these run with no live xWiki. A separate live test exercises the real MCP
server + REST round-trip and skips when xWiki isn't up.
"""

import pytest

from wikiagent.okf import check_pages, wrap_frontmatter
from wikiagent.primitives import Primitives
from wikiagent.store import LocalStore, XWikiStore, make_store


class FakePageClient:
    """In-memory stand-in for the MCP page client, keyed by (spaces, name)."""

    def __init__(self):
        self.pages: dict[tuple, str] = {}
        self.titles: dict[tuple, str] = {}

    def get(self, spaces, name):
        return self.pages.get((tuple(spaces), name))

    def put(self, spaces, name, content, title=""):
        self.pages[(tuple(spaces), name)] = content
        self.titles[(tuple(spaces), name)] = title or name

    def delete(self, spaces, name):
        self.pages.pop((tuple(spaces), name), None)

    def list_all(self, spaces):
        prefix = tuple(spaces)
        return [(list(sp), name) for (sp, name) in self.pages
                if sp[:len(prefix)] == prefix]


@pytest.fixture
def store():
    return XWikiStore(FakePageClient(), space="WikiDemo")


def test_write_maps_path_to_nested_page(store):
    store.write("tables/orders.md", "body")
    # ADR 0012: dirs -> nested spaces under root, filename -> terminal page
    assert store.client.pages == {(("WikiDemo", "tables"), "orders"): "body"}


def test_read_round_trips_verbatim(store):
    # canonical leading-/ link form round-trips byte-identical (ADR 0017): a
    # bare "accounts.md" would too, but always comes back out with a leading /
    page = wrap_frontmatter("See [x](/accounts.md).", type="table", title="Orders")
    store.write("tables/orders.md", page)
    assert store.read("tables/orders.md") == page  # frontmatter + link untouched


def test_frontmatter_fenced_on_the_wire_for_xwiki(store):
    """ADR 0016: raw xWiki content fences frontmatter so CommonMark doesn't
    mangle bare `---` into a <hr>/setext heading; read() reverses it so callers
    still see plain `---` frontmatter (test_read_round_trips_verbatim above)."""
    page = wrap_frontmatter("Body text.", type="Concept", title="X")
    store.write("x.md", page)
    raw = store.client.get(["WikiDemo"], "x")
    assert raw.startswith("```yaml\n") and not raw.startswith("---\n")
    assert store.read("x.md") == page


def test_read_missing_raises(store):
    with pytest.raises(FileNotFoundError):
        store.read("nope.md")


def test_non_markdown_rejected(store):
    with pytest.raises(ValueError):
        store.write("data.json", "{}")


def test_walk_and_list_match_localstore_semantics(store):
    for p in ("index.md", "tables/orders.md", "tables/customers.md", "guides/a.md"):
        store.write(p, "x")
    assert store.walk() == ["guides/a.md", "index.md",
                            "tables/customers.md", "tables/orders.md"]
    assert store.list() == ["guides/", "index.md", "tables/"]
    assert store.list("tables") == ["customers.md", "orders.md"]


def test_list_sort_matches_localstore_on_stem_collision(store, tmp_path):
    """A file and dir sharing a stem must order identically on both backends."""
    for p in ("tables.md", "tables/orders.md"):
        store.write(p, "x")
    local = LocalStore(tmp_path)
    for p in ("tables.md", "tables/orders.md"):
        local.write(p, "x")
    assert store.list() == local.list() == ["tables/", "tables.md"]


def test_export_is_conformant_by_construction(store):
    """ADR 0012: walk+read reproduces a conformant OKF bundle, no reassembly."""
    store.write("concepts/ledger.md",
                wrap_frontmatter("A ledger.", type="concept", title="Ledger"))
    exported = {rel: store.read(rel) for rel in store.walk()}
    assert check_pages(exported) == []


def test_primitives_work_over_xwiki_backend(store):
    """Backend switching: the same six primitives run unchanged on xWiki."""
    prims = Primitives(store, sources_dir=".")
    prims.write_file("wiki/tables/orders.md",
                     "---\ntype: Table\n---\nSee [c](/customers.md).\n")
    assert prims.read_file("wiki/tables/orders.md").endswith("customers.md).\n")
    assert prims.list_dir("wiki") == ["tables/"]
    hits = prims.grep(r"customers\.md")
    assert hits == ["wiki/tables/orders.md:4:See [c](/customers.md)."]


def test_link_rewritten_to_live_url_on_the_wire(store):
    """The reported bug: a stored '.md' cross-link has nothing to resolve
    against once xWiki serves the page (ADR 0017) — it must become the
    target's live view URL on the wire, not stay a bare '.md' href."""
    store = XWikiStore(FakePageClient(), space="WikiDemo", base_url="http://localhost:8080")
    store.write("tables/orders.md", "the target")  # only a real page is promoted (ADR 0021)
    store.write("index.md", "* [Orders](/tables/orders.md)\n")
    raw = store.client.get(["WikiDemo"], "index")
    assert "orders.md" not in raw
    assert "http://localhost:8080/bin/view/WikiDemo/tables/orders" in raw


def test_link_rewrite_reversed_on_read(store):
    store = XWikiStore(FakePageClient(), space="WikiDemo", base_url="http://localhost:8080")
    store.write("tables/orders.md", "the target")
    store.write("index.md", "* [Orders](/tables/orders.md)\n")
    assert "/bin/view/" in store.client.get(["WikiDemo"], "index")  # promoted on the wire
    assert store.read("index.md") == "* [Orders](/tables/orders.md)\n"


def test_page_title_comes_from_frontmatter(store):
    """xWiki's page title defaulted to the slug, so `payments_oncall_runbook`
    was the heading a reader saw and OKF `title:` only ever surfaced in
    index.md. Falls back to the slug when there is no frontmatter title —
    index.md and log.md have none, and the slug is right for them."""
    store.write("runbooks/payments-oncall.md",
                "---\ntype: Playbook\ntitle: Payments On-Call Runbook\n---\nbody\n")
    store.write("index.md", "# Catalog\n")
    assert store.client.titles[(("WikiDemo", "runbooks"), "payments-oncall")] \
        == "Payments On-Call Runbook"
    assert store.client.titles[(("WikiDemo",), "index")] == "index"


def test_dead_link_is_stored_as_text_not_a_link(store):
    """The reported 404 (ADR 0021, amended by ADR 0024): a catalog entry for a
    page that was never written must NOT be rewritten into a confident-looking
    live URL — and must not stay a plain '.md' href either, because xWiki
    renders that as a real <a href> against the web root that 404s on click.
    The label stays visible prose; the target rides in HTML comments, which
    render as nothing. No <a>, no raw markdown syntax on the page."""
    store = XWikiStore(FakePageClient(), space="WikiDemo", base_url="http://localhost:8080")
    store.write("services/invoicing-api.md", "real page\n")
    store.write("index.md", "* [Real](/services/invoicing-api.md)\n"
                            "* [Ghost](/services/ghost.md)\n")
    raw = store.client.get(["WikiDemo"], "index")
    assert "http://localhost:8080/bin/view/WikiDemo/services/invoicing-api" in raw
    assert "<!--okf-link:/services/ghost.md-->Ghost<!--/okf-link-->" in raw
    assert "](/services/ghost.md)" not in raw  # no dead href reaches the renderer
    assert store.read("index.md") == ("* [Real](/services/invoicing-api.md)\n"
                                      "* [Ghost](/services/ghost.md)\n")


def test_dead_link_survives_a_read_write_round_trip(store):
    """The de-link has to be reversible, or `refresh_stored_links` (read+write
    every page) would erase the forward-reference OKF §5.3 allows — and with it
    the evidence that a phantom page was ever narrated."""
    store = XWikiStore(FakePageClient(), space="WikiDemo", base_url="http://localhost:8080")
    page = "See [Ghost](/services/ghost.md) and [Anchored](/services/ghost.md#Verification).\n"
    store.write("index.md", page)
    for _ in range(2):
        store.write("index.md", store.read("index.md"))
    assert store.read("index.md") == page
    assert ("<!--okf-link:/services/ghost.md#Verification-->Anchored<!--/okf-link-->"
            in store.client.get(["WikiDemo"], "index"))


def test_anchored_link_is_rewritten_and_keeps_its_fragment(store):
    """LINK_RE used to require the href to END in '.md', so an anchored link was
    never rewritten and shipped raw (ADR 0021). The anchor must survive onto the
    live URL, and read() must put it back."""
    store = XWikiStore(FakePageClient(), space="WikiDemo", base_url="http://localhost:8080")
    store.write("services/payments.md", "target\n")
    page = "See [capture](/services/payments.md#Verification).\n"
    store.write("index.md", page)
    raw = store.client.get(["WikiDemo"], "index")
    assert "http://localhost:8080/bin/view/WikiDemo/services/payments#Verification" in raw
    assert ".md#" not in raw
    assert store.read("index.md") == page


def test_refresh_stored_links_heals_both_directions(store):
    """The repair path (ADR 0021). Nothing revisits a stored link, so a
    forward-reference written before its target stays inert forever and a
    dangling entry stays promoted forever. One post-Operation sweep fixes both."""
    from wikiagent.agent import refresh_stored_links

    store = XWikiStore(FakePageClient(), space="WikiDemo", base_url="http://localhost:8080")
    # written first, links to a page that does not exist yet -> not promoted
    store.write("services/a.md", "See [b](/services/b.md).\n")
    store.write("index.md", "* [Ghost](/services/ghost.md)\n")
    store.write("services/b.md", "I exist now.\n")
    # b did not exist when a was written, so a's link to it was de-linked
    assert ("<!--okf-link:/services/b.md-->b<!--/okf-link-->"
            in store.client.get(["WikiDemo", "services"], "a"))

    refresh_stored_links(store)

    assert "/bin/view/WikiDemo/services/b" in store.client.get(["WikiDemo", "services"], "a")
    assert ("<!--okf-link:/services/ghost.md-->Ghost<!--/okf-link-->"
            in store.client.get(["WikiDemo"], "index"))
    # content is otherwise untouched — the sweep is a link pass, not an edit
    assert store.read("services/a.md") == "See [b](/services/b.md).\n"


def test_refresh_stored_links_reports_dangling_targets(store):
    """An unresolvable link is invisible once rendered — it looks like any other
    link until someone clicks it — so the sweep names it instead of deleting it
    (OKF §5.3 allows a forward-reference; a human judges which this is)."""
    from wikiagent.agent import refresh_stored_links

    store.write("index.md", "* [Ghost](/services/ghost.md)\n"
                            "* [Real](/services/real.md)\n"
                            "* [Ext](https://github.com/x/y/README.md)\n")
    store.write("services/real.md", "here\n")
    assert refresh_stored_links(store) == ["services/ghost.md"]  # external ignored
    assert "services/ghost.md" in store.read("index.md")  # named, never removed


def test_local_store_stores_links_relative_to_the_page(tmp_path):
    """ADR 0021: a leading slash resolves against the filesystem/web root, not
    the bundle root, so the OKF form is dead on click in an editor or a GitHub
    preview. On disk it becomes a true relative path; read() reverses it."""
    store = LocalStore(tmp_path)
    store.write("index.md", "* [P](/services/payments.md)\n")
    store.write("services/payments.md",
                "See [states](/services/payment-states.md) and [r](/runbooks/x.md).\n")

    assert (tmp_path / "index.md").read_text(encoding="utf-8") == \
        "* [P](services/payments.md)\n"
    assert (tmp_path / "services" / "payments.md").read_text(encoding="utf-8") == \
        "See [states](payment-states.md) and [r](../runbooks/x.md).\n"
    # every other layer still sees the plain OKF bundle-relative convention
    assert store.read("index.md") == "* [P](/services/payments.md)\n"
    assert store.read("services/payments.md") == \
        "See [states](/services/payment-states.md) and [r](/runbooks/x.md).\n"


def test_local_store_leaves_a_legacy_absolute_link_alone_on_read(tmp_path):
    """A bundle authored before ADR 0021 has leading-slash links on disk.
    `_rewrite_links_out` never emits one, so the slash unambiguously means
    'already bundle-relative' — resolving it as page-relative would corrupt it."""
    store = LocalStore(tmp_path)
    (tmp_path / "services").mkdir()
    (tmp_path / "services" / "payments.md").write_text(
        "See [i](/services/invoicing-api.md).\n", encoding="utf-8")
    assert store.read("services/payments.md") == "See [i](/services/invoicing-api.md).\n"


def test_local_store_external_link_survives_the_round_trip(tmp_path):
    store = LocalStore(tmp_path)
    page = "* [Readme](https://github.com/x/y/README.md)\n"
    store.write("services/payments.md", page)
    assert (tmp_path / "services" / "payments.md").read_text(encoding="utf-8") == page
    assert store.read("services/payments.md") == page


def test_external_md_link_left_untouched(store):
    page = "* [Readme](https://github.com/x/y/README.md)\n"
    store.write("index.md", page)
    assert store.client.get(["WikiDemo"], "index") == page  # untouched on the wire
    assert store.read("index.md") == page


def test_make_store_selects_xwiki(monkeypatch):
    """make_store wires the real MCP client; stub it so no subprocess spawns."""
    import wikiagent.xwiki_client as xc
    monkeypatch.setattr(xc, "make_page_client", lambda cfg: FakePageClient())
    s = make_store("xwiki", xwiki={"space": "WikiDemo", "base_url": "http://localhost:8080"})
    assert isinstance(s, XWikiStore) and s.space == "WikiDemo"
    assert s.page_url("a.md") == "http://localhost:8080/bin/view/WikiDemo/a"


def test_make_store_still_selects_local(tmp_path):
    assert isinstance(make_store("local", wiki_dir=tmp_path), LocalStore)


def test_local_store_page_url_is_none(tmp_path):
    # LocalStore has no live URL — the answer renderer must render it locally instead.
    assert LocalStore(tmp_path).page_url("a.md") is None


def test_xwiki_store_page_url_maps_path_to_bin_view():
    store = XWikiStore(FakePageClient(), space="WikiDemo", base_url="http://localhost:8080")
    assert store.page_url("tables/orders.md") == \
        "http://localhost:8080/bin/view/WikiDemo/tables/orders"


def test_xwiki_store_page_url_strips_trailing_slash_on_base():
    store = XWikiStore(FakePageClient(), space="WikiDemo", base_url="http://localhost:8080/")
    assert store.page_url("index.md") == "http://localhost:8080/bin/view/WikiDemo/index"


class CountingPageClient(FakePageClient):
    """FakePageClient that records how often the space listing is fetched —
    one REST round-trip each, in the real client."""

    def __init__(self):
        super().__init__()
        self.list_calls = 0

    def list_all(self, spaces):
        self.list_calls += 1
        return super().list_all(spaces)


def test_walk_is_not_refetched_per_write(tmp_path):
    # refresh_stored_links re-writes every page after every Operation, and each
    # write needs the page list to decide which cross-links resolve. Re-listing
    # per write made that O(pages) redundant REST listings on top of the reads
    # and writes it already costs.
    from wikiagent.agent import refresh_stored_links

    store = XWikiStore(CountingPageClient(), space="WikiDemo")
    for i in range(8):
        store.write(f"svc/p{i}.md", f"---\ntype: Concept\n---\n\nbody {i}\n")
    store.client.list_calls = 0
    refresh_stored_links(store)
    assert store.client.list_calls <= 2, "page list re-fetched once per write"


def test_writing_a_new_page_invalidates_the_walk_cache(store):
    store.write("svc/a.md", "---\ntype: Concept\n---\n\nSee [B](/svc/b.md).\n")
    assert store.walk() == ["svc/a.md"]
    # B did not exist, so A's link to it was de-linked (ADR 0024)
    assert "okf-link" in store.client.pages[(("WikiDemo", "svc"), "a")]
    store.write("svc/b.md", "---\ntype: Concept\n---\n\nB body.\n")
    assert store.walk() == ["svc/a.md", "svc/b.md"]  # cache saw the new page
    # and the sweep can now promote A's link to a live URL
    store.write("svc/a.md", store.read("svc/a.md"))
    assert "/bin/view/WikiDemo/svc/b" in store.client.pages[(("WikiDemo", "svc"), "a")]
