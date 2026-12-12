
from __future__ import annotations

import math
import random
import sys
from bisect import bisect_left, bisect_right
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

# =====================================================================
# 1. Хеш-функція: порядок-зберігаючий числовий код імені
# =====================================================================
#
# Кожен символ отримує код 1..37 (код 0 не використовується і служить
# заповнювачем). Код займає 2 десяткові цифри, тому число з 10 символів
# має 20 цифр. Оскільки коди йдуть у порядку українського алфавіту,
# порівняння чисел дає ті самі результати, що й алфавітне порівняння.

SYMBOLS = " '’-"                                 # коди 1..4
LETTERS = "абвгґдеєжзиіїйклмнопрстуфхцчшщьюя"   # 33 літери, коди 5..37
ALPHABET = SYMBOLS + LETTERS
CHAR_CODE = {ch: i + 1 for i, ch in enumerate(ALPHABET)}
BASE = 100       # кожен код — 2 десяткові цифри
HASH_LEN = 10    # скільки перших символів імені входять у числовий хеш

Key = Tuple[int, Tuple[int, ...]]   # (числовий хеш, повні коди імені)


def normalize(name: str) -> str:
    """Нижній регістр, один пробіл між словами, без пробілів на краях."""
    return " ".join(name.lower().split())


def name_codes(name: str) -> Tuple[int, ...]:
    """Ім'я -> кортеж кодів символів. Порядок кортежів = алфавітний порядок."""
    text = normalize(name)
    if not text:
        raise ValueError("Ім'я не може бути порожнім")
    try:
        return tuple(CHAR_CODE[ch] for ch in text)
    except KeyError as exc:
        raise ValueError(
            f"Символ {exc.args[0]!r} не входить в алфавіт (ім'я {name!r})"
        ) from None


def _hash_from_codes(codes: Tuple[int, ...]) -> int:
    head = codes[:HASH_LEN]
    value = 0
    for c in head + (0,) * (HASH_LEN - len(head)):
        value = value * BASE + c
    return value


def hash_index(name: str) -> int:
    """Числовий хеш імені (перші HASH_LEN символів, кожен — 2 цифри)."""
    return _hash_from_codes(name_codes(name))


def make_key(name: str) -> Key:
    """Ключ дерева: (хеш, повні коди).

    Для імен до HASH_LEN символів хеш однозначний і монотонний.
    Для довших імен однакові хеші розв'язуються повними кодами.
    Порядок ключів завжди збігається з алфавітним порядком імен.
    """
    codes = name_codes(name)
    return (_hash_from_codes(codes), codes)


def key_str(key: Key) -> str:
    """Представлення ключа у вигляді 20-цифрового числа (для друку)."""
    return f"{key[0]:0{2 * HASH_LEN}d}"


# =====================================================================
# 2. Вузли та записи
# =====================================================================

@dataclass
class Record:
    name: str
    phones: List[str] = field(default_factory=list)


class Leaf:
    """Листок: ключі, записи і посилання на сусідні листки."""
    is_leaf = True

    def __init__(self) -> None:
        self.keys: List[Key] = []
        self.values: List[Record] = []
        self.prev: Optional["Leaf"] = None
        self.next: Optional["Leaf"] = None


class Internal:
    """Внутрішній вузол: роздільники (ключі) і нащадки (len(children) = len(keys)+1)."""
    is_leaf = False

    def __init__(self, keys=None, children=None) -> None:
        self.keys: List[Key] = keys if keys is not None else []
        self.children: list = children if children is not None else []


class TreeFullError(Exception):
    """Вставка неможлива: дерево досягло максимальної глибини."""


# =====================================================================
# 3. B+ дерево
# =====================================================================

class BPlusTree:
    ORDER = 4
    MAX_DEPTH = 3
    MAX_KEYS = ORDER - 1                          # 3
    MIN_LEAF_KEYS = math.ceil((ORDER - 1) / 2)    # 2
    MIN_CHILDREN = math.ceil(ORDER / 2)           # 2

    def __init__(self) -> None:
        self.root = Leaf()
        self.height = 1          # кількість рівнів (лише листок = 1)
        self._names = 0

    def __len__(self) -> int:
        return self._names

    def __contains__(self, name: str) -> bool:
        return self.search(name) is not None

    # ------------------------------------------------------------------
    # службові методи
    # ------------------------------------------------------------------
    def _descend(self, key: Key):
        """Спуск від кореня до листка. Повертає (листок, шлях)."""
        path = []
        node = self.root
        while not node.is_leaf:
            i = bisect_right(node.keys, key)
            path.append((node, i))
            node = node.children[i]
        return node, path

    def _first_leaf(self) -> Leaf:
        node = self.root
        while not node.is_leaf:
            node = node.children[0]
        return node

    # ------------------------------------------------------------------
    # пошук
    # ------------------------------------------------------------------
    def search(self, name: str) -> Optional[Record]:
        """Точний пошук імені. Повертає Record або None."""
        key = make_key(name)
        leaf, _ = self._descend(key)
        i = bisect_left(leaf.keys, key)
        if i < len(leaf.keys) and leaf.keys[i] == key:
            return leaf.values[i]
        return None

    def find_greater(self, name: str, inclusive: bool = False) -> List[Record]:
        """Усі імена, більші за name (алфавітно), у зростаючому порядку."""
        key = make_key(name)
        leaf, _ = self._descend(key)
        i = bisect_left(leaf.keys, key) if inclusive else bisect_right(leaf.keys, key)
        result: List[Record] = []
        while leaf is not None:
            result.extend(leaf.values[i:])
            leaf = leaf.next
            i = 0
        return result

    def find_less(self, name: str, inclusive: bool = False) -> List[Record]:
        """Усі імена, менші за name (алфавітно), у зростаючому порядку."""
        key = make_key(name)
        leaf, _ = self._descend(key)
        i = bisect_right(leaf.keys, key) if inclusive else bisect_left(leaf.keys, key)
        result: List[Record] = []
        while leaf is not None:
            result.extend(reversed(leaf.values[:i]))
            leaf = leaf.prev
            if leaf is not None:
                i = len(leaf.keys)
        result.reverse()
        return result

    def items(self):
        """Усі записи у алфавітному порядку (обхід листків зліва направо)."""
        leaf = self._first_leaf()
        while leaf is not None:
            yield from leaf.values
            leaf = leaf.next

    # ------------------------------------------------------------------
    # вставка
    # ------------------------------------------------------------------
    def insert(self, name: str, phone: str) -> None:
        key = make_key(name)
        leaf, path = self._descend(key)
        i = bisect_left(leaf.keys, key)
        if i < len(leaf.keys) and leaf.keys[i] == key:
            leaf.values[i].phones.append(phone)        # те саме ім'я — додаємо номер
            return

        # Перевірка ДО змін: чи приведе вставка до нового рівня (кореня поділено)?
        needs_new_level = (
            len(leaf.keys) == self.MAX_KEYS
            and all(len(node.keys) == self.MAX_KEYS for node, _ in path)
        )
        if needs_new_level and self.height >= self.MAX_DEPTH:
            raise TreeFullError(
                f"Не можна вставити {name!r}: досягнуто максимальну глибину {self.MAX_DEPTH}"
            )

        leaf.keys.insert(i, key)
        leaf.values.insert(i, Record(name.strip(), [phone]))
        self._names += 1

        if len(leaf.keys) > self.MAX_KEYS:
            right, sep = self._split_leaf(leaf)
            self._insert_into_parent(path, leaf, sep, right)

    def _split_leaf(self, leaf: Leaf):
        mid = (len(leaf.keys) + 1) // 2          # 4 ключі -> 2 + 2
        right = Leaf()
        right.keys = leaf.keys[mid:]
        right.values = leaf.values[mid:]
        del leaf.keys[mid:]
        del leaf.values[mid:]
        right.prev = leaf
        right.next = leaf.next
        if leaf.next is not None:
            leaf.next.prev = right
        leaf.next = right
        return right, right.keys[0]               # роздільник копіюється вгору

    def _insert_into_parent(self, path, left, sep: Key, right) -> None:
        if not path:                               # розділився корінь -> новий рівень
            self.root = Internal([sep], [left, right])
            self.height += 1
            return
        parent, idx = path.pop()
        parent.keys.insert(idx, sep)
        parent.children.insert(idx + 1, right)
        if len(parent.keys) > self.MAX_KEYS:       # 4 роздільники -> ділимо вузол
            mid = len(parent.keys) // 2
            up = parent.keys[mid]                  # роздільник іде вгору (не копіюється)
            new_node = Internal(parent.keys[mid + 1:], parent.children[mid + 1:])
            del parent.keys[mid:]
            del parent.children[mid + 1:]
            self._insert_into_parent(path, parent, up, new_node)

    # ------------------------------------------------------------------
    # видалення
    # ------------------------------------------------------------------
    def delete(self, name: str) -> bool:
        """Видаляє ім'я (разом з усіма його номерами). True, якщо було що видаляти."""
        key = make_key(name)
        leaf, path = self._descend(key)
        i = bisect_left(leaf.keys, key)
        if i >= len(leaf.keys) or leaf.keys[i] != key:
            return False
        del leaf.keys[i]
        del leaf.values[i]
        self._names -= 1
        self._rebalance(leaf, path)
        return True

    def _underflow(self, node) -> bool:
        if node.is_leaf:
            return len(node.keys) < self.MIN_LEAF_KEYS
        return len(node.children) < self.MIN_CHILDREN

    @staticmethod
    def _unlink(leaf: Leaf) -> None:
        if leaf.prev is not None:
            leaf.prev.next = leaf.next
        if leaf.next is not None:
            leaf.next.prev = leaf.prev

    def _rebalance(self, node, path) -> None:
        """Відновлює мінімальну заповненість, піднімаючись від листка до кореня."""
        while path and self._underflow(node):
            parent, idx = path.pop()
            left = parent.children[idx - 1] if idx > 0 else None
            right = parent.children[idx + 1] if idx + 1 < len(parent.children) else None

            if node.is_leaf:
                if left is not None and len(left.keys) > self.MIN_LEAF_KEYS:
                    node.keys.insert(0, left.keys.pop())          # позичаємо зліва
                    node.values.insert(0, left.values.pop())
                    parent.keys[idx - 1] = node.keys[0]
                    return
                if right is not None and len(right.keys) > self.MIN_LEAF_KEYS:
                    node.keys.append(right.keys.pop(0))           # позичаємо справа
                    node.values.append(right.values.pop(0))
                    parent.keys[idx] = right.keys[0]
                    return
                if left is not None:                              # зливаємо з лівим
                    left.keys += node.keys
                    left.values += node.values
                    self._unlink(node)
                    del parent.keys[idx - 1]
                    del parent.children[idx]
                else:                                             # зливаємо правий
                    node.keys += right.keys
                    node.values += right.values
                    self._unlink(right)
                    del parent.keys[idx]
                    del parent.children[idx + 1]
            else:
                if left is not None and len(left.children) > self.MIN_CHILDREN:
                    node.children.insert(0, left.children.pop())
                    node.keys.insert(0, parent.keys[idx - 1])
                    parent.keys[idx - 1] = left.keys.pop()
                    return
                if right is not None and len(right.children) > self.MIN_CHILDREN:
                    node.children.append(right.children.pop(0))
                    node.keys.append(parent.keys[idx])
                    parent.keys[idx] = right.keys.pop(0)
                    return
                if left is not None:
                    left.keys += [parent.keys[idx - 1]] + node.keys
                    left.children += node.children
                    del parent.keys[idx - 1]
                    del parent.children[idx]
                else:
                    node.keys += [parent.keys[idx]] + right.keys
                    node.children += right.children
                    del parent.keys[idx]
                    del parent.children[idx + 1]
            node = parent

        # корінь з одним нащадком -> дерево стає на рівень нижчим
        if not self.root.is_leaf and len(self.root.children) == 1:
            self.root = self.root.children[0]
            self.height -= 1

    # ------------------------------------------------------------------
    # діагностика
    # ------------------------------------------------------------------
    def trace(self, name: str) -> List[str]:
        """Опис шляху пошуку імені від кореня до листка."""
        key = make_key(name)
        lines = []
        node, depth = self.root, 1
        while not node.is_leaf:
            i = bisect_right(node.keys, key)
            seps = ", ".join(key_str(k) for k in node.keys) or "—"
            lines.append(
                f"рівень {depth} (внутрішній): роздільники [{seps}] -> нащадок #{i}"
            )
            node = node.children[i]
            depth += 1
        j = bisect_left(node.keys, key)
        found = j < len(node.keys) and node.keys[j] == key
        here = ", ".join(key_str(k) for k in node.keys) or "порожньо"
        lines.append(
            f"рівень {depth} (листок): ключі [{here}] -> "
            f"{'ЗНАЙДЕНО' if found else 'немає такого імені'}"
        )
        return lines

    def print_tree(self) -> None:
        def show(node, depth: int) -> None:
            pad = "    " * depth
            if node.is_leaf:
                body = ", ".join(
                    f"{r.name} [{key_str(k)}]" for k, r in zip(node.keys, node.values)
                )
                print(f"{pad}ЛИСТ: {body or '(порожньо)'}")
            else:
                seps = ", ".join(key_str(k) for k in node.keys)
                print(f"{pad}ВУЗОЛ роздільники: [{seps}]")
                for child in node.children:
                    show(child, depth + 1)
        show(self.root, 0)

    def check_invariants(self) -> None:
        """Перевіряє всі властивості B+ дерева. AssertionError — якщо щось порушено."""
        leaves = []

        def walk(node, depth, lo, hi) -> None:
            assert depth <= self.MAX_DEPTH, "глибина перевищила максимум"
            assert node.keys == sorted(node.keys), "ключі не впорядковані"
            assert len(set(node.keys)) == len(node.keys), "дубльовані ключі"
            for k in node.keys:
                assert (lo is None or k >= lo) and (hi is None or k < hi), "ключ поза межами"
            if node.is_leaf:
                assert len(node.values) == len(node.keys)
                assert len(node.keys) <= self.MAX_KEYS, "переповнений листок"
                if node is not self.root:
                    assert len(node.keys) >= self.MIN_LEAF_KEYS, "недозаповнений листок"
                leaves.append((depth, node))
                return
            assert len(node.children) == len(node.keys) + 1
            assert self.MIN_CHILDREN <= len(node.children) <= self.ORDER, "некоректна кількість нащадків"
            bounds = [lo] + node.keys + [hi]
            for i, child in enumerate(node.children):
                walk(child, depth + 1, bounds[i], bounds[i + 1])

        walk(self.root, 1, None, None)
        assert {d for d, _ in leaves} == {self.height}, "листки на різній глибині"

        chain = []
        leaf = self._first_leaf()
        while leaf is not None:
            chain.append(leaf)
            leaf = leaf.next
        assert chain == [n for _, n in leaves], "ланцюжок листків пошкоджено"
        for i, lf in enumerate(chain):
            assert lf.prev is (chain[i - 1] if i else None), "зворотні посилання пошкоджено"
        assert sum(len(n.keys) for n in chain) == self._names, "лічильник не збігається"


# =====================================================================
# 4. Допоміжне: генератор імен, демонстрація, самоперевірка, інтерактив
# =====================================================================

def rand_name(rnd: random.Random) -> str:
    n = rnd.randint(1, 13)
    chars = [rnd.choice(LETTERS) for _ in range(n)]
    if n > 3 and rnd.random() < 0.3:
        chars[rnd.randint(1, n - 2)] = " "
    return "".join(chars)


def demo() -> BPlusTree:
    tree = BPlusTree()
    names = [
        "Агада", "Шевченко", "Заєць", "Курча", "Зайченко", "Іваненко",
        "Петренко", "Ґудзь", "Зайчатко", "Бондар", "Ткачук", "Ющенко",
        "Коваль", "Мельник", "Гончар", "Ладан", "Довгань", "Яценко",
        "Андрійчук", "Барановський", "Журба", "Ващенко",
    ]
    print("=" * 70)
    print("ВСТАВКА ІМЕН")
    print("=" * 70)
    for i, name in enumerate(names):
        tree.insert(name, f"+380 67 {i:03d} 00 00")
    print(f"Записів: {len(tree)}, висота дерева: {tree.height}\n")
    tree.print_tree()

    print("\n" + "=" * 70)
    print("ХЕШ-КОДИ (перші 10 символів, 2 цифри на символ)")
    print("=" * 70)
    for name in ["Агада", "Заєць", "Зайченко", "Зайчатко", "Заєць"]:
        print(f"{name:<12} -> {key_str(make_key(name))}  (коди {list(name_codes(name))})")

    print("\n" + "=" * 70)
    print("ПОШУК ЗА ІМ'ЯМ")
    print("=" * 70)
    for q in ["Зайченко", "Курча", "Невідомий"]:
        print(f"\nПошук: {q}")
        for line in tree.trace(q):
            print("   ", line)
        rec = tree.search(q)
        print("   Результат:", rec.phones if rec else "не знайдено")

    print("\n" + "=" * 70)
    print("ПОШУК ВСІХ ІМЕН БІЛЬШИХ / МЕНШИХ ЗА ЗАДАНЕ")
    print("=" * 70)
    print("Більші за 'Зайць':", [r.name for r in tree.find_greater("Заєць")])
    print("Менші за 'Зайченко':", [r.name for r in tree.find_less("Зайченко")])
    print("Менші або рівні 'Заєць':", [r.name for r in tree.find_less("Заєць", inclusive=True)])

    print("\n" + "=" * 70)
    print("ВИДАЛЕННЯ")
    print("=" * 70)
    for name in ["Зайченко", "Курча", "Агада", "Ющенко"]:
        print(f"Видалити {name!r}: {tree.delete(name)}")
    tree.check_invariants()
    print(f"Після видалення: записів {len(tree)}, висота {tree.height}\n")
    tree.print_tree()
    return tree


def capacity_experiment() -> None:
    print("\n" + "=" * 70)
    print("МАКСИМАЛЬНА ЄМНІСТЬ ПРИ ОРДЕР=4, ГЛИБИНА<=3")
    print("=" * 70)
    rnd = random.Random(7)
    pool = set()
    while len(pool) < 300:
        pool.add(rand_name(rnd))
    variants = [
        ("у порядку зростання", sorted(pool, key=name_codes)),
        ("у випадковому порядку", rnd.sample(sorted(pool), len(pool))),
    ]
    for label, order in variants:
        tree = BPlusTree()
        count = 0
        for name in order:
            try:
                tree.insert(name, "0")
                count += 1
            except TreeFullError:
                break
        tree.check_invariants()
        print(f"Вставки {label}: вміщено {count} записів, висота {tree.height}")


def self_test(trials: int = 150, seed: int = 1) -> None:
    rnd = random.Random(seed)

    # 1) Порядок-зберігаючість хешу (для імен до HASH_LEN символів)
    for _ in range(5000):
        a = rand_name(rnd)[:HASH_LEN]
        b = rand_name(rnd)[:HASH_LEN]
        if normalize(a) != normalize(b):
            assert (name_codes(a) < name_codes(b)) == (hash_index(a) < hash_index(b)), (a, b)

    # 2) Ключ дерева впорядковує імена так само, як алфавіт
    for _ in range(5000):
        a, b = rand_name(rnd), rand_name(rnd)
        if normalize(a) != normalize(b):
            assert (make_key(a) < make_key(b)) == (name_codes(a) < name_codes(b))

    # 3) Випадкові операції вставки/видалення порівняно з еталоном
    capacity_hits = 0
    for _ in range(trials):
        pool = list({rand_name(rnd) for _ in range(60)})
        tree, ref = BPlusTree(), {}
        for _ in range(300):
            name = rnd.choice(pool)
            if rnd.random() < 0.55:
                try:
                    tree.insert(name, "p")
                except TreeFullError:
                    capacity_hits += 1
                    continue
                ref[name] = ref.get(name, 0) + 1
            else:
                assert tree.delete(name) == (name in ref)
                ref.pop(name, None)
            tree.check_invariants()
            assert len(tree) == len(ref)

        order = sorted(ref, key=name_codes)
        assert [r.name for r in tree.items()] == order
        for name in pool:
            rec = tree.search(name)
            assert (rec is None) == (name not in ref)
            if rec is not None:
                assert len(rec.phones) == ref[name]
        for q in pool[:20]:
            assert [r.name for r in tree.find_greater(q)] == [n for n in order if name_codes(n) > name_codes(q)]
            assert [r.name for r in tree.find_greater(q, True)] == [n for n in order if name_codes(n) >= name_codes(q)]
            assert [r.name for r in tree.find_less(q)] == [n for n in order if name_codes(n) < name_codes(q)]
            assert [r.name for r in tree.find_less(q, True)] == [n for n in order if name_codes(n) <= name_codes(q)]

    print(f"Самоперевірка пройдена: {trials} випадкових сценаріїв, "
          f"спроб вставки поза ємністю: {capacity_hits}.")


def interactive(tree: BPlusTree) -> None:
    print("Команди: find <ім'я> | gt <ім'я> | ge <ім'я> | lt <ім'я> | le <ім'я>")
    print("         add <ім'я>;<телефон> | del <ім'я> | tree | quit")
    while True:
        try:
            line = input("> ").strip()
        except EOFError:
            break
        if not line:
            continue
        cmd, _, arg = line.partition(" ")
        cmd, arg = cmd.lower(), arg.strip()
        try:
            if cmd == "quit":
                break
            elif cmd == "find":
                rec = tree.search(arg)
                print("\n".join(tree.trace(arg)))
                print("Телефони:", rec.phones if rec else "не знайдено")
            elif cmd in ("gt", "ge", "lt", "le"):
                if cmd in ("gt", "ge"):
                    res = tree.find_greater(arg, inclusive=(cmd == "ge"))
                else:
                    res = tree.find_less(arg, inclusive=(cmd == "le"))
                print(", ".join(r.name for r in res) or "немає")
            elif cmd == "add":
                name, _, phone = arg.partition(";")
                tree.insert(name, phone.strip() or "—")
                print("Додано.")
            elif cmd == "del":
                print("Видалено." if tree.delete(arg) else "Такого імені немає.")
            elif cmd == "tree":
                tree.print_tree()
            else:
                print("Невідома команда.")
        except (ValueError, TreeFullError) as exc:
            print("Помилка:", exc)


if __name__ == "__main__":
    if "--interactive" in sys.argv:
        interactive(demo())
    else:
        demo()
        capacity_experiment()
        self_test()
