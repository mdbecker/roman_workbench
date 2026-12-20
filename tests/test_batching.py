import copy
import random

from roman_workbench.batching import group_by_products


def objects(*products):
    return [dict(id=str(i), candidate_products=list(uris)) for i, uris in enumerate(products)]


def cost(items, batch):
    return sum(len(set().union(*(set(o.get("candidate_products", ()))
                                 for o in items[i:i + batch])))
               for i in range(0, len(items), batch))


def test_group_shared_products_and_preserve_objects():
    items = objects(["a", "a", "b"], ["c"], ["b", "a"], ["c"])
    before = copy.deepcopy(items)
    grouped = group_by_products(items, 2)
    assert [o["id"] for o in grouped] == ["0", "2", "1", "3"]
    assert cost(grouped, 2) == 3
    assert items == before
    assert sorted(map(id, items)) == sorted(map(id, grouped))


def test_missing_products_and_tie_order():
    items = objects([], ["a"], [], ["b"])
    assert group_by_products(items, 2) == items
    assert group_by_products(items, 1) == items
    assert group_by_products(items, 99) == items
    assert group_by_products([], 4) == []
    try:
        group_by_products(items, 0)
    except ValueError:
        pass
    else:
        raise AssertionError("nonpositive batches must be rejected")


def test_exchange_and_greedy_never_increase_opens():
    rng = random.Random(42)
    for batch in (2, 4, 8):
        for _ in range(10):
            items = objects(*(rng.sample(range(25), rng.randrange(9)) for _ in range(37)))
            greedy = group_by_products(items, batch, exchange=False)
            grouped = group_by_products(items, batch)
            assert sorted(map(id, grouped)) == sorted(map(id, items))
            assert cost(grouped, batch) <= cost(greedy, batch) <= cost(items, batch)
            assert grouped == group_by_products(items, batch)


def test_exchange_finds_profitable_swap():
    items = objects([6, 0, 5], [0, 2, 1], [5, 6, 2], [2, 4, 1],
                    [4, 0, 6], [5, 1, 3], [5, 3, 4], [2, 4, 3])
    assert cost(group_by_products(items, 2, exchange=False), 2) == 18
    assert cost(group_by_products(items, 2), 2) == 17
