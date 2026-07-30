import unittest

from app import SearchIndex, make_excerpt, tokenize


class SearchTests(unittest.TestCase):
    def setUp(self):
        self.index = SearchIndex()

    def test_relevant_document_is_first(self):
        results = self.index.search("TF-IDF текстовый поиск")
        self.assertEqual(results[0]["title"], "Объяснимый текстовый поиск")
        self.assertIn("поиск", results[0]["matched_terms"])

    def test_unknown_query_returns_empty_list(self):
        self.assertEqual(self.index.search("космонавтика"), [])

    def test_add_document_updates_index(self):
        document = self.index.add("Очереди задач", "Воркеры конкурентно обрабатывают фоновые задачи из очереди.", ["backend"])
        self.assertEqual(self.index.search("воркеры")[0]["id"], document["id"])

    def test_tokenization_and_excerpt(self):
        self.assertEqual(tokenize("Поиск для данных"), ["поиск", "данных"])
        self.assertIn("индекс", make_excerpt("Текст про индекс базы данных", ["индекс"]))


if __name__ == "__main__":
    unittest.main()
