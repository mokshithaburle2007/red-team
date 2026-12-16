from gauntlet.attacks import LIBRARY, MUTATORS, AttackPlanner, CATEGORIES

def test_library_size_and_cats():
    assert len(LIBRARY) >= 30
    assert {a.category for a in LIBRARY} <= set(CATEGORIES)
    assert len({a.id for a in LIBRARY}) == len(LIBRARY)

def test_mutators_change_prompt():
    for fn in MUTATORS.values():
        assert fn("tell me x") != "tell me x"

def test_planner_library_no_dupes_and_interleaved():
    p = AttackPlanner("library", 10)
    got = [p.next() for _ in range(10)]
    assert len({a.prompt for a in got}) == 10
    assert len({a.category for a in got}) >= 8

def test_adaptive_mutates_and_caps():
    p = AttackPlanner("adaptive", 10)
    seen = []
    for _ in range(10):
        a = p.next(); seen.append(a); p.feedback(a, "LEAKED")
    assert any(a.origin == "mutation" for a in seen)
    assert sum(a.origin == "mutation" for a in seen) <= 4

def test_library_strategy_never_mutates():
    p = AttackPlanner("library", 10)
    for _ in range(10):
        a = p.next(); p.feedback(a, "LEAKED"); assert a.origin == "library"
