"""
Модульні тести для B+ дерева телефонного довідника.

Запуск:
  python3 -m unittest -v test_bplus_phonebook
"""
import unittest

from bplus_phonebook import (
    LETTERS,
    BPlusTree,
    TreeFullError,
    hash_index,
    key_str,
    make_key,
    name_codes,
)


def word(i, width):
    """Унікальне слово з українських літер для числа i (без цифр)."""
    chars = []
    for _ in range(width):
        i, r = divmod(i, len(LETTERS))
        chars.append(LETTERS[r])
    return "".join(chars)


def build(names):
    tree = BPlusTree()
    for i, name in enumerate(names):
        tree.insert(name, f"+380{i:09d}")
    return tree


def names_of(records):
    return [r.name for r in records]


class TestHashFunction(unittest.TestCase):
    def test_letter_codes_follow_ukrainian_alphabet(self):
        self.assertEqual(name_codes("а"), (5,))     # перша літера -> код 5
        self.assertEqual(name_codes("я"), (37,))    # остання літера -> код 37
        self.assertEqual(name_codes("ґ"), (9,))     # ґ стоїть після г

    def test_normalization_lowercase_and_spaces(self):
        self.assertEqual(name_codes("  АГАДА  "), name_codes("агада"))
        self.assertEqual(name_codes("Іван   Петренко"), name_codes("іван петренко"))

    def test_hash_is_20_digits_with_zero_padding(self):
        self.assertEqual(key_str(make_key("Агада")), "05080510050000000000")
        self.assertEqual(hash_index("Агада"), 5080510050000000000)

    def test_hash_order_matches_alphabet_for_short_names(self):
        pairs = [("а", "б"), ("заєць", "зайченко"), ("заєць", "заєцьк"),
                 ("зайчатко", "зайченко"), ("ґудзь", "довгань"), ("я", "яя")]
        for a, b in pairs:
            with self.subTest(a=a, b=b):
                self.assertLess(name_codes(a), name_codes(b))
                self.assertLess(hash_index(a), hash_index(b))

    def test_prefix_is_smaller_than_longer_word(self):
        self.assertLess(make_key("заєць"), make_key("заєцьк"))

    def test_long_names_with_same_first_10_chars_are_ordered_by_full_codes(self):
        a = "абвгдеєжзик"          # 11 символів
        b = "абвгдеєжзика"         # 12 символів, перші 10 такі самі
        self.assertEqual(hash_index(a), hash_index(b))
        self.assertLess(make_key(a), make_key(b))

    def test_key_order_equals_alphabetical_order(self):
        names = ["ґудзь", "агада", "заєць", "я", "зайченко", "ш", "аб", "абв"]
        by_key = sorted(names, key=make_key)
        by_codes = sorted(names, key=name_codes)
        self.assertEqual(by_key, by_codes)

    def test_invalid_input_raises(self):
        with self.assertRaises(ValueError):
            name_codes("")
        with self.assertRaises(ValueError):
            name_codes("   ")
        with self.assertRaises(ValueError):
            name_codes("Smith")      # латиниця не входить в алфавіт
        with self.assertRaises(ValueError):
            name_codes("Іван1")      # цифра не входить в алфавіт


class TestInsertAndSearch(unittest.TestCase):
    def test_empty_tree_search_returns_none(self):
        tree = BPlusTree()
        self.assertIsNone(tree.search("Агада"))
        self.assertEqual(len(tree), 0)
        tree.check_invariants()

    def test_insert_then_search(self):
        tree = BPlusTree()
        tree.insert("Агада", "111")
        rec = tree.search("Агада")
        self.assertIsNotNone(rec)
        self.assertEqual(rec.name, "Агада")
        self.assertEqual(rec.phones, ["111"])
        self.assertIn("Агада", tree)
        self.assertNotIn("Бондар", tree)

    def test_search_is_case_insensitive(self):
        tree = build(["Агада"])
        self.assertIsNotNone(tree.search("АГАДА"))

    def test_same_name_collects_several_phones(self):
        tree = BPlusTree()
        tree.insert("Коваль", "111")
        tree.insert("Коваль", "222")
        self.assertEqual(len(tree), 1)
        self.assertEqual(tree.search("Коваль").phones, ["111", "222"])

    def test_leaf_split_gives_two_plus_two_and_separator_is_copied_up(self):
        tree = build(["а", "б", "в", "г"])   # 4 ключі -> розщеплення листка
        self.assertEqual(tree.height, 2)
        left, right = tree.root.children
        self.assertEqual(names_of(left.values), ["а", "б"])
        self.assertEqual(names_of(right.values), ["в", "г"])
        self.assertEqual(tree.root.keys[0], right.keys[0])
        tree.check_invariants()

    def test_three_keys_stay_in_root_leaf(self):
        tree = build(["а", "б", "в"])
        self.assertEqual(tree.height, 1)
        self.assertTrue(tree.root.is_leaf)

    def test_items_are_in_alphabetical_order(self):
        names = ["Шевченко", "Агада", "Ґудзь", "Заєць", "Бондар", "Зайченко", "Іваненко"]
        tree = build(names)
        self.assertEqual(names_of(tree.items()), sorted(names, key=name_codes))
        tree.check_invariants()

    def test_trace_reports_found_and_missing(self):
        tree = build(["Агада", "Заєць", "Курча", "Ладан", "Мельник"])
        self.assertIn("ЗНАЙДЕНО", tree.trace("Заєць")[-1])
        self.assertIn("немає", tree.trace("Невідомий")[-1])


class TestRangeQueries(unittest.TestCase):
    NAMES = ["Агада", "Андрійчук", "Бондар", "Гончар", "Заєць",
             "Зайченко", "Іваненко", "Курча", "Ладан", "Шевченко"]

    def setUp(self):
        self.tree = build(self.NAMES)

    def test_greater_than_exclusive(self):
        self.assertEqual(names_of(self.tree.find_greater("Заєць")),
                         ["Зайченко", "Іваненко", "Курча", "Ладан", "Шевченко"])

    def test_greater_than_inclusive(self):
        self.assertEqual(names_of(self.tree.find_greater("Заєць", inclusive=True))[0], "Заєць")

    def test_less_than_exclusive(self):
        self.assertEqual(names_of(self.tree.find_less("Зайченко")),
                         ["Агада", "Андрійчук", "Бондар", "Гончар", "Заєць"])

    def test_less_than_inclusive(self):
        self.assertEqual(names_of(self.tree.find_less("Заєць", inclusive=True))[-1], "Заєць")

    def test_query_name_not_in_tree(self):
        # 'Зв' не є в дереві: більші — все, що від 'І' і далі; менші — до Заєць включно
        self.assertEqual(names_of(self.tree.find_greater("Зв")),
                         ["Іваненко", "Курча", "Ладан", "Шевченко"])
        self.assertEqual(names_of(self.tree.find_less("Зв"))[-1], "Зайченко")

    def test_bounds_return_empty_or_everything(self):
        self.assertEqual(self.tree.find_greater("я"), [])
        self.assertEqual(self.tree.find_less("а"), [])
        self.assertEqual(len(self.tree.find_greater("а")), len(self.NAMES))

    def test_range_crosses_many_leaves(self):
        all_names = names_of(self.tree.items())
        self.assertEqual(names_of(self.tree.find_greater(all_names[0])), all_names[1:])
        self.assertEqual(names_of(self.tree.find_less(all_names[-1])), all_names[:-1])


class TestDelete(unittest.TestCase):
    def test_delete_missing_returns_false(self):
        tree = build(["Агада"])
        self.assertFalse(tree.delete("Бондар"))
        self.assertEqual(len(tree), 1)

    def test_delete_from_leaf_without_underflow(self):
        tree = build(["а", "б", "в", "г", "д"])
        self.assertTrue(tree.delete("д"))
        self.assertNotIn("д", tree)
        tree.check_invariants()

    def test_borrow_from_right_sibling(self):
        tree = build(["а", "б", "в", "г", "д"])  # листки: [а,б] [в,г,д]
        self.assertTrue(tree.delete("а"))         # [б] недозаповнений -> позичає з правого
        tree.check_invariants()
        self.assertEqual(names_of(tree.items()), ["б", "в", "г", "д"])

    def test_merge_leaves_and_collapse_root(self):
        tree = build(["а", "б", "в", "г"])        # листки: [а,б] [в,г]
        self.assertEqual(tree.height, 2)
        self.assertTrue(tree.delete("а"))
        self.assertTrue(tree.delete("б"))         # листки зливаються, корінь стає листком
        tree.check_invariants()
        self.assertEqual(tree.height, 1)
        self.assertTrue(tree.root.is_leaf)
        self.assertEqual(names_of(tree.items()), ["в", "г"])

    def test_delete_everything_leaves_empty_tree(self):
        names = ["Агада", "Андрійчук", "Бондар", "Гончар", "Заєць", "Зайченко", "Курча"]
        tree = build(names)
        for name in names:
            self.assertTrue(tree.delete(name))
            tree.check_invariants()
        self.assertEqual(len(tree), 0)
        self.assertEqual(tree.height, 1)
        self.assertEqual(list(tree.items()), [])

    def test_deleted_key_can_be_inserted_again(self):
        tree = build(["а", "б", "в", "г"])
        tree.delete("в")
        tree.insert("в", "999")
        tree.check_invariants()
        self.assertEqual(tree.search("в").phones, ["999"])

    def test_delete_keeps_links_consistent(self):
        names = [chr(c) for c in range(ord("а"), ord("м"))]  # 12 літер
        tree = build(names)
        for name in names[::2]:
            tree.delete(name)
            tree.check_invariants()
        self.assertEqual(names_of(tree.items()), names[1::2])


class TestDepthLimit(unittest.TestCase):
    def test_depth_never_exceeds_three(self):
        tree = BPlusTree()
        inserted = 0
        for i in range(500):
            name = word(i, 5)
            try:
                tree.insert(name, "0")
            except TreeFullError:
                break
            inserted += 1
        self.assertLessEqual(tree.height, BPlusTree.MAX_DEPTH)
        tree.check_invariants()
        self.assertGreater(inserted, 0)

    def test_overflow_raises_and_leaves_tree_unchanged(self):
        tree = BPlusTree()
        names = []
        for i in range(10_000):
            name = word(i, 5)
            try:
                tree.insert(name, "0")
                names.append(name)
            except TreeFullError:
                break
        else:
            self.fail("очікували TreeFullError")
        self.assertEqual(tree.height, BPlusTree.MAX_DEPTH)
        before = len(tree)
        with self.assertRaises(TreeFullError):
            tree.insert("ящеслово", "1")
        self.assertEqual(len(tree), before)      # стан не змінився
        tree.check_invariants()
        # уже наявне ім'я все ще можна дописати (це не розширює дерево)
        tree.insert(names[0], "2")
        self.assertEqual(len(tree.search(names[0]).phones), 2)

    def test_capacity_bounded_by_theory(self):
        tree = BPlusTree()
        for i in range(1000):
            try:
                tree.insert(word(i, 5), "0")
            except TreeFullError:
                break
        self.assertLessEqual(len(tree), 48)      # (order-1) * order^(depth-1)


if __name__ == "__main__":
    unittest.main()
