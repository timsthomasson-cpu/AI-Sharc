"""parse_json_ld must not crash on odd JSON-LD values (Speedy Electric & A/C, Dec 2026:
"'bool' object is not iterable")."""
from aisharc_harness.evidence.fetchers import parse_json_ld


def _page(ld):
    return '<script type="application/ld+json">%s</script>' % ld


def test_graph_true_does_not_crash():
    assert parse_json_ld(_page('{"@context":"https://schema.org","@graph":true}'))["present"] is False


def test_graph_single_object():
    out = parse_json_ld(_page('{"@graph":{"@type":"HVACBusiness","name":"X"}}'))
    assert out["present"] is True


def test_type_bool_or_list_with_non_strings():
    assert parse_json_ld(_page('{"@type":true,"name":"X"}'))["present"] is False
    assert parse_json_ld(_page('{"@type":[null,"Electrician"],"name":"X"}'))["present"] is True


def test_normal_graph_still_found():
    out = parse_json_ld(_page('{"@graph":[{"@type":"WebSite"},{"@type":"LocalBusiness","name":"X"}]}'))
    assert out["present"] is True
