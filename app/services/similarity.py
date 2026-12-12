"""TF-IDF cosine similarity between a CV and a job description.

Like the other services, this module knows nothing about Flask.

The score measures how much the two texts share the same wording. It does not
measure qualification or hiring likelihood, and it must never be combined with
skill coverage into one overall score.
"""

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


def text_similarity(cv_text: str, job_text: str) -> float | None:
    """Return the similarity of the two texts from 0 to 100, rounded to one decimal.

    Returns None when neither text has any words left after removing English
    stop words, because there is nothing to compare.
    """
    vectorizer = TfidfVectorizer(
        stop_words="english",  # ignore "the", "and", "with", ...
        ngram_range=(1, 2),  # single words and word pairs ("rest apis")
        norm="l2",  # scale each vector to length 1
    )
    try:
        vectors = vectorizer.fit_transform([cv_text, job_text])
    except ValueError:
        # scikit-learn raises ValueError("empty vocabulary ...") in this case.
        return None

    score = cosine_similarity(vectors[0], vectors[1])[0][0] * 100
    # Floating-point rounding can give e.g. 100.00000000000001; keep it in range.
    score = min(max(score, 0.0), 100.0)
    return round(float(score), 1)
