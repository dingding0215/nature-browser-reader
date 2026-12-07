from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/nature-browser-reader/scripts"))
import find_related


def work(wid, title, abstract, doi=""):
    words = abstract.split()
    index = {}
    for i, word in enumerate(words):
        index.setdefault(word, []).append(i)
    return {"id": f"https://openalex.org/{wid}", "doi": f"https://doi.org/{doi}" if doi else None,
            "display_name": title, "publication_year": 2020, "cited_by_count": 3,
            "primary_location": {"source": {"display_name": "Journal"}}, "authorships": [],
            "abstract_inverted_index": index}


class FakeClient:
    def __init__(self):
        self.calls = []

    def get(self, path, **params):
        self.calls.append((path, params))
        if path.startswith("/works/doi:"):
            return {"id": "https://openalex.org/W0", "related_works": ["https://openalex.org/W1"], "referenced_works": ["https://openalex.org/W2"]}
        if params.get("filter", "").startswith("openalex:"):
            return {"results": [
                work("W1", "DVL outage inertial navigation", "inertial navigation during DVL outage for underwater vehicles"),
                work("W2", "Protein folding with graphs", "graph networks predict protein structure"),
            ]}
        if params.get("filter", "").startswith("cites:"):
            return {"results": [work("W3", "Pseudo DVL during outage", "pseudo velocity replaces DVL during outage in inertial navigation")]}
        return {"results": [work("W1", "DVL outage inertial navigation", "inertial navigation during DVL outage"),
                            work("W0", "Seed paper", "seed", doi="10.1/seed")]}


class FindRelatedTests(unittest.TestCase):
    def test_abstract_is_rebuilt_in_order(self):
        self.assertEqual(find_related.abstract({"b": [1], "a": [0], "c": [2]}), "a b c")

    def test_collect_merges_sources_and_drops_the_seed(self):
        client = FakeClient()
        items = find_related.collect(client, {"doi": "10.1/seed"}, "dvl outage", True)
        found = {item["openalex"]: item for item in items}
        self.assertNotIn("W0", found)
        self.assertEqual(sorted(found["W1"]["found_by"]), ["related", "search"])
        self.assertEqual(found["W2"]["found_by"], ["refs"])
        self.assertEqual(found["W3"]["found_by"], ["cites"])

    def test_similar_work_ranks_above_unrelated_work(self):
        items = find_related.collect(FakeClient(), {"doi": "10.1/seed"}, "", True)
        find_related.score(items, "Inertial navigation during DVL outage. The underwater vehicle loses bottom lock.")
        titles = [item["title"] for item in items]
        self.assertEqual(titles[-1], "Protein folding with graphs")
        self.assertIn("dvl outage", items[0]["shared_terms"])


if __name__ == "__main__":
    unittest.main()
