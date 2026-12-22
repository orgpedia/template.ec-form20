from types import SimpleNamespace

from ecform20.lines import F20LinesConfig, footer_words, printed_again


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


def test_footer_near_the_tables_size():
  p = page(3, word("a", "Page", 10, 2300, h=21, w=60), word("b", "3", 80, 2300, h=21), word("c", "3", 78, 2280, h=20))
  p.height = 2400
  assert footer_words(p, F20LinesConfig()) is None
  got = footer_words(p, F20LinesConfig(at_foot=0.94))
  assert got and [w.id for w in got] == ["a", "b"]
  p.height = 3000  # not at the page's foot
  assert footer_words(p, F20LinesConfig(at_foot=0.94)) is None
  assert "at_foot" not in F20LinesConfig().model_dump() and F20LinesConfig(at_foot=0.94).model_dump()["at_foot"] == 0.94


def test_footer_of_total():
  c = F20LinesConfig(of_total=True)
  run = [word("a", "Page", 10, 500, w=40), word("b", "3", 55, 500, w=10), word("c", "of", 70, 500, w=20), word("d", "12", 95, 500, w=20)]
  assert [w.id for w in footer_words(page(3, *run), c)] == ["a", "b", "c", "d"]
  assert footer_words(page(3, *run), F20LinesConfig()) is None
  assert footer_words(page(3, *run[:3]), c) is None
  assert footer_words(page(3, *run[:2], word("c", "of", 70, 540, w=20), run[3]), c) is None
  assert not {"of_total", "overprint"} & set(F20LinesConfig().model_dump()) and c.model_dump()["of_total"] is True


def test_printed_again():
  p = SimpleNamespace(page=1, words=[word("a", "4", 10, 100, w=10), word("b", "4", 13, 101, w=10), word("c", "4", 22, 100, w=10),
                                     word("d", "5", 10, 100, w=10)])
  assert printed_again(p) == {"b"}  # not the digit beside it, nor another word at the spot
