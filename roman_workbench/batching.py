"""Deterministic scheduling of a fixed cohort to reuse archive products."""
from collections import Counter, defaultdict


def group_by_products(objects, batch_size, *, exchange=True):
    """Return objects reordered in batches with overlapping candidate products.

    Each object remains present exactly once. The archive-open estimate is the
    sum of distinct product URIs in each batch. Greedy grouping uses an inverted
    index, then optional local exchanges reduce this estimate further. Equal
    scores are resolved in input order. No object or candidate list is changed.
    """
    if batch_size < 1:
        raise ValueError("batch_size must be positive")
    objects = list(objects)
    if batch_size == 1 or batch_size >= len(objects):
        return objects
    products = [set(obj.get("candidate_products", ())) for obj in objects]
    index = defaultdict(set)
    for i, uris in enumerate(products):
        for uri in uris:
            index[uri].add(i)
    remaining = dict.fromkeys(range(len(objects)))
    order = []

    def take(i):
        del remaining[i]
        for uri in products[i]:
            index[uri].remove(i)
        order.append(i)

    while remaining:
        seed = next(iter(remaining))
        take(seed)
        union = set()
        scores = Counter()
        for _ in range(batch_size - 1):
            # Update scores only for products newly introduced to the batch.
            for uri in products[seed] - union:
                scores.update(index[uri])
            union.update(products[seed])
            if not remaining:
                break
            seed = (max(scores, key=lambda i: (scores[i], -i))
                    if scores else next(iter(remaining)))
            take(seed)
            scores.pop(seed, None)

    def open_count(seq):
        return sum(len(set().union(*(products[i] for i in seq[j:j + batch_size])))
                   for j in range(0, len(seq), batch_size))

    # Some input orders already have better locality than the greedy heuristic.
    original = list(range(len(objects)))
    if open_count(original) <= open_count(order):
        order = original

    if exchange:
        _exchange(order, products, batch_size)
    return [objects[i] for i in order]


def _exchange(order, products, batch_size):
    """Try profitable exchanges using bounded passes over nearby batches."""
    counts = [Counter(uri for i in order[j:j + batch_size] for uri in products[i])
              for j in range(0, len(order), batch_size)]
    # Bound the work for large catalogs, but inspect all pairs for small cohorts.
    horizon = max(128, 4 * batch_size)
    for _ in range(2):
        changed = False
        for i in range(len(order)):
            a = counts[i // batch_size]
            for j in range((i // batch_size + 1) * batch_size,
                           min(len(order), i + horizon + 1)):
                b = counts[j // batch_size]
                left, right = products[order[i]], products[order[j]]
                if left == right:
                    continue
                remove_a, remove_b = left - right, right - left
                delta = (sum(uri not in a for uri in remove_b)
                         + sum(uri not in b for uri in remove_a)
                         - sum(a[uri] == 1 for uri in remove_a)
                         - sum(b[uri] == 1 for uri in remove_b))
                if delta >= 0:
                    continue
                for counter, remove, add in ((a, remove_a, remove_b), (b, remove_b, remove_a)):
                    for uri in remove:
                        counter[uri] -= 1
                        if not counter[uri]:
                            del counter[uri]
                    counter.update(add)
                order[i], order[j] = order[j], order[i]
                changed = True
        if not changed:
            break
