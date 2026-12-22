from types import SimpleNamespace

from ecform20.lines import F20LinesConfig, footer_words


def word(id, text, x, y, h=20, w=30):
  return SimpleNamespace(id=id, text=text, bbox=[x, y, x + w, y + h])


def page(n, *words):
  small = [word(f"s{i}", str(i), 100 * i, 100) for i in range(20)]
  return SimpleNamespace(page=n, words=small + list(words))


def test_footer_over_the_table():
  got = footer_words(page(3, word("a", "Page", 10, 500, h=54, w=110), word("b", "3", 130, 500, h=54)), F20LinesConfig())
  assert got and [w.id for w in got] == ["a", "b"]


def test_not_a_footer():
  c = F20LinesConfig()
  # another page's number; words of the table's own size; the number on another row; no words
  assert footer_words(page(3, word("a", "Page", 10, 500, h=54, w=110), word("b", "4", 130, 500, h=54)), c) is None
  assert footer_words(page(3, word("a", "Page", 10, 500), word("b", "3", 50, 500)), c) is None
  assert footer_words(page(3, word("a", "Page", 10, 500, h=54, w=110), word("b", "3", 130, 900, h=54)), c) is None
  assert footer_words(SimpleNamespace(page=1, words=[]), c) is None
