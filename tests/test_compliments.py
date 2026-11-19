from engine import compliments


def setup_function():
    compliments._given.clear()


def test_two_compliments_per_session_then_none():
    assert compliments.left("s1") == 2
    assert compliments.accept("s1", "true")
    assert compliments.accept("s1", "True")
    assert compliments.left("s1") == 0
    assert not compliments.accept("s1", "true")  # a third compliment is refused


def test_a_line_without_a_compliment_is_always_accepted_and_not_counted():
    assert compliments.accept("s1", "false")
    assert compliments.left("s1") == 2


def test_sessions_are_counted_separately():
    compliments.accept("s1", "true")
    compliments.accept("s1", "true")
    assert compliments.left("s2") == 2


def test_no_session_means_no_compliments():
    assert compliments.left(None) == 0
    assert not compliments.accept(None, "true")


def test_rule_says_how_many_are_left():
    assert "1" in compliments.rule(1)
    assert "Do not" in compliments.rule(0)
