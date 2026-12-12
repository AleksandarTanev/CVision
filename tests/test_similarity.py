from app.services.similarity import text_similarity

CV = "Backend developer building REST APIs with Python and Flask."
JOB = "We are hiring a Python developer with Docker and AWS experience."


def test_identical_texts_are_fully_similar():
    assert text_similarity(CV, CV) == 100.0


def test_case_does_not_matter():
    assert text_similarity("Python Flask developer", "python flask DEVELOPER") == 100.0


def test_texts_without_shared_words_score_zero():
    assert text_similarity("Python Flask developer", "Gardening, roses and watering") == 0.0


def test_partial_overlap_is_between_zero_and_hundred():
    score = text_similarity(CV, JOB)
    assert 0.0 < score < 100.0


def test_score_is_rounded_to_one_decimal():
    score = text_similarity(CV, JOB)
    assert round(score, 1) == score


def test_order_of_texts_does_not_matter():
    assert text_similarity(CV, JOB) == text_similarity(JOB, CV)


def test_only_stop_words_gives_none():
    # Nothing is left after removing stop words: the vocabulary is empty.
    assert text_similarity("the and of", "it is a") is None


def test_empty_texts_give_none():
    assert text_similarity("", "") is None


def test_one_text_with_only_stop_words_scores_zero():
    # The other text still has words, so the vocabulary is not empty.
    assert text_similarity("the and of", "Python developer") == 0.0
